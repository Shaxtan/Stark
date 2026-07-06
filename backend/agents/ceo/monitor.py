"""CEO runtime supervision — classify a run's delegated children (Phase 6 Obj 5).

The CEO delegates through the Execution Engine and can then supervise: this pass
reads the parent run's child sub-runs (via ``parent_run_id``) and classifies each
as succeeded / failed / running / stalled (running past a window). The CEO calls
it through the ``check_delegations`` tool to decide whether to retry a failed
branch, re-route to another agent, or replan — dynamic adaptation rather than
blindly accepting outcomes. Stall *recovery* for truly stranded runs remains the
orphan reaper's job (``jobs.reap_orphaned_runs``); this pass is the CEO's view.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession


async def supervision_pass(
    session: AsyncSession, parent_run_id: uuid.UUID, *, stall_after_seconds: int = 120
) -> dict[str, Any]:
    """Classify the delegated children of ``parent_run_id``."""
    from app.repositories import agents as agents_repo
    from app.repositories import executions as exec_repo

    children = await exec_repo.get_child_runs(session, parent_run_id)
    names = await agents_repo.names_for(session, [c.agent_id for c in children])
    now = datetime.now(timezone.utc)

    rows: list[dict[str, Any]] = []
    counts = {"succeeded": 0, "failed": 0, "running": 0, "stalled": 0}
    for c in children:
        status = c.status.value
        stalled = False
        if status == "running":
            age = (now - c.started_at).total_seconds()
            stalled = age > stall_after_seconds
            counts["stalled" if stalled else "running"] += 1
        elif status == "success":
            counts["succeeded"] += 1
        else:  # error / timeout
            counts["failed"] += 1
        rows.append(
            {
                "agent": names.get(c.agent_id, "?"),
                "run_id": str(c.id),
                "status": status,
                "stalled": stalled,
                "error": c.error,
                "summary": (c.output_data or {}).get("summary", "")[:200],
            }
        )

    return {
        "children": rows,
        "total": len(rows),
        **counts,
        "needs_attention": counts["failed"] > 0 or counts["stalled"] > 0,
    }
