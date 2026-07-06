"""Execution history data access — agent_runs and agent_logs reads/creates."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import AgentLog, AgentRun, Message
from shared.schemas import RunStatus


async def create_run(
    session: AsyncSession,
    *,
    agent_id: uuid.UUID,
    trigger: str,
    input_data: dict[str, Any],
) -> AgentRun:
    """Create a run row in the RUNNING state and return it (with id)."""
    run = AgentRun(
        agent_id=agent_id,
        status=RunStatus.RUNNING,
        trigger=trigger,
        input_data=input_data,
        started_at=datetime.now(timezone.utc),
    )
    session.add(run)
    await session.flush()
    return run


async def list_runs(
    session: AsyncSession, *, agent_id: uuid.UUID | None = None, limit: int = 50
) -> list[AgentRun]:
    stmt = select(AgentRun).order_by(AgentRun.started_at.desc()).limit(limit)
    if agent_id is not None:
        stmt = stmt.where(AgentRun.agent_id == agent_id)
    return list((await session.execute(stmt)).scalars())


async def get_run(session: AsyncSession, run_id: uuid.UUID) -> AgentRun | None:
    return await session.get(AgentRun, run_id)


async def get_child_runs(session: AsyncSession, parent_run_id: uuid.UUID) -> list[AgentRun]:
    """Sub-runs delegated by ``parent_run_id`` (the execution-graph edges), oldest first."""
    stmt = (
        select(AgentRun)
        .where(AgentRun.parent_run_id == parent_run_id)
        .order_by(AgentRun.started_at)
    )
    return list((await session.execute(stmt)).scalars())


async def orchestration_events(session: AsyncSession, run_id: uuid.UUID) -> list[Message]:
    """Bus events (plan/reflection/memory) this run published, oldest first.

    These are authoritative for the plan and reflection even when a partial (e.g.
    rate-limited) run's ``output_data`` was overwritten by a deterministic retry —
    the events were emitted at the moment the CEO actually planned/reflected.
    """
    stmt = (
        select(Message)
        .where(
            Message.topic.in_(("events.ceo", "events.memory")),
            Message.payload["run_id"].astext == str(run_id),
        )
        .order_by(Message.created_at)
    )
    return list((await session.execute(stmt)).scalars())


async def list_logs(
    session: AsyncSession,
    run_id: uuid.UUID,
    *,
    after: datetime | None = None,
    limit: int = 1000,
) -> list[AgentLog]:
    """Logs for a run in chronological order; ``after`` enables incremental tailing."""
    stmt = select(AgentLog).where(AgentLog.run_id == run_id)
    if after is not None:
        stmt = stmt.where(AgentLog.created_at > after)
    stmt = stmt.order_by(AgentLog.created_at, AgentLog.id).limit(limit)
    return list((await session.execute(stmt)).scalars())
