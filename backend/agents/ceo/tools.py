"""CEO orchestration tools — planning, reflection, and learning.

The CEO is NOT a bespoke graph; it is the generic agentic runtime configured as
an orchestrator. These tools give it the missing orchestration verbs while every
heavier primitive is reused as-is:

* delegation  → ``delegate_to_agent`` (runs specialists as real sub-runs)
* memory      → ``remember`` / ``recall_episodes`` / ``recall_facts``
* knowledge   → ``kb_search``

All tools are AUTO / ``side_effecting=False`` (internal reads/writes + bus emits,
like ``remember``/``save_opportunity`` — no external side effect). They follow the
platform tool convention: query ``ctx.session`` directly, lazy-import heavy deps.
Structured payloads are emitted on the Event Bus (reused, not a new channel) so
the dashboard and other agents can observe the plan/reflection/learning.
"""
from __future__ import annotations

from typing import Any

from agents.core.tooling import ToolContext, tool

# Rough per-delegation token envelope used only for a *planning* cost estimate
# (pure pricing math via the LLM catalog — NOT an LLM call, so the engine's cost
# reservation is never bypassed).
_EST_TOKENS_IN = 1500
_EST_TOKENS_OUT = 300


@tool(
    name="list_agents",
    description=(
        "List the specialist agents available to delegate to (name + description). "
        "Call this FIRST when planning so you route to real agents — never assume or "
        "hardcode which agents exist."
    ),
    input_schema={"type": "object", "properties": {}},
)
async def list_agents(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from sqlalchemy import select

    from db.models import Agent

    rows = (
        await ctx.session.execute(
            select(Agent.name, Agent.description, Agent.enabled).order_by(Agent.name)
        )
    ).all()
    agents = [
        {"name": r.name, "description": r.description}
        for r in rows
        if r.enabled and r.name != "ceo"  # don't advertise self-delegation
    ]
    return {"agents": agents, "count": len(agents)}


@tool(
    name="create_plan",
    description=(
        "Record the execution plan for the current goal BEFORE delegating. Provide the "
        "decomposed subtasks in execution order, each naming the agent to run it and "
        "its dependencies. Returns the structured plan with a rough cost estimate and "
        "publishes it on the event bus for monitoring."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "goal": {"type": "string", "description": "The overall goal being planned."},
            "subtasks": {
                "type": "array",
                "description": "Ordered subtasks.",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "agent": {"type": "string", "description": "Agent to run this subtask."},
                        "depends_on": {
                            "type": "array",
                            "items": {"type": "integer"},
                            "description": "Indexes (0-based) of subtasks that must finish first.",
                        },
                        "rationale": {"type": "string"},
                    },
                    "required": ["title", "agent"],
                },
            },
        },
        "required": ["goal", "subtasks"],
    },
)
async def create_plan(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from bus.notify import publish_event
    from llm import get_llm_manager
    from memory import EpisodicMemory
    from shared.redis import get_redis

    goal = str(args.get("goal", "")).strip()
    raw = args.get("subtasks") or []
    if not goal or not isinstance(raw, list) or not raw:
        return {"error": "a goal and a non-empty subtasks list are required"}

    subtasks: list[dict[str, Any]] = []
    for i, st in enumerate(raw):
        if not isinstance(st, dict):
            continue
        title = str(st.get("title", "")).strip()
        agent = str(st.get("agent", "")).strip()
        if not title or not agent:
            continue
        deps = [d for d in (st.get("depends_on") or []) if isinstance(d, int) and 0 <= d < len(raw)]
        subtasks.append(
            {
                "index": i,
                "title": title,
                "agent": agent,
                "depends_on": deps,
                "rationale": str(st.get("rationale", "")).strip() or None,
            }
        )
    if not subtasks:
        return {"error": "no valid subtasks (each needs a title and an agent)"}

    # Pure pricing estimate over the active model — no LLM call.
    llm = get_llm_manager()
    per = float(llm.estimate_cost(llm.default_model, _EST_TOKENS_IN, _EST_TOKENS_OUT))
    estimated_cost_usd = round(per * len(subtasks), 6)

    order = [s["index"] for s in subtasks]
    plan = {
        "goal": goal,
        "subtasks": subtasks,
        "execution_order": order,
        "agents": sorted({s["agent"] for s in subtasks}),
        "estimated_cost_usd": estimated_cost_usd,
    }

    # Persist to episodic memory + publish a structured event for monitoring.
    try:
        await EpisodicMemory(ctx.session).record(
            kind="observation",
            content=f"PLAN for '{goal}': " + "; ".join(f"{s['agent']}:{s['title']}" for s in subtasks),
            agent_id=ctx.agent_id,
            importance=6,
            metadata={"plan": plan, "run_id": str(ctx.run_id)},
        )
    except Exception:
        pass
    await publish_event(
        "ceo", "plan.created",
        {"run_id": str(ctx.run_id), **plan},
        redis=get_redis(), domain="ceo",
    )
    await ctx.emit("info", f"plan created: {len(subtasks)} subtasks", {"node": "plan"})
    return {"plan": plan, "subtask_count": len(subtasks)}


@tool(
    name="reflect",
    description=(
        "After the work is done, evaluate the execution and store a reflection. Judge "
        "whether the plan succeeded, which agents/tools worked, which failed, whether "
        "the answer is complete, and note anything worth remembering for next time. "
        "Stored in episodic memory and published for the dashboard."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "succeeded": {"type": "boolean"},
            "complete": {"type": "boolean", "description": "Is the answer complete?"},
            "worked": {"type": "array", "items": {"type": "string"},
                       "description": "Agents/tools that worked well."},
            "failed": {"type": "array", "items": {"type": "string"},
                       "description": "Agents/tools that failed or were unhelpful."},
            "notes": {"type": "string", "description": "What to remember for next time."},
        },
        "required": ["succeeded", "complete"],
    },
)
async def reflect(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from bus.notify import publish_event
    from memory import EpisodicMemory
    from shared.redis import get_redis

    succeeded = bool(args.get("succeeded"))
    complete = bool(args.get("complete"))
    worked = [str(x) for x in (args.get("worked") or [])]
    failed = [str(x) for x in (args.get("failed") or [])]
    notes = str(args.get("notes", "")).strip()

    content = (
        f"REFLECTION (succeeded={succeeded}, complete={complete}). "
        f"Worked: {', '.join(worked) or 'n/a'}. Failed: {', '.join(failed) or 'none'}. "
        f"{notes}"
    ).strip()
    importance = 7 if (succeeded and complete) else 8  # failures are worth remembering more
    reflection = {
        "succeeded": succeeded, "complete": complete,
        "worked": worked, "failed": failed, "notes": notes or None,
    }
    try:
        await EpisodicMemory(ctx.session).record(
            kind="reflection", content=content[:4000], agent_id=ctx.agent_id,
            importance=importance, metadata={"reflection": reflection, "run_id": str(ctx.run_id)},
        )
    except Exception:
        pass
    await publish_event(
        "ceo", "reflection",
        {"run_id": str(ctx.run_id), **reflection},
        redis=get_redis(), domain="ceo",
    )
    await ctx.emit("info", "reflection recorded", {"node": "reflect"})
    return {"stored": True, "reflection": reflection}


@tool(
    name="save_playbook",
    description=(
        "Learn from a SUCCESSFUL execution by saving its plan as a reusable, versioned "
        "playbook (procedural memory). Reuse or improve it via recall_playbook on "
        "similar future goals. Only save plans that actually worked."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Short stable key, e.g. 'career_with_trends'."},
            "steps": {"type": "object", "description": "The successful plan/steps to reuse."},
            "scope": {"type": "string", "description": "Optional agent scope; omit for global."},
        },
        "required": ["name", "steps"],
    },
)
async def save_playbook(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from bus.notify import publish_event
    from memory import ProceduralMemory
    from shared.redis import get_redis

    name = str(args.get("name", "")).strip()
    steps = args.get("steps")
    if not name or not isinstance(steps, dict) or not steps:
        return {"error": "a name and a non-empty steps object are required"}
    scope = str(args.get("scope", "")).strip() or None

    pb = await ProceduralMemory(ctx.session).upsert(name=name, steps=steps, agent_scope=scope)
    await publish_event(
        "ceo", "playbook.saved",
        {"run_id": str(ctx.run_id), "name": name, "version": pb.version},
        redis=get_redis(), domain="memory",
    )
    await ctx.emit("info", f"playbook saved: {name} v{pb.version}", {"node": "learn"})
    return {"saved": True, "name": name, "version": pb.version}


@tool(
    name="recall_playbook",
    description=(
        "Recall a saved playbook by name, or list all playbooks when no name is given. "
        "Check for a matching playbook before planning so you can reuse a proven "
        "approach instead of planning from scratch."
    ),
    input_schema={
        "type": "object",
        "properties": {"name": {"type": "string"}},
    },
)
async def recall_playbook(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from memory import ProceduralMemory

    mem = ProceduralMemory(ctx.session)
    name = str(args.get("name", "")).strip()
    if name:
        pb = await mem.get(name)
        if pb is None:
            return {"found": False, "name": name}
        return {"found": True, "name": pb.name, "version": pb.version, "steps": pb.steps}
    playbooks = await mem.list()
    return {"playbooks": [{"name": p.name, "version": p.version} for p in playbooks],
            "count": len(playbooks)}


@tool(
    name="delegate_parallel",
    description=(
        "Delegate several INDEPENDENT subtasks to agents CONCURRENTLY (they run at "
        "the same time; results return once all finish). Use this instead of "
        "several delegate_to_agent calls when subtasks have no dependency on each "
        "other — e.g. gathering news AND unrelated career context at once. For "
        "dependent subtasks (one needs another's result), use delegate_to_agent in "
        "order."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "tasks": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "agent": {"type": "string"},
                        "task": {"type": "string"},
                    },
                    "required": ["agent", "task"],
                },
            }
        },
        "required": ["tasks"],
    },
)
async def delegate_parallel(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from agents.core.coordinator import Coordinator

    tasks = args.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        return {"error": "tasks must be a non-empty list of {agent, task}"}
    result = await Coordinator().delegate_many(parent_run_id=ctx.run_id, tasks=tasks)
    await ctx.emit("info", f"delegated {result.get('count', 0)} tasks in parallel", {"node": "delegate"})
    return result


@tool(
    name="check_delegations",
    description=(
        "Check the live status of the agents you have delegated to in this run — "
        "which succeeded, failed, are still running, or have stalled. Call this "
        "after delegating to decide whether to retry a failed branch, re-route to a "
        "different agent, or replan, instead of blindly assuming everything worked."
    ),
    input_schema={"type": "object", "properties": {}},
)
async def check_delegations(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from agents.ceo.monitor import supervision_pass

    result = await supervision_pass(ctx.session, ctx.run_id)
    if result.get("needs_attention"):
        await ctx.emit(
            "warning",
            f"delegations need attention: {result['failed']} failed, {result['stalled']} stalled",
            {"node": "monitor"},
        )
    return result
