"""Tasks router — inspect the work graph (read-only).

Tasks are produced by the runtime as the CEO/coordinator decomposes goals; the
API only reads them (Repository → Service → Router, auth-gated).
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.deps import CurrentUser, DbSession
from app.schemas import TaskOut
from app.services.goals import TaskService

router = APIRouter()


@router.get("", response_model=list[TaskOut])
async def list_tasks(
    _user: CurrentUser,
    db: DbSession,
    status: str | None = None,
    goal_id: uuid.UUID | None = None,
    assigned_agent: uuid.UUID | None = None,
    limit: int = 100,
) -> list[TaskOut]:
    """List tasks, filterable by status / goal / assigned agent."""
    return await TaskService(db).list_tasks(
        status=status, goal_id=goal_id, assigned_agent=assigned_agent, limit=limit
    )


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: uuid.UUID, _user: CurrentUser, db: DbSession) -> TaskOut:
    """Return a single task."""
    return await TaskService(db).get(task_id)