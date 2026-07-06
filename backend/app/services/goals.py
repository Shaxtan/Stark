"""GoalService / TaskService — business logic for the work-graph API.

Goals are first-class objects (Phase 8): flat create/update fields are assembled
into the single ``goals.details`` JSONB seam, effective progress is derived from
milestones (or an explicit override, or status), and cross-links to the rest of
the system are stored as ids (no duplicate storage). The CEO's goal tools reuse
the same repository so query logic lives in exactly one place.
"""
from __future__ import annotations

import uuid

from fastapi import HTTPException, status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import agents as agents_repo
from app.repositories import goals as repo
from app.schemas import (
    GoalCreate,
    GoalDetail,
    GoalLinks,
    GoalOut,
    GoalUpdate,
    Milestone,
    MilestoneIn,
    TaskOut,
)
from db.models import Goal, Task
from shared.schemas import GoalStatus

_VALID_STATUSES = {s.value for s in GoalStatus}
# Fallback progress by lifecycle state when a goal carries no milestones and no
# explicit override.
_STATUS_PROGRESS = {
    GoalStatus.OPEN.value: 0,
    GoalStatus.PLANNING.value: 10,
    GoalStatus.IN_PROGRESS.value: 50,
    GoalStatus.DONE.value: 100,
    GoalStatus.FAILED.value: 0,
    GoalStatus.CANCELLED.value: 0,
}


def validate_status(value: str) -> str:
    normalised = (value or "").strip().lower()
    if normalised not in _VALID_STATUSES:
        raise HTTPException(
            http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"invalid status {value!r}; expected one of {sorted(_VALID_STATUSES)}",
        )
    return normalised


def validate_priority(value: int | None) -> int | None:
    if value is None:
        return None
    if not 1 <= value <= 10:
        raise HTTPException(
            http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            "priority must be between 1 (highest) and 10 (lowest)",
        )
    return value


def _normalise_milestones(items: list[MilestoneIn]) -> list[dict]:
    """Assign a stable id to any milestone that lacks one; return plain dicts."""
    out: list[dict] = []
    for m in items:
        out.append(
            {
                "id": m.id or uuid.uuid4().hex[:12],
                "title": m.title,
                "done": bool(m.done),
                "due": m.due,
            }
        )
    return out


def _effective_progress(details: dict, status: str) -> int:
    milestones = details.get("milestones") or []
    if milestones:
        done = sum(1 for m in milestones if m.get("done"))
        return round(done / len(milestones) * 100)
    explicit = details.get("progress")
    if isinstance(explicit, (int, float)):
        return max(0, min(100, int(explicit)))
    return _STATUS_PROGRESS.get(status, 0)


