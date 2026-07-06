"""ExecutionService — triggers agent runs and serves execution history/logs.

Trigger path:
  1. resolve the agent into a runnable spec (active prompt + tools + model),
  2. create the run row and commit it (so the id is returned immediately and the
     background task can update it),
  3. spawn the ExecutionEngine on the event loop (inline execution — the engine
     opens its own sessions, so it is independent of this request).

A future arq worker reuses the same engine call; only step 3 changes.
"""
from __future__ import annotations

import asyncio
import uuid

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from agents.core.engine import ExecutionEngine
from app.repositories import agents as agents_repo
from app.repositories import executions as repo
from app.schemas import (
    LogOut,
    RunCreated,
    RunDetail,
    RunGraph,
    RunGraphNode,
    RunOut,
    RunTriggerRequest,
)
from app.services.agents import AgentService
from shared.config import get_settings

# Strong refs to in-flight background tasks so they are not GC'd mid-run.
_INFLIGHT: set[asyncio.Task] = set()


class ExecutionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def trigger(
        self, agent_id: uuid.UUID, data: RunTriggerRequest, *, user_id: uuid.UUID | None = None
    ) -> RunCreated:
        # Kill switch (H-21): reject new runs cleanly while paused, before any
        # run row is created (the engine also guards delegated/queued/scheduled paths).
        from shared.killswitch import is_paused

        if await is_paused():
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "system is paused (kill switch engaged) — new runs are blocked",
            )

        agent = await agents_repo.get_agent(self.session, agent_id)
        if agent is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "agent not found")
        if not agent.enabled:
            raise HTTPException(status.HTTP_409_CONFLICT, "agent is disabled")

        spec = await AgentService(self.session).resolve_spec(agent)
        run = await repo.create_run(
            self.session, agent_id=agent_id, trigger=data.trigger, input_data=data.input
        )
        run_id = run.id
        await self.session.commit()

        # Queue mode hands the run to the arq worker pool (durable, scalable).
        # Inline mode (default) runs it as a background task in this process. If
        # enqueue fails (no worker / Redis hiccup), fall back to inline so the
        # already-created run never strands.
        if get_settings().execution_mode == "queue":
            try:
                from agents.core.queue import enqueue_agent_run

                await enqueue_agent_run(
                    run_id=run_id, agent_id=agent_id, trigger=data.trigger,
                    input_data=data.input, user_id=user_id,
                )
                return RunCreated(run_id=run_id)
            except Exception:  # enqueue unavailable — fall through to inline
                pass

        task = asyncio.create_task(
            ExecutionEngine().run(
                run_id=run_id, agent_id=agent_id, spec=spec,
                trigger=data.trigger, input_data=data.input, user_id=user_id,
            )
        )
        _INFLIGHT.add(task)
        task.add_done_callback(_INFLIGHT.discard)
        return RunCreated(run_id=run_id)

    async def list_runs(
        self, *, agent_id: uuid.UUID | None = None, limit: int = 50
    ) -> list[RunOut]:
        rows = await repo.list_runs(self.session, agent_id=agent_id, limit=limit)
        return [self._to_run_out(r) for r in rows]

    async def get_run(self, run_id: uuid.UUID) -> RunDetail:
        run = await repo.get_run(self.session, run_id)
        if run is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
        return RunDetail(
            **self._to_run_out(run).model_dump(),
            trace_id=run.trace_id,
            input=run.input_data or {},
            output=run.output_data or {},
        )

    async def get_run_graph(self, run_id: uuid.UUID) -> RunGraph:
        """Reconstruct a CEO orchestration run as a graph for the dashboard.

        Root run + delegated sub-runs (``parent_run_id``), with the plan and
        reflection extracted from the root's recorded tool outputs. Pure read —
        no new storage.
        """
        root = await repo.get_run(self.session, run_id)
        if root is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
        children = await repo.get_child_runs(self.session, run_id)

        # Resolve agent names for root + children in one lookup.
        agent_ids = {root.agent_id, *(c.agent_id for c in children)}
        names = await agents_repo.names_for(self.session, list(agent_ids))

        tool_results = (root.output_data or {}).get("tool_results", []) or []
        tools_used = [str(r.get("tool")) for r in tool_results if isinstance(r, dict) and r.get("tool")]
        memory_updates = self._memory_updates(tool_results)

        # Plan/reflection: prefer the bus events emitted at plan/reflect time
        # (authoritative even if a rate-limited run's output was overwritten by a
        # deterministic retry); fall back to the recorded tool outputs.
        events = await repo.orchestration_events(self.session, run_id)
        plan = self._plan_from_events(events) or self._extract(tool_results, "create_plan", "plan")
        reflection = self._reflection_from_events(events) or self._extract(
            tool_results, "reflect", "reflection"
        )
        memory_updates = self._memory_updates_from_events(events) or memory_updates

        root_node = self._to_node(root, names.get(root.agent_id, "?"), (root.output_data or {}).get("summary", ""))
        child_nodes = [
            self._to_node(c, names.get(c.agent_id, "?"), (c.output_data or {}).get("summary", ""))
            for c in children
        ]
        total = float(root.cost_usd or 0) + sum(float(c.cost_usd or 0) for c in children)
        return RunGraph(
            root=root_node,
            children=child_nodes,
            plan=plan,
            reflection=reflection,
            tools_used=tools_used,
            memory_updates=memory_updates,
            total_cost_usd=round(total, 6),
        )

    @staticmethod
    def _to_node(run, agent: str, summary: str) -> RunGraphNode:  # type: ignore[no-untyped-def]
        return RunGraphNode(
            run_id=run.id, agent=agent, status=run.status.value, trigger=run.trigger,
            summary=str(summary or ""), tokens_in=run.tokens_in, tokens_out=run.tokens_out,
            cost_usd=float(run.cost_usd or 0), started_at=run.started_at, ended_at=run.ended_at,
        )

    @staticmethod
    def _extract(tool_results: list, tool: str, key: str) -> dict | None:
        """Pull ``output[key]`` from the most recent successful call of ``tool``."""
        for r in reversed(tool_results):
            if isinstance(r, dict) and r.get("tool") == tool:
                out = r.get("output")
                if isinstance(out, dict) and isinstance(out.get(key), dict):
                    return out[key]
        return None

    @staticmethod
    def _plan_from_events(events: list) -> dict | None:
        """Reconstruct the plan from the last ``plan.created`` bus event."""
        for m in reversed(events):
            p = m.payload or {}
            if p.get("event") == "plan.created" and isinstance(p.get("subtasks"), list):
                return {
                    "goal": p.get("goal", ""),
                    "subtasks": p.get("subtasks", []),
                    "execution_order": p.get("execution_order", []),
                    "agents": p.get("agents", []),
                    "estimated_cost_usd": p.get("estimated_cost_usd", 0.0),
                }
        return None

    @staticmethod
    def _reflection_from_events(events: list) -> dict | None:
        for m in reversed(events):
            p = m.payload or {}
            if p.get("event") == "reflection":
                return {
                    "succeeded": bool(p.get("succeeded")),
                    "complete": bool(p.get("complete")),
                    "worked": p.get("worked", []),
                    "failed": p.get("failed", []),
                    "notes": p.get("notes"),
                }
        return None

    @staticmethod
    def _memory_updates_from_events(events: list) -> list[str]:
        updates: list[str] = []
        for m in events:
            p = m.payload or {}
            if p.get("event") == "reflection":
                updates.append("reflection stored to episodic memory")
            elif p.get("event") == "playbook.saved":
                updates.append(f"playbook '{p.get('name')}' v{p.get('version')} saved")
        return updates

    @staticmethod
    def _memory_updates(tool_results: list) -> list[str]:
        updates: list[str] = []
        for r in tool_results:
            if not isinstance(r, dict):
                continue
            out_raw = r.get("output")
            out = out_raw if isinstance(out_raw, dict) else {}
            if r.get("tool") == "reflect" and out.get("stored"):
                updates.append("reflection stored to episodic memory")
            elif r.get("tool") == "save_playbook" and out.get("saved"):
                updates.append(f"playbook '{out.get('name')}' v{out.get('version')} saved")
            elif r.get("tool") == "remember" and out.get("stored"):
                updates.append("episodic memory recorded")
        return updates

    async def list_logs(self, run_id: uuid.UUID, *, limit: int = 1000) -> list[LogOut]:
        run = await repo.get_run(self.session, run_id)
        if run is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
        rows = await repo.list_logs(self.session, run_id, limit=limit)
        return [LogOut.model_validate(log) for log in rows]

    @staticmethod
    def _to_run_out(run) -> RunOut:  # type: ignore[no-untyped-def]
        return RunOut(
            id=run.id, agent_id=run.agent_id, status=run.status.value, trigger=run.trigger,
            started_at=run.started_at, ended_at=run.ended_at,
            tokens_in=run.tokens_in, tokens_out=run.tokens_out,
            cost_usd=float(run.cost_usd or 0), error=run.error,
        )
