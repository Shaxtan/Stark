"""Dashboard read queries (counts/sums) over the Phase-1 tables.

Pure data access: every function takes an ``AsyncSession`` and returns a scalar.
Time-bounded variants take explicit UTC datetimes so the service owns windowing.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import aliased
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import (
    Agent,
    AgentRun,
    Approval,
    CostLedger,
    Episode,
    Fact,
    Goal,
    KBDocument,
    Message,
    Task,
)
from shared.schemas import AgentStatus, TaskStatus


async def count_active_agents(session: AsyncSession) -> int:
    """Enabled agents that are not offline."""
    stmt = (
        select(func.count())
        .select_from(Agent)
        .where(Agent.enabled.is_(True), Agent.status != AgentStatus.OFFLINE)
    )
    return int((await session.execute(stmt)).scalar_one())


async def count_agents(session: AsyncSession) -> int:
    """Total registered agents (regardless of status/enabled)."""
    stmt = select(func.count()).select_from(Agent)
    return int((await session.execute(stmt)).scalar_one())


async def count_degraded_agents(session: AsyncSession) -> int:
    """Enabled agents currently in the degraded state."""
    stmt = (
        select(func.count())
        .select_from(Agent)
        .where(Agent.enabled.is_(True), Agent.status == AgentStatus.DEGRADED)
    )
    return int((await session.execute(stmt)).scalar_one())


async def count_running_tasks(session: AsyncSession) -> int:
    """Tasks currently in the running state."""
    stmt = (
        select(func.count())
        .select_from(Task)
        .where(Task.status == TaskStatus.RUNNING)
    )
    return int((await session.execute(stmt)).scalar_one())


async def count_documents(session: AsyncSession, *, before: datetime | None = None) -> int:
    """Knowledge-base documents, optionally those created on/before ``before``."""
    stmt = select(func.count()).select_from(KBDocument)
    if before is not None:
        stmt = stmt.where(KBDocument.created_at <= before)
    return int((await session.execute(stmt)).scalar_one())


async def count_memory_items(session: AsyncSession, *, before: datetime | None = None) -> int:
    """Episodic + semantic memory rows (episodes + facts)."""
    ep = select(func.count()).select_from(Episode)
    fa = select(func.count()).select_from(Fact)
    if before is not None:
        ep = ep.where(Episode.created_at <= before)
        fa = fa.where(Fact.created_at <= before)
    episodes = int((await session.execute(ep)).scalar_one())
    facts = int((await session.execute(fa)).scalar_one())
    return episodes + facts


async def sum_cost_between(
    session: AsyncSession, start: datetime, end: datetime
) -> float:
    """Realized (non-reserved) LLM spend in [start, end)."""
    stmt = select(func.coalesce(func.sum(CostLedger.cost_usd), 0)).where(
        CostLedger.created_at >= start,
        CostLedger.created_at < end,
        CostLedger.reserved.is_(False),
    )
    return float((await session.execute(stmt)).scalar_one())


async def count_runs_between(
    session: AsyncSession, start: datetime, end: datetime
) -> int:
    """Agent runs started in [start, end)."""
    stmt = (
        select(func.count())
        .select_from(AgentRun)
        .where(AgentRun.started_at >= start, AgentRun.started_at < end)
    )
    return int((await session.execute(stmt)).scalar_one())


async def runs_per_hour(
    session: AsyncSession, start: datetime, end: datetime
) -> list[tuple[datetime, int]]:
    """Agent-run counts grouped by hour (UTC) in [start, end).

    Returns only hours that have rows; the service zero-fills the full window.
    """
    hour = func.date_trunc("hour", AgentRun.started_at)
    stmt = (
        select(hour.label("bucket"), func.count().label("n"))
        .where(AgentRun.started_at >= start, AgentRun.started_at < end)
        .group_by(hour)
        .order_by(hour)
    )
    rows = (await session.execute(stmt)).all()
    return [(row.bucket, int(row.n)) for row in rows]


async def recent_messages(session: AsyncSession, limit: int) -> list[Message]:
    """Most recent persisted bus messages (newest first)."""
    stmt = select(Message).order_by(Message.created_at.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars())


async def messages_for_timeline(
    session: AsyncSession,
    *,
    limit: int = 50,
    before: datetime | None = None,
    topic_prefixes: list[str] | None = None,
) -> list[Message]:
    """Paginated bus-message feed for the unified timeline (newest first).

    ``before`` is a keyset cursor (created_at) for load-more; ``topic_prefixes``
    filters by topic namespace (e.g. ['events.', 'approvals.'])."""
    from sqlalchemy import or_

    stmt = select(Message)
    if before is not None:
        stmt = stmt.where(Message.created_at < before)
    if topic_prefixes:
        stmt = stmt.where(or_(*[Message.topic.like(f"{p}%") for p in topic_prefixes]))
    stmt = stmt.order_by(Message.created_at.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars())


# ── Intelligence panels (Phase 6, Objective 6) ───────────────────────────────
async def recent_episodes_by_kind(
    session: AsyncSession, kind: str, limit: int
) -> list[Episode]:
    """Most recent episodes of one kind (e.g. 'reflection') — newest first."""
    stmt = (
        select(Episode)
        .where(Episode.kind == kind)
        .order_by(Episode.created_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars())


async def recent_messages_by_topic(
    session: AsyncSession, topics: list[str], limit: int
) -> list[Message]:
    """Most recent bus messages restricted to ``topics`` (newest first)."""
    stmt = (
        select(Message)
        .where(Message.topic.in_(topics))
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars())


async def recent_runs_by_trigger(
    session: AsyncSession, trigger: str, limit: int
) -> list[tuple[AgentRun, str]]:
    """Most recent runs with a given trigger, paired with their agent name."""
    stmt = (
        select(AgentRun, Agent.name)
        .join(Agent, Agent.id == AgentRun.agent_id)
        .where(AgentRun.trigger == trigger)
        .order_by(AgentRun.started_at.desc())
        .limit(limit)
    )
    return [(row[0], row[1]) for row in (await session.execute(stmt)).all()]


# ── Knowledge graph (semantic memory fabric) ─────────────────────────────────
async def count_facts(session: AsyncSession) -> int:
    """Total semantic-memory facts (the full fabric size)."""
    stmt = select(func.count()).select_from(Fact)
    return int((await session.execute(stmt)).scalar_one())


async def top_fact_subjects(
    session: AsyncSession, limit: int
) -> list[tuple[str, int]]:
    """Top subjects by fact count (graph nodes), most-populated first.

    Facts without a subject are excluded — they carry no cluster identity.
    """
    stmt = (
        select(Fact.subject, func.count().label("n"))
        .where(Fact.subject.isnot(None))
        .group_by(Fact.subject)
        .order_by(func.count().desc(), Fact.subject)
        .limit(limit)
    )
    rows = (await session.execute(stmt)).all()
    return [(row.subject, int(row.n)) for row in rows]


async def subject_cooccurrence(
    session: AsyncSession, subjects: list[str]
) -> list[tuple[str, str, int]]:
    """Co-occurrence edges among ``subjects``: facts sharing a source episode.

    Returns undirected pairs (``a < b``) with the count of shared episodes.
    Empty when fewer than two subjects are supplied.
    """
    if len(subjects) < 2:
        return []
    a, b = aliased(Fact), aliased(Fact)
    stmt = (
        select(
            a.subject.label("source"),
            b.subject.label("target"),
            func.count(func.distinct(a.source_episode)).label("n"),
        )
        .select_from(a)
        .join(b, a.source_episode == b.source_episode)
        .where(
            a.source_episode.isnot(None),
            a.subject < b.subject,
            a.subject.in_(subjects),
            b.subject.in_(subjects),
        )
        .group_by(a.subject, b.subject)
        .order_by(func.count(func.distinct(a.source_episode)).desc())
    )
    rows = (await session.execute(stmt)).all()
    return [(row.source, row.target, int(row.n)) for row in rows]


# ── System timeline (today's loop) ───────────────────────────────────────────
async def goals_created_between(
    session: AsyncSession, start: datetime, end: datetime, limit: int
) -> list[Goal]:
    """Goals created in [start, end), newest first."""
    stmt = (
        select(Goal)
        .where(Goal.created_at >= start, Goal.created_at < end)
        .order_by(Goal.created_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars())


async def runs_with_agent_between(
    session: AsyncSession, start: datetime, end: datetime, limit: int
) -> list[tuple[AgentRun, str]]:
    """Agent runs started in [start, end) paired with the agent name, newest first."""
    stmt = (
        select(AgentRun, Agent.name)
        .join(Agent, AgentRun.agent_id == Agent.id)
        .where(AgentRun.started_at >= start, AgentRun.started_at < end)
        .order_by(AgentRun.started_at.desc())
        .limit(limit)
    )
    rows = (await session.execute(stmt)).all()
    return [(row[0], row[1]) for row in rows]


async def approvals_created_between(
    session: AsyncSession, start: datetime, end: datetime, limit: int
) -> list[Approval]:
    """Approvals created in [start, end), newest first."""
    stmt = (
        select(Approval)
        .where(Approval.created_at >= start, Approval.created_at < end)
        .order_by(Approval.created_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars())


# ── Recent conversations (correlated message threads) ────────────────────────
async def recent_thread_stats(
    session: AsyncSession, limit: int
) -> list[tuple[object, datetime, int, list[str]]]:
    """Per-thread rollup for the most-recently-active correlated threads.

    Groups messages by ``correlation_id`` (uncorrelated messages are not
    threads). Returns ``(correlation_id, last_at, message_count, participants)``
    ordered by most recent activity.
    """
    stmt = (
        select(
            Message.correlation_id.label("cid"),
            func.max(Message.created_at).label("last_at"),
            func.count().label("n"),
            func.array_agg(func.distinct(Message.sender)).label("senders"),
        )
        .where(Message.correlation_id.isnot(None))
        .group_by(Message.correlation_id)
        .order_by(func.max(Message.created_at).desc())
        .limit(limit)
    )
    rows = (await session.execute(stmt)).all()
    return [(row.cid, row.last_at, int(row.n), list(row.senders)) for row in rows]


async def latest_messages_for(
    session: AsyncSession, correlation_ids: list[object]
) -> list[Message]:
    """The single most-recent message for each of ``correlation_ids``."""
    if not correlation_ids:
        return []
    stmt = (
        select(Message)
        .where(Message.correlation_id.in_(correlation_ids))
        .distinct(Message.correlation_id)
        .order_by(Message.correlation_id, Message.created_at.desc())
    )
    return list((await session.execute(stmt)).scalars())