class GoalService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── reads ───────────────────────────────────────────────────────────────
    async def list_goals(
        self, *, status: str | None = None, limit: int = 100
    ) -> list[GoalOut]:
        if status is not None:
            status = validate_status(status)
        rows = await repo.list_goals(self.session, status=status, limit=limit)
        counts = await repo.task_counts_for(self.session, [g.id for g in rows])
        return [self._to_out(g, task_count=counts.get(g.id, 0)) for g in rows]

    async def get(self, goal_id: uuid.UUID) -> GoalDetail:
        goal = await self._require(goal_id)
        tasks = await repo.tasks_for_goal(self.session, goal_id)
        names = await agents_repo.names_for(
            self.session, [t.assigned_agent for t in tasks if t.assigned_agent]
        )
        base = self._to_out(goal, task_count=len(tasks))
        return GoalDetail(
            **base.model_dump(),
            tasks=[self._to_task(t, names) for t in tasks],
        )

    # ── writes ──────────────────────────────────────────────────────────────
    async def create(self, data: GoalCreate, *, user_id: uuid.UUID) -> GoalOut:
        status = validate_status(data.status)
        validate_priority(data.priority)
        details = {
            "deadline": data.deadline,
            "success_criteria": list(data.success_criteria or []),
            "milestones": _normalise_milestones(data.milestones or []),
            "links": GoalLinks().model_dump(),
        }
        goal = await repo.create_goal(
            self.session,
            user_id=user_id,
            title=data.title,
            description=data.description,
            status=status,
            priority=data.priority,
            details=details,
        )
        return await self._commit_and_serialize(goal)

    async def update(self, goal_id: uuid.UUID, data: GoalUpdate) -> GoalOut:
        goal = await self._require(goal_id)
        fields = data.model_dump(exclude_unset=True)

        # Column-level fields.
        col_updates: dict = {}
        if "title" in fields and fields["title"] is not None:
            col_updates["title"] = fields["title"]
        if "description" in fields:
            col_updates["description"] = fields["description"]
        if "priority" in fields and fields["priority"] is not None:
            col_updates["priority"] = validate_priority(fields["priority"])
        if "status" in fields and fields["status"] is not None:
            col_updates["status"] = validate_status(fields["status"])

        # Merge detail-level fields onto the existing JSONB (copy so SQLAlchemy
        # sees a new object and flags the column dirty).
        details = dict(goal.details or {})
        if "deadline" in fields:
            details["deadline"] = fields["deadline"]
        if "success_criteria" in fields and fields["success_criteria"] is not None:
            details["success_criteria"] = list(fields["success_criteria"])
        if data.milestones is not None:
            details["milestones"] = _normalise_milestones(data.milestones)
        if "progress" in fields and fields["progress"] is not None:
            details["progress"] = max(0, min(100, int(fields["progress"])))
        if data.links is not None:
            details["links"] = data.links.model_dump()

        await repo.update_goal(self.session, goal, details=details, **col_updates)
        return await self._commit_and_serialize(goal)

    # ── helpers ─────────────────────────────────────────────────────────────
    async def _commit_and_serialize(self, goal: Goal) -> GoalOut:
        await self.session.commit()
        await self.session.refresh(goal)
        count = (await repo.task_counts_for(self.session, [goal.id])).get(goal.id, 0)
        return self._to_out(goal, task_count=count)

    async def _require(self, goal_id: uuid.UUID) -> Goal:
        goal = await repo.get_goal(self.session, goal_id)
        if goal is None:
            raise HTTPException(http_status.HTTP_404_NOT_FOUND, "goal not found")
        return goal

    @staticmethod
    def _to_out(goal: Goal, *, task_count: int) -> GoalOut:
        details = goal.details or {}
        status = goal.status.value if hasattr(goal.status, "value") else str(goal.status)
        links_raw = details.get("links") or {}
        return GoalOut(
            id=goal.id,
            title=goal.title,
            description=goal.description,
            status=status,
            source=goal.source,
            priority=goal.priority,
            deadline=details.get("deadline"),
            success_criteria=list(details.get("success_criteria") or []),
            milestones=[Milestone(**m) for m in (details.get("milestones") or [])],
            progress=_effective_progress(details, status),
            links=GoalLinks(**{k: list(v) for k, v in links_raw.items() if k in GoalLinks.model_fields}),
            task_count=task_count,
            created_at=goal.created_at,
            updated_at=goal.updated_at,
        )

    @staticmethod
    def _to_task(task: Task, names: dict) -> TaskOut:
        out = TaskOut.model_validate(task)
        if task.assigned_agent:
            out.assigned_agent_name = names.get(task.assigned_agent)
        return out


class TaskService:
    """Read-only inspection of the work graph (tasks are produced by the runtime)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_tasks(
        self,
        *,
        status: str | None = None,
        goal_id: uuid.UUID | None = None,
        assigned_agent: uuid.UUID | None = None,
        limit: int = 100,
    ) -> list[TaskOut]:
        rows = await repo.list_tasks(
            self.session,
            status=status,
            goal_id=goal_id,
            assigned_agent=assigned_agent,
            limit=limit,
        )
        names = await agents_repo.names_for(
            self.session, [t.assigned_agent for t in rows if t.assigned_agent]
        )
        return [GoalService._to_task(t, names) for t in rows]

    async def get(self, task_id: uuid.UUID) -> TaskOut:
        task = await repo.get_task(self.session, task_id)
        if task is None:
            raise HTTPException(http_status.HTTP_404_NOT_FOUND, "task not found")
        names = await agents_repo.names_for(
            self.session, [task.assigned_agent] if task.assigned_agent else []
        )
        return GoalService._to_task(task, names)
