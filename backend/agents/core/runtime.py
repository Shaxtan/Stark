"""Agent Runtime — turns an agent's config into a runnable LangGraph graph.

This is the reusable execution shape every agent shares: given a resolved
``AgentSpec`` (model + system prompt + assigned tools), build a real LangGraph
``StateGraph`` and run it.

Graph shape (single bounded node — no unbounded loops):

    agent  →  END

The ``agent`` node has two paths, and never fakes an LLM response:

* **Agentic (LLM available + model + system prompt).** The LLM drives a bounded
  tool-calling loop via the LLMManager: Claude decides which registered tools to
  call, the runtime executes them against the real tool registry, results are fed
  back, and it iterates until Claude produces a final answer (or a hard
  iteration cap). Works with zero tools too (a single completion).
* **Deterministic fallback (no LLM key/binding).** Runs each assigned tool once
  against the run input and produces a deterministic summary — so the platform
  stays runnable and honest without a model.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from agents.core.tooling import ToolContext, ToolSpec
from llm import AgentTurnResult, ToolDefinition, ToolResult
from llm.manager import LLMManager
from policy.engine import PolicyEngine
from shared.schemas import RiskLevel

# Hard ceiling on tool-calling iterations, overridable per agent via config.
DEFAULT_MAX_ITERATIONS = 6


@dataclass
class AgentSpec:
    """Everything needed to run one agent, resolved from the registry/config."""

    name: str
    type: str
    model: str | None
    system_prompt: str
    tools: list[ToolSpec] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)


class RunState(TypedDict, total=False):
    input: dict[str, Any]
    tool_results: list[dict[str, Any]]
    summary: str
    model_used: str | None
    tokens_in: int
    tokens_out: int


def _deterministic_summary(spec: AgentSpec, results: list[dict[str, Any]]) -> str:
    if not results:
        return f"Agent '{spec.name}' ran with no tools configured."
    parts = []
    for r in results:
        name = r.get("tool", "tool")
        out = r.get("output", {})
        if "error" in out:
            parts.append(f"{name}: error ({out['error']})")
        elif out.get("status") == "pending_approval":
            parts.append(f"{name}: pending approval")
        else:
            parts.append(f"{name}: ok")
    return f"Agent '{spec.name}' ran {len(results)} tool(s) — " + "; ".join(parts)


def build_graph(spec: AgentSpec, ctx: ToolContext, llm: LLMManager) -> Any:
    """Compile a LangGraph ``StateGraph`` for ``spec``. The node closes over ``ctx``."""

    tools_by_name = {t.name: t for t in spec.tools}
    policy = PolicyEngine()

    async def _execute_tool(name: str, args: dict[str, Any]) -> ToolResult:
        """Gate, then run one registry tool the model asked for. Never raises.

        Side-effecting tools pass through the Policy Engine first (H-11): a
        denied call is blocked, and one requiring approval is frozen into a
        pending ``approvals`` row and reported back to the model rather than run.
        """
        tool = tools_by_name.get(name)
        if tool is None:
            await ctx.emit("error", f"tool:{name} unknown", {"node": "agent"})
            return ToolResult(output={"error": f"unknown tool: {name}"}, is_error=True)

        decision = await policy.gate(
            ctx.session,
            agent_id=ctx.agent_id,
            run_id=ctx.run_id,
            agent_name=spec.name,
            tool_name=name,
            side_effecting=tool.side_effecting,
            args=args,
        )
        if not decision.allowed:
            if decision.ruling is RiskLevel.DENY:
                await ctx.emit("warning", f"tool:{name} denied by policy", {"node": "agent"})
                return ToolResult(
                    output={"denied": True, "reason": decision.reason}, is_error=True
                )
            await ctx.emit(
                "info", f"tool:{name} awaiting approval",
                {"approval_id": str(decision.approval_id), "node": "agent"},
            )
            return ToolResult(
                output={
                    "status": "pending_approval",
                    "approval_id": str(decision.approval_id),
                    "message": (
                        "This action is side-effecting and requires human approval. "
                        "It has been queued and was not executed."
                    ),
                },
                is_error=False,
            )

        await ctx.emit("info", f"tool:{name} invoking", {"node": "agent", "args": args})
        try:
            output = await tool.fn(args, ctx)
        except Exception as exc:  # a bad tool fails its step, not the run
            await ctx.emit("error", f"tool:{name} failed", {"error": str(exc)})
            return ToolResult(output={"error": f"{type(exc).__name__}: {exc}"}, is_error=True)
        await ctx.emit("info", f"tool:{name} ok", {"keys": list(output)})
        return ToolResult(output=output, is_error=False)

    async def _agentic(state: RunState) -> RunState:
        max_iters = int(spec.config.get("max_iterations", DEFAULT_MAX_ITERATIONS))
        await ctx.emit(
            "info", "agent:llm loop start",
            {"model": spec.model, "tools": list(tools_by_name), "node": "agent"},
        )
        result: AgentTurnResult = await llm.run_tools(
            model=spec.model,
            system=spec.system_prompt,
            prompt=(
                f"Task input: {state.get('input')}\n\n"
                "Complete the task. Call the available tools as needed, then give a "
                "concise final summary of the outcome."
            ),
            tools=[
                ToolDefinition(t.name, t.description, t.input_schema) for t in spec.tools
            ],
            executor=_execute_tool,
            max_tokens=int(spec.config.get("max_tokens", 1024)),
            max_iterations=max_iters,
        )
        await ctx.emit(
            "info", "agent:llm done",
            {"iterations": result.iterations, "tool_calls": len(result.invocations),
             "stop_reason": result.stop_reason, "node": "agent"},
        )
        return {
            "summary": result.text,
            "model_used": result.model,
            "tokens_in": result.tokens_in,
            "tokens_out": result.tokens_out,
            "tool_results": [
                {"tool": inv.name, "output": inv.result} for inv in result.invocations
            ],
        }

    async def _deterministic(state: RunState) -> RunState:
        results: list[dict[str, Any]] = []
        args = dict(state.get("input") or {})
        for tool in spec.tools:
            res = await _execute_tool(tool.name, args)
            results.append({"tool": tool.name, "output": res.output})
        summary = _deterministic_summary(spec, results)
        await ctx.emit("info", "agent:deterministic", {"node": "agent"})
        return {
            "summary": summary, "model_used": None,
            "tokens_in": 0, "tokens_out": 0, "tool_results": results,
        }

    async def agent(state: RunState) -> RunState:
        if llm.available and spec.model and spec.system_prompt:
            try:
                return await _agentic(state)
            except Exception as exc:  # provider/API failure mid-run → fall back, don't fail
                await ctx.emit(
                    "warning", "agent:llm failed, using deterministic", {"error": str(exc)}
                )
        return await _deterministic(state)

    graph = StateGraph(RunState)
    graph.add_node("agent", agent)
    graph.set_entry_point("agent")
    graph.add_edge("agent", END)
    return graph.compile()


async def run_graph(
    spec: AgentSpec, ctx: ToolContext, llm: LLMManager, input_data: dict[str, Any]
) -> RunState:
    """Build and invoke the agent graph; return the final state."""
    compiled = build_graph(spec, ctx, llm)
    final: RunState = await compiled.ainvoke({"input": input_data})
    return final
