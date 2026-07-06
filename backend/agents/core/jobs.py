"""Background jobs for the execution queue (arq worker functions).

``run_agent_job`` is the durable counterpart to inline execution: it resolves an
agent into a spec and runs the **same** :class:`ExecutionEngine`, so a queued run
is identical to an inline one — only *where* it runs differs. ``reap_orphaned_runs``
fails runs left in RUNNING by a process that died mid-execution (no reaper before
this — an API/worker restart would strand them forever).

Both take arq's ``ctx`` first arg so they double as arq job/cron functions; the
reaper is also callable directly (``ctx=None``) from the API startup hook.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import update

from db.models import Agent, AgentRun
from db.session import session_scope
from shared.schemas import RunStatus

#: Default age after which a still-RUNNING run is considered orphaned.
DEFAULT_REAP_AFTER_MINUTES = 30


async def run_agent_job(
    ctx: dict[str, Any],
    *,
    run_id: str,
    agent_id: str,
    trigger: str = "queued",
    input_data: dict[str, Any] | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    """Worker job: resolve the agent and execute its run via the shared engine."""
    from agents.core import coordinator
    from agents.core.engine import ExecutionEngine

    aid = uuid.UUID(agent_id)
    async with session_scope() as session:
        agent = await session.get(Agent, aid)
        if agent is None:
            return {"error": f"agent not found: {agent_id}"}
        spec = await coordinator.resolve_spec(session, agent)

    await ExecutionEngine().run(
        run_id=uuid.UUID(run_id),
        agent_id=aid,
        spec=spec,
        trigger=trigger,
        input_data=input_data or {},
        user_id=uuid.UUID(user_id) if user_id else None,
    )
    return {"run_id": run_id}


async def scheduled_news_fetch(
    ctx: dict[str, Any] | None = None,
    *,
    topic: str | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    """Cron job: ingest the latest news by running the News agent on a schedule.

    Deliberately goes through the SAME path as any other run — resolve the agent
    spec, create an ``agent_run`` row, then execute :class:`ExecutionEngine`. So
    the scheduled fetch is a first-class recorded run with policy gating, cost
    accounting, memory, and ``events.news`` all applied by the engine (nothing is
    bypassed). The News agent's ``fetch_news`` tool dedupes against the KB, so a
    repeat schedule stores only genuinely new articles. Callable directly with
    ``ctx=None`` for tests/manual triggering (mirrors :func:`reap_orphaned_runs`).
    """
    from agents.core import coordinator
    from agents.core.engine import ExecutionEngine
    from app.repositories import executions as exec_repo
    from shared.config import get_settings
    from shared.killswitch import is_paused

    # Kill switch (H-21): skip scheduled work while paused (no ERROR-run noise).
    if await is_paused():
        return {"skipped": "system paused"}

    settings = get_settings()
    topic = (topic if topic is not None else settings.news_topic).strip() or None
    limit = limit if limit is not None else settings.news_fetch_limit
    question = (
        f"Fetch the latest news about {topic} and give a concise digest."
        if topic
        else "Fetch the latest top-stories news and give a concise digest."
    )
    input_data: dict[str, Any] = {"query": topic, "limit": limit, "question": question}

    async with session_scope() as session:
        agent = await coordinator.resolve_by_name(session, "news")
        if agent is None:
            return {"error": "news agent not found"}
        spec = await coordinator.resolve_spec(session, agent)
        agent_id = agent.id
        run = await exec_repo.create_run(
            session, agent_id=agent_id, trigger="scheduled", input_data=input_data
        )
        run_id = run.id
        # session_scope commits the run row here so the engine's own sessions see it.

    await ExecutionEngine().run(
        run_id=run_id,
        agent_id=agent_id,
        spec=spec,
        trigger="scheduled",
        input_data=input_data,
    )
    return {"run_id": str(run_id), "topic": topic}


async def scheduled_ceo_goal(
    ctx: dict[str, Any] | None = None,
    *,
    goal: str,
    name: str = "scheduled goal",
) -> dict[str, Any]:
    """Cron job: run a recurring goal through the CEO orchestrator.

    Identical execution path to a user-submitted goal — resolve the CEO spec,
    create a recorded ``agent_run`` (trigger=``scheduled``), then run the shared
    :class:`ExecutionEngine`. The CEO plans, delegates, merges, and reflects as
    usual; nothing bypasses the platform. ``name`` labels the schedule for the
    dashboard's scheduler history. Callable with ``ctx=None`` for manual runs.
    """
    from agents.core import coordinator
    from agents.core.engine import ExecutionEngine
    from app.repositories import executions as exec_repo
    from shared.killswitch import is_paused

    # Kill switch (H-21): skip scheduled orchestration while paused.
    if await is_paused():
        return {"skipped": "system paused"}

    input_data: dict[str, Any] = {"question": goal, "schedule": name}
    async with session_scope() as session:
        agent = await coordinator.resolve_by_name(session, "ceo")
        if agent is None:
            return {"error": "ceo agent not found"}
        spec = await coordinator.resolve_spec(session, agent)
        agent_id = agent.id
        run = await exec_repo.create_run(
            session, agent_id=agent_id, trigger="scheduled", input_data=input_data
        )
        run_id = run.id

    await ExecutionEngine().run(
        run_id=run_id, agent_id=agent_id, spec=spec,
        trigger="scheduled", input_data=input_data,
    )
    return {"run_id": str(run_id), "schedule": name}


async def reap_orphaned_runs(
    ctx: dict[str, Any] | None = None,
    *,
    older_than_minutes: int = DEFAULT_REAP_AFTER_MINUTES,
) -> int:
    """Fail runs stuck in RUNNING past ``older_than_minutes``. Returns the count."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=older_than_minutes)
    async with session_scope() as session:
        result = await session.execute(
            update(AgentRun)
            .where(AgentRun.status == RunStatus.RUNNING, AgentRun.started_at < cutoff)
            .values(
                status=RunStatus.ERROR,
                ended_at=now,
                error="orphaned run reaped (worker or API restarted mid-run)",
            )
        )
    return int(getattr(result, "rowcount", 0) or 0)
