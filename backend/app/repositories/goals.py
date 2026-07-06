"""Goal + Task data access — pure SQL/ORM over the ``goals`` / ``tasks`` tables.

No HTTP or business logic (the service composes these, the CEO's goal tools reuse
them). Functions flush but do not commit; the caller owns the transaction. Tasks
are read-only here (the CEO/coordinator create them as it decomposes work) — the
API only inspects the work graph.
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Goal, Task

# Columns a create/update may set (keeps callers off id/timestamps/user_id).
_WRITABLE = ("title", "description", "status", "priority", "details")


# ── Goals ──────────────────────────────────────────────────────────────────
async def create_goal(session: AsyncSession, *, user_id: uuid.UUID, **fields: Any) -> Goal:
    goal = Goal(
        user_id=user_id,
        **{k: v for k, v in fields.items() if k in _WRITABLE and v is not None},
    )
    session.add(goal)
    await session.flush()
    return goal


async def get_goal(session: AsyncSession, goal_id: uuid.UUID) -> Goal | None:
    return await session.get(Goal, goal_id)


async def list_goals(
    session: AsyncSession, *, status: str | None = None, limit: int = 100
) -> list[Goal]:
    stmt = select(Goal)
    if status is not None:
        stmt = stmt.where(Goal.status == status)
    # Highest priority first (1 = most important), then newest.
    stmt = stmt.order_by(Goal.priority.asc(), Goal.created_at.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars())


async def update_goal(session: AsyncSession, goal: Goal, **fields: Any) -> Goal:
    for key, value in fields.items():
        if key in _WRITABLE and value is not None:
            setattr(goal, key, value)
    await session.flush()
    return goal


async def task_counts_for(
    session: AsyncSession, goal_ids: list[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """Number of tasks per goal (for the goals list), in one query."""
    if not goal_ids:
        return {}
    rows = (
        await session.execute(
            select(Task.goal_id, func.count())
            .where(Task.goal_id.in_(goal_ids))
            .group_by(Task.goal_id)
        )
    ).all()
    return {gid: n for gid, n in rows}


# ── Tasks (read-only work graph) ────────────────────────────────────────────
async def list_tasks(
    session: AsyncSession,
    *,
    status: str | None = None,
    goal_id: uuid.UUID | None = None,
    assigned_agent: uuid.UUID | None = None,
    limit: int = 100,
) -> list[Task]:
    stmt = select(Task)
    if status is not None:
        stmt = stmt.where(Task.status == status)
    if goal_id is not None:
        stmt = stmt.where(Task.goal_id == goal_id)
    if assigned_agent is not None:
        stmt = stmt.where(Task.assigned_agent == assigned_agent)
    stmt = stmt.order_by(Task.priority.asc(), Task.created_at.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars())


async def get_task(session: AsyncSession, task_id: uuid.UUID) -> Task | None:
    return await session.get(Task, task_id)


async def tasks_for_goal(session: AsyncSession, goal_id: uuid.UUID) -> list[Task]:
    stmt = (
        select(Task)
        .where(Task.goal_id == goal_id)
        .order_by(Task.priority.asc(), Task.created_at.asc())
    )
    return list((await session.execute(stmt)).scalars())
