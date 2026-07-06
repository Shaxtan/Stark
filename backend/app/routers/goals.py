"""Goals router — goals as first-class objects (the top of the work graph).

Repository → Service → Router, auth-gated. Reads are open to any authenticated
user; writes go through the service (validation + detail assembly + commit). The
CEO consults these goals during planning via its goal tools.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.deps import CurrentUser, DbSession
from app.schemas import GoalCreate, GoalDetail, GoalOut, GoalUpdate
from app.services.goals import GoalService

router = APIRouter()


@router.get("", response_model=list[GoalOut])
async def list_goals(
    _user: CurrentUser,
    db: DbSession,
    status: str | None = None,
    limit: int = 100,
) -> list[GoalOut]:
    """List goals, optionally filtered by status (highest priority first)."""
    return await GoalService(db).list_goals(status=status, limit=limit)


@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
async def create_goal(body: GoalCreate, user: CurrentUser, db: DbSession) -> GoalOut:
    """Create a long-term goal (source=user). The CEO plans against it."""
    return await GoalService(db).create(body, user_id=user.id)


@router.get("/{goal_id}", response_model=GoalDetail)
async def get_goal(goal_id: uuid.UUID, _user: CurrentUser, db: DbSession) -> GoalDetail:
    """Return a goal with its decomposed tasks."""
    return await GoalService(db).get(goal_id)


@router.patch("/{goal_id}", response_model=GoalOut)
async def update_goal(
    goal_id: uuid.UUID, body: GoalUpdate, _user: CurrentUser, db: DbSession
) -> GoalOut:
    """Update a goal (status, priority, deadline, milestones, progress, links)."""
    return await GoalService(db).update(goal_id, body)
