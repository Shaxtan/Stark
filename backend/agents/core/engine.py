"""Execution Engine — runs an agent graph and records everything (Phase 3).

One uniform run lifecycle for every agent:

    create AgentRun(running)
      → set agent status running + heartbeat
      → publish ``run.started`` to the bus
      → execute the LangGraph graph (real tools / optional LLM)
          ↳ each step appends an AgentLog (committed live for tailing)
      → persist output, token usage, cost-ledger entry
      → finalize AgentRun(success|error) + heartbeat(idle)
      → publish ``run.finished`` / ``run.failed`` to the bus
      → flush Langfuse trace

Execution runs **inline** (an asyncio task in the API process) but the engine is
decoupled from *where* it runs: a future arq worker calls the same ``run()``.
The caller (ExecutionService) resolves the ``AgentSpec`` from the registry and
passes it in, so the engine owns only run-lifecycle state — not agent config.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import update

from agents.core.cost import CostCapExceeded, CostGuard
from agents.core.runtime import DEFAULT_MAX_ITERATIONS, AgentSpec, run_graph
from agents.core.tooling import ToolContext
from db.models import Agent, AgentHealth, AgentLog, AgentRun
from db.session import session_scope
from llm import get_llm_manager
from observability.tracing import RunTracer
from shared.config import get_settings
from shared.killswitch import is_paused
from shared.schemas import AgentStatus, RunStatus


class ExecutionEngine:
    """Runs agents and persists runs, logs, cost, status, traces, and bus events."""

    def __init__(self, redis: Any | None = None) -> None:
        self._redis = redis  # optional shared handle; one is created per run if absent

    async def run(
        self,
        *,
        run_id: uuid.UUID,
        agent_id: uuid.UUID,
        spec: AgentSpec,
        trigger: str = "manual",
        input_data: dict[str, Any] | None = None,
        user_id: uuid.UUID | None = None,
    ) -> uuid.UUID:
        """Execute one already-created agent run (``run_id``). Returns the run id.

        The run row is created by the caller (ExecutionService / future worker) so
        the id can be returned to the client before background execution finishes.
        """
        input_data = input_data or {}

        # Kill switch (H-21): every execution path — inline, queued, delegated,
        # and scheduled — funnels through here, so this single guard halts them
        # all. The run row is finalized as errored (not left stranded in RUNNING)
        # with a clear reason, and no agent work, tools, or cost occur.
        if await is_paused():
            await self._finalize(
                run_id, RunStatus.ERROR,
                error="blocked: system paused (kill switch engaged)",
            )
            await self._log(
                run_id, agent_id, "warning",
                "run blocked — system is paused (kill switch)", {"node": "killswitch"},
            )
            await self._publish(
                spec.name, "run.blocked", {"run_id": str(run_id), "reason": "kill switch"}
            )
            return run_id

        tracer = RunTracer(
            name=f"agent:{spec.name}",
            user_id=str(user_id) if user_id else None,
            metadata={"agent": spec.name, "trigger": trigger, "run_id": str(run_id)},
        )
        if tracer.trace_id:
            await self._update_run(run_id, trace_id=tracer.trace_id)

        await self._set_agent_status(agent_id, AgentStatus.RUNNING)
        await self._heartbeat(agent_id, AgentStatus.RUNNING, {"run_id": str(run_id)})
        await self._publish(spec.name, "run.started", {"run_id": str(run_id), "trigger": trigger})

        async def emit(level: str, message: str, data: dict[str, Any]) -> None:
            await self._log(run_id, agent_id, level, message, data)

        await emit("info", f"run started ({trigger})", {"node": "start", "input": input_data})

        llm = get_llm_manager()
        guard = CostGuard(get_settings().daily_cost_cap_usd)
        reserved = False
        model_used: str | None = None
        tokens_in = tokens_out = 0
        cost = Decimal("0")

        try:
            # ── pre-flight cost reservation (H-22) ────────────────────────────
            estimate = guard.estimate(
                spec.model if (llm.available and spec.model) else None,
                int(spec.config.get("max_tokens", 1024)),
                int(spec.config.get("max_iterations", DEFAULT_MAX_ITERATIONS)),
            )
            if estimate > 0:
                async with session_scope() as s:
                    reserved = await guard.reserve(
                        s, agent_id=agent_id, run_id=run_id, model=spec.model, amount=estimate
                    )
                if not reserved:
                    raise CostCapExceeded(
                        f"daily cost cap ${guard.cap} would be exceeded by this run "
                        f"(estimated ${estimate})"
                    )
                await emit("info", "cost reserved", {"estimate_usd": str(estimate), "node": "start"})

            async with session_scope() as session:
                ctx = ToolContext(session=session, run_id=run_id, agent_id=agent_id, emit=emit)
                final = await run_graph(spec, ctx, llm, input_data)

            output = {
                "summary": final.get("summary", ""),
                "tool_results": final.get("tool_results", []),
                "model_used": final.get("model_used"),
            }
            model_used = final.get("model_used")
            tokens_in = int(final.get("tokens_in", 0))
            tokens_out = int(final.get("tokens_out", 0))
            cost = llm.estimate_cost(model_used, tokens_in, tokens_out)

            await self._finalize(
                run_id, RunStatus.SUCCESS, output=output,
                tokens_in=tokens_in, tokens_out=tokens_out, cost=cost,
            )
            await self._record_episode(agent_id, str(output["summary"] or ""))
            await emit("info", "run succeeded", {"node": "end", "summary": output["summary"]})
            tracer.finish(output=output)
            await self._publish(spec.name, "run.finished", {"run_id": str(run_id), "status": "success"})

        except Exception as exc:  # whole-run failure (incl. CostCapExceeded)
            err = f"{type(exc).__name__}: {exc}"
            await self._finalize(run_id, RunStatus.ERROR, error=err)
            await emit("error", "run failed", {"node": "end", "error": err})
            tracer.finish(error=err)
            await self._publish(spec.name, "run.failed", {"run_id": str(run_id), "error": err})
        finally:
            # Reconcile the reservation to actual cost (or release it on failure);
            # record actual cost for unreserved runs. Always runs.
            await self._settle_cost(
                guard, agent_id, run_id, model_used, tokens_in, tokens_out, cost
            )
            await self._set_agent_status(agent_id, AgentStatus.IDLE)
            await self._heartbeat(agent_id, AgentStatus.IDLE, {"run_id": str(run_id)})

        return run_id

    # ── lifecycle persistence (each its own short transaction) ───────────────
    @staticmethod
    async def _update_run(run_id: uuid.UUID, **values: Any) -> None:
        async with session_scope() as session:
            await session.execute(update(AgentRun).where(AgentRun.id == run_id).values(**values))

    @staticmethod
    async def _finalize(
        run_id: uuid.UUID,
        status: RunStatus,
        *,
        output: dict[str, Any] | None = None,
        error: str | None = None,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost: Any = 0,
    ) -> None:
        values: dict[str, Any] = {
            "status": status,
            "ended_at": datetime.now(timezone.utc),
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "cost_usd": cost,
        }
        if output is not None:
            values["output_data"] = output
        if error is not None:
            values["error"] = error
        async with session_scope() as session:
            await session.execute(update(AgentRun).where(AgentRun.id == run_id).values(**values))

    @staticmethod
    async def _log(
        run_id: uuid.UUID, agent_id: uuid.UUID, level: str, message: str, data: dict[str, Any]
    ) -> None:
        node = data.get("node")
        async with session_scope() as session:
            session.add(
                AgentLog(
                    run_id=run_id, agent_id=agent_id, level=level,
                    node=node, message=message, data=data,
                )
            )

    @staticmethod
    async def _record_episode(agent_id: uuid.UUID, summary: str) -> None:
        """Leave an episodic trail of the run's outcome (best-effort, H-16 feeder)."""
        if not summary:
            return
        try:
            from memory import EpisodicMemory
            from shared.schemas import EpisodeKind

            async with session_scope() as session:
                await EpisodicMemory(session).record(
                    kind=EpisodeKind.OUTCOME, content=summary[:4000],
                    agent_id=agent_id, importance=5,
                )
        except Exception:
            # Memory is observational; never fail a completed run on a write error.
            pass

    @staticmethod
    async def _set_agent_status(agent_id: uuid.UUID, status: AgentStatus) -> None:
        async with session_scope() as session:
            await session.execute(update(Agent).where(Agent.id == agent_id).values(status=status))

    @staticmethod
    async def _heartbeat(agent_id: uuid.UUID, status: AgentStatus, detail: dict[str, Any]) -> None:
        async with session_scope() as session:
            session.add(AgentHealth(agent_id=agent_id, status=status, detail=detail))

    @staticmethod
    async def _settle_cost(
        guard: CostGuard, agent_id: uuid.UUID, run_id: uuid.UUID, model: str | None,
        tokens_in: int, tokens_out: int, cost: Decimal,
    ) -> None:
        """Reconcile this run's reservation to actual cost (H-22). Never breaks the run."""
        try:
            async with session_scope() as session:
                await guard.reconcile(
                    session, agent_id=agent_id, run_id=run_id, model=model,
                    tokens_in=tokens_in, tokens_out=tokens_out, cost=cost,
                )
        except Exception:
            # Cost reconciliation is best-effort; never fail a completed run on it.
            pass

    # ── bus integration (never breaks a run) ─────────────────────────────────
    async def _publish(self, sender: str, event: str, payload: dict[str, Any]) -> None:
        from bus.notify import publish_event

        redis = self._redis or await self._get_redis()
        await publish_event(sender, event, payload, redis=redis)

    async def _get_redis(self) -> Any:
        from redis.asyncio import from_url

        settings = get_settings()
        self._redis = from_url(settings.redis_url, decode_responses=True)
        return self._redis
