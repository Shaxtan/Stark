"""Multi-agent coordination — resolve agents and delegate sub-tasks.

A supervisor agent delegates work to a specialist by running it as a **real
sub-run** through the same :class:`ExecutionEngine`: the sub-run is gated,
costed, memory-recorded, and streamed exactly like a top-level run, and its
events appear on the live feed. Delegation is bounded by a depth cap to prevent
runaway recursion.

Agent → ``AgentSpec`` resolution lives here (in the runtime layer, next to the
engine) so both the web ``AgentService`` and the in-loop delegation tool share
one canonical resolver — no duplication, no ``app`` dependency from the core.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agents.core.runtime import AgentSpec
from agents.core.tooling import registry
from db.models import Agent, AgentRun, AgentTool, Prompt, Tool
from db.session import session_scope
from shared.schemas import RunStatus

#: Hard cap on nested delegation (parent → child → grandchild …).
MAX_DELEGATION_DEPTH = 3

#: Input-data key carrying the current delegation depth through a run.
_DEPTH_KEY = "_delegation_depth"


async def resolve_spec(session: AsyncSession, agent: Agent) -> AgentSpec:
    """Resolve a stored agent into a runnable spec (active prompt + tools + model)."""
    active = (
        await session.execute(
            select(Prompt)
            .where(
                Prompt.agent_id == agent.id,
                Prompt.name == "system",
                Prompt.is_active.is_(True),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    tool_names = (
        await session.execute(
            select(Tool.name)
            .join(AgentTool, AgentTool.tool_id == Tool.id)
            .where(AgentTool.agent_id == agent.id)
            .order_by(Tool.name)
        )
    ).scalars().all()
    specs = [registry.get(name) for name in tool_names]
    return AgentSpec(
        name=agent.name,
        type=agent.type,
        model=agent.model,
        system_prompt=active.content if active else "",
        tools=[s for s in specs if s is not None],
        config=agent.config or {},
    )


async def resolve_by_name(session: AsyncSession, name: str) -> Agent | None:
    return (
        await session.execute(select(Agent).where(Agent.name == name))
    ).scalar_one_or_none()


class Coordinator:
    """Runs one agent as a sub-task of another (synchronous delegation)."""

    def __init__(self, max_depth: int = MAX_DELEGATION_DEPTH) -> None:
        self._max_depth = max_depth

    async def delegate(
        self, *, parent_run_id: uuid.UUID, target_name: str, task: str
    ) -> dict[str, Any]:
        """Run ``target_name`` on ``task`` as a sub-run; return its result.

        The sub-run is created and committed first (so the engine's own sessions
        can see it), then executed. Depth is carried through ``input_data`` and
        capped to prevent infinite delegation.
        """
        # Resolve target + depth, and create the sub-run row (committed).
        async with session_scope() as session:
            parent = await session.get(AgentRun, parent_run_id)
            depth = int((parent.input_data or {}).get(_DEPTH_KEY, 0)) if parent else 0
            if depth >= self._max_depth:
                return {"error": f"max delegation depth ({self._max_depth}) reached"}

            target = await resolve_by_name(session, target_name)
            if target is None:
                return {"error": f"unknown agent: {target_name!r}"}
            if not target.enabled:
                return {"error": f"agent is disabled: {target_name!r}"}

            spec = await resolve_spec(session, target)
            sub_input: dict[str, Any] = {"task": task, _DEPTH_KEY: depth + 1}
            sub_run = AgentRun(
                agent_id=target.id,
                status=RunStatus.RUNNING,
                trigger="delegated",
                input_data=sub_input,
                parent_run_id=parent_run_id,  # execution-graph edge (Phase 5)
                started_at=datetime.now(timezone.utc),
            )
            session.add(sub_run)
            await session.flush()
            sub_run_id = sub_run.id
            target_id = target.id

        # Execute the sub-run through the full engine (gating, cost, memory, events).
        from agents.core.engine import ExecutionEngine

        await ExecutionEngine().run(
            run_id=sub_run_id, agent_id=target_id, spec=spec,
            trigger="delegated", input_data=sub_input,
        )

        # Read back the result.
        async with session_scope() as session:
            return await self._read_result(session, target_name, sub_run_id)

    async def delegate_many(
        self, *, parent_run_id: uuid.UUID, tasks: list[dict[str, str]]
    ) -> dict[str, Any]:
        """Delegate several sub-tasks CONCURRENTLY (independent plan branches).

        Each ``{"agent","task"}`` becomes a real sub-run through the same
        ``ExecutionEngine`` (policy, cost, memory, events, parent-linkage all
        apply per child) — parallelism changes only *when* they run, via
        ``asyncio.gather``. All sub-run rows are created+committed first (so the
        engines' own sessions see them and the parent-child graph is intact),
        then executed together; results merge only after every child finishes.
        """
        from agents.core.engine import ExecutionEngine

        # 1. Resolve depth once and create all sub-run rows in one committed txn.
        prepared: list[tuple[str, uuid.UUID, uuid.UUID, AgentSpec, dict[str, Any]]] = []
        errors: list[dict[str, Any]] = []
        async with session_scope() as session:
            parent = await session.get(AgentRun, parent_run_id)
            depth = int((parent.input_data or {}).get(_DEPTH_KEY, 0)) if parent else 0
            if depth >= self._max_depth:
                return {"error": f"max delegation depth ({self._max_depth}) reached", "results": []}

            for item in tasks:
                name = str(item.get("agent", "")).strip()
                task = str(item.get("task", "")).strip()
                if not name or not task:
                    errors.append({"agent": name, "error": "agent and task required"})
                    continue
                target = await resolve_by_name(session, name)
                if target is None or not target.enabled:
                    errors.append({"agent": name, "error": "unknown or disabled agent"})
                    continue
                spec = await resolve_spec(session, target)
                sub_input: dict[str, Any] = {"task": task, _DEPTH_KEY: depth + 1}
                sub_run = AgentRun(
                    agent_id=target.id, status=RunStatus.RUNNING, trigger="delegated",
                    input_data=sub_input, parent_run_id=parent_run_id,
                    started_at=datetime.now(timezone.utc),
                )
                session.add(sub_run)
                await session.flush()
                prepared.append((name, sub_run.id, target.id, spec, sub_input))

        # 2. Run all prepared sub-runs concurrently through the engine.
        async def _run(name: str, rid: uuid.UUID, aid: uuid.UUID, spec: AgentSpec,
                       sub_input: dict[str, Any]) -> None:
            await ExecutionEngine().run(
                run_id=rid, agent_id=aid, spec=spec, trigger="delegated", input_data=sub_input
            )

        await asyncio.gather(
            *(_run(n, rid, aid, spec, si) for n, rid, aid, spec, si in prepared),
            return_exceptions=True,
        )

        # 3. Merge: read every child result after all have completed.
        async with session_scope() as session:
            results = [
                await self._read_result(session, name, rid)
                for name, rid, _aid, _spec, _si in prepared
            ]
        return {"parallel": True, "count": len(results), "results": results + errors}

    @staticmethod
    async def _read_result(
        session: AsyncSession, target_name: str, sub_run_id: uuid.UUID
    ) -> dict[str, Any]:
        sub = await session.get(AgentRun, sub_run_id)
        output = (sub.output_data or {}) if sub else {}
        return {
            "delegated_to": target_name,
            "run_id": str(sub_run_id),
            "status": sub.status.value if sub else "unknown",
            "summary": output.get("summary", ""),
            "cost_usd": float(sub.cost_usd or 0) if sub else 0.0,
        }
