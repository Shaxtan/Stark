"""Goal tools — let the CEO align its work with the operator's long-term goals.

All AUTO / ``side_effecting=False`` (internal reads/writes over the operator's own
goals, like ``remember`` / ``save_opportunity`` — no external side effect). They
follow the platform tool convention: **reuse the goals repository** (lazy-imported,
cycle-safe) so query logic is never duplicated, and they do NOT commit — the
execution engine owns the run's transaction. Goals are created by the operator
(they carry a ``user_id``); the CEO reads them and records progress/links.
"""
from __future__ import annotations

import uuid
from typing import Any

from agents.core.tooling import ToolContext, tool


def _goal_brief(goal: Any) -> dict[str, Any]:
    details = goal.details or {}
    milestones = details.get("milestones") or []
    done = sum(1 for m in milestones if m.get("done"))
    status = goal.status.value if hasattr(goal.status, "value") else str(goal.status)
    return {
        "id": str(goal.id),
        "title": goal.title,
        "status": status,
        "priority": goal.priority,
        "deadline": details.get("deadline"),
        "milestones": f"{done}/{len(milestones)}" if milestones else None,
        "success_criteria": details.get("success_criteria") or [],
    }


@tool(
    name="list_goals",
    description=(
        "List the operator's long-term goals (highest priority first). Call this "
        "when planning so your work advances what the operator actually cares about "
        "— prefer subtasks that move an active goal forward. Pass status='open' or "
        "'in_progress' to focus on live goals."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "status": {"type": "string", "description": "Optional status filter."},
        },
    },
)
async def list_goals(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.repositories import goals as repo

    status = str(args.get("status", "")).strip().lower() or None
    rows = await repo.list_goals(ctx.session, status=status, limit=25)
    return {"goals": [_goal_brief(g) for g in rows], "count": len(rows)}


@tool(
    name="get_goal",
    description="Get one goal in full (description, milestones, success criteria, links) by id.",
    input_schema={
        "type": "object",
        "properties": {"goal_id": {"type": "string"}},
        "required": ["goal_id"],
    },
)
async def get_goal(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.repositories import goals as repo

    try:
        goal_id = uuid.UUID(str(args.get("goal_id", "")))
    except ValueError:
        return {"error": "goal_id must be a valid uuid"}
    goal = await repo.get_goal(ctx.session, goal_id)
    if goal is None:
        return {"found": False, "goal_id": str(goal_id)}
    details = goal.details or {}
    return {"found": True, **_goal_brief(goal), "description": goal.description,
            "links": details.get("links") or {}}


@tool(
    name="update_goal_progress",
    description=(
        "Record progress on a goal after doing work that advances it: set an explicit "
        "progress percent (0-100) and/or move its status (open → planning → in_progress "
        "→ done). Use this so the operator's dashboard reflects what actually happened."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "goal_id": {"type": "string"},
            "progress": {"type": "integer", "description": "0-100."},
            "status": {"type": "string", "description": "New lifecycle status."},
        },
        "required": ["goal_id"],
    },
)
async def update_goal_progress(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.repositories import goals as repo
    from shared.schemas import GoalStatus

    try:
        goal_id = uuid.UUID(str(args.get("goal_id", "")))
    except ValueError:
        return {"error": "goal_id must be a valid uuid"}
    goal = await repo.get_goal(ctx.session, goal_id)
    if goal is None:
        return {"found": False, "goal_id": str(goal_id)}

    updates: dict[str, Any] = {}
    details = dict(goal.details or {})
    if "progress" in args and args["progress"] is not None:
        details["progress"] = max(0, min(100, int(args["progress"])))
        updates["details"] = details
    new_status = str(args.get("status", "")).strip().lower()
    if new_status:
        if new_status not in {s.value for s in GoalStatus}:
            return {"error": f"invalid status {new_status!r}"}
        updates["status"] = new_status
    if not updates:
        return {"error": "provide progress and/or status"}

    await repo.update_goal(ctx.session, goal, **updates)
    await ctx.emit("info", f"goal progress updated: {goal.title}", {"node": "goals"})
    return {"updated": True, "goal_id": str(goal_id), "status": updates.get("status")}


@tool(
    name="link_goal_run",
    description=(
        "Link the CURRENT run (this orchestration) to a goal so the goal shows which "
        "runs advanced it. Call this when the work you just did contributes to a "
        "specific goal."
    ),
    input_schema={
        "type": "object",
        "properties": {"goal_id": {"type": "string"}},
        "required": ["goal_id"],
    },
)
async def link_goal_run(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.repositories import goals as repo

    try:
        goal_id = uuid.UUID(str(args.get("goal_id", "")))
    except ValueError:
        return {"error": "goal_id must be a valid uuid"}
    goal = await repo.get_goal(ctx.session, goal_id)
    if goal is None:
        return {"found": False, "goal_id": str(goal_id)}

    details = dict(goal.details or {})
    links = dict(details.get("links") or {})
    runs = list(links.get("runs") or [])
    run_id = str(ctx.run_id)
    if run_id not in runs:
        runs.append(run_id)
    links["runs"] = runs
    details["links"] = links
    await repo.update_goal(ctx.session, goal, details=details)
    return {"linked": True, "goal_id": str(goal_id), "run_id": run_id}
