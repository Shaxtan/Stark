"""Metrics aggregation queries (Repository layer) — cost + throughput + intelligence."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import (
    Agent,
    AgentRun,
    Approval,
    CostLedger,
    Episode,
    Fact,
    Message,
)


async def cost_by_agent(
    session: AsyncSession, start: datetime, end: datetime, *, limit: int = 8
) -> list[tuple[str, float]]:
    """Realized (non-reserved) spend per agent in [start, end), highest first."""
    total = func.coalesce(func.sum(CostLedger.cost_usd), 0)
    stmt = (
        select(Agent.name, total.label("cost"))
        .join(Agent, Agent.id == CostLedger.agent_id)
        .where(
            CostLedger.created_at >= start,
            CostLedger.created_at < end,
            CostLedger.reserved.is_(False),
        )
        .group_by(Agent.name)
        .order_by(total.desc())
        .limit(limit)
    )
    return [(r.name, float(r.cost)) for r in (await session.execute(stmt)).all()]


async def cost_per_day(
    session: AsyncSession, start: datetime, end: datetime
) -> list[tuple[datetime, float]]:
    """Realized spend grouped by UTC day in [start, end)."""
    day = func.date_trunc("day", CostLedger.created_at)
    stmt = (
        select(day.label("d"), func.coalesce(func.sum(CostLedger.cost_usd), 0).label("c"))
        .where(
            CostLedger.created_at >= start,
            CostLedger.created_at < end,
            CostLedger.reserved.is_(False),
        )
        .group_by(day)
        .order_by(day)
    )
    return [(r.d, float(r.c)) for r in (await session.execute(stmt)).all()]


async def run_status_counts(
    session: AsyncSession, start: datetime, end: datetime
) -> dict[str, int]:
    """Run counts by status for runs started in [start, end)."""
    stmt = (
        select(AgentRun.status, func.count())
        .where(AgentRun.started_at >= start, AgentRun.started_at < end)
        .group_by(AgentRun.status)
    )
    counts: dict[str, int] = {}
    for status, n in (await session.execute(stmt)).all():
        key = status.value if hasattr(status, "value") else str(status)
        counts[key] = int(n)
    return counts


async def run_latency_seconds(
    session: AsyncSession, start: datetime, end: datetime
) -> tuple[float | None, float | None]:
    """(p50, p95) run wall-clock latency in seconds for completed runs in window."""
    secs = func.extract("epoch", AgentRun.ended_at - AgentRun.started_at)
    stmt = select(
        func.percentile_cont(0.5).within_group(secs.asc()),
        func.percentile_cont(0.95).within_group(secs.asc()),
    ).where(
        AgentRun.started_at >= start,
        AgentRun.started_at < end,
        AgentRun.ended_at.is_not(None),
    )
    p50, p95 = (await session.execute(stmt)).one()
    return (
        float(p50) if p50 is not None else None,
        float(p95) if p95 is not None else None,
    )


# ── Intelligence dashboard (Phase 8, Part 8) ────────────────────────────────
async def intelligence_counts(session: AsyncSession, *, since: datetime) -> dict[str, int]:
    """A batch of live system counters for the Intelligence dashboard.

    ``since`` is the start of today (for the *-today deltas). Each aggregate is a
    single grouped/filtered query over an existing table — no new storage."""
    # Episodes (memories) by kind + today.
    ep_rows = (
        await session.execute(select(Episode.kind, func.count()).group_by(Episode.kind))
    ).all()
    by_kind = {k: int(n) for k, n in ep_rows}
    memories_today = int(
        (
            await session.execute(
                select(func.count()).select_from(Episode).where(Episode.created_at >= since)
            )
        ).scalar_one()
    )

    # Facts (semantic memory) + how many were consolidated from an episode.
    facts_total = int((await session.execute(select(func.count()).select_from(Fact))).scalar_one())
    facts_consolidated = int(
        (
            await session.execute(
                select(func.count()).select_from(Fact).where(Fact.source_episode.is_not(None))
            )
        ).scalar_one()
    )

    # Runs: statuses + delegated + scheduled + token usage.
    run_rows = (
        await session.execute(select(AgentRun.status, func.count()).group_by(AgentRun.status))
    ).all()
    run_status = {(s.value if hasattr(s, "value") else str(s)): int(n) for s, n in run_rows}
    delegated = int(
        (
            await session.execute(
                select(func.count()).select_from(AgentRun).where(AgentRun.parent_run_id.is_not(None))
            )
        ).scalar_one()
    )
    scheduled = int(
        (
            await session.execute(
                select(func.count()).select_from(AgentRun).where(AgentRun.trigger == "scheduled")
            )
        ).scalar_one()
    )
    tokens = int(
        (
            await session.execute(
                select(func.coalesce(func.sum(AgentRun.tokens_in + AgentRun.tokens_out), 0))
            )
        ).scalar_one()
    )

    # Bus messages by topic (CEO decisions / external actions / consolidations / news).
    topic_rows = (
        await session.execute(
            select(Message.topic, func.count())
            .where(Message.topic.in_(["events.ceo", "events.action", "events.knowledge", "events.news"]))
            .group_by(Message.topic)
        )
    ).all()
    topics = {t: int(n) for t, n in topic_rows}

    # Approvals by status.
    appr_rows = (
        await session.execute(select(Approval.status, func.count()).group_by(Approval.status))
    ).all()
    appr = {(s.value if hasattr(s, "value") else str(s)): int(n) for s, n in appr_rows}

    return {
        "memories_total": sum(by_kind.values()),
        "memories_today": memories_today,
        "reflections": by_kind.get("reflection", 0),
        "facts_total": facts_total,
        "facts_consolidated": facts_consolidated,
        "runs_total": sum(run_status.values()),
        "runs_success": run_status.get("success", 0),
        "runs_error": run_status.get("error", 0),
        "runs_running": run_status.get("running", 0),
        "delegated": delegated,
        "scheduled": scheduled,
        "tokens": tokens,
        "ceo_decisions": topics.get("events.ceo", 0),
        "external_actions": topics.get("events.action", 0),
        "consolidations": topics.get("events.knowledge", 0),
        "news_ingested": topics.get("events.news", 0),
        "approvals_total": sum(appr.values()),
        "approvals_pending": appr.get("pending", 0),
    }


async def agent_performance(session: AsyncSession) -> list[tuple[str, int, int, int, float]]:
    """Per-agent (name, runs, success, error, cost) over all time, busiest first."""
    is_success = case((AgentRun.status == "success", 1), else_=0)
    is_error = case((AgentRun.status == "error", 1), else_=0)
    stmt = (
        select(
            Agent.name,
            func.count(AgentRun.id),
            func.coalesce(func.sum(is_success), 0),
            func.coalesce(func.sum(is_error), 0),
            func.coalesce(func.sum(AgentRun.cost_usd), 0),
        )
        .join(Agent, Agent.id == AgentRun.agent_id)
        .group_by(Agent.name)
        .order_by(func.count(AgentRun.id).desc())
    )
    return [
        (r[0], int(r[1]), int(r[2]), int(r[3]), float(r[4]))
        for r in (await session.execute(stmt)).all()
    ]
