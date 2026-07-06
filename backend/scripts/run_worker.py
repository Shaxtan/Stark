"""arq worker entrypoint — executes queued agent runs and scheduled jobs.

Container CMD for Dockerfile.worker (``python -m scripts.run_worker``). The
worker calls the same :class:`ExecutionEngine` as inline execution, so a queued
run is identical to an inline one. Stateless — scale with ``--scale worker=N``.

Scheduled work uses arq cron: the orphan reaper runs every 5 minutes (and once
on startup) to fail runs stranded by a crashed process. (A scheduled goal → CEO
job is a future addition, pending the CEO planner.)
"""
from __future__ import annotations

from typing import Any

from collections.abc import Awaitable, Callable

from arq import cron, run_worker

from agents.core.jobs import (
    reap_orphaned_runs,
    run_agent_job,
    scheduled_ceo_goal,
    scheduled_news_fetch,
)
from agents.core.queue import redis_settings
from agents.core.reflection import run_reflection
from agents.core.schedules import CEO_SCHEDULES, gmail_digest_schedules
from shared.config import get_settings


async def _on_startup(ctx: dict[str, Any]) -> None:
    """Clean up runs orphaned by a prior crash as soon as the worker comes up."""
    await reap_orphaned_runs()


def _make_ceo_cron(goal: str, name: str) -> Callable[[dict[str, Any]], Awaitable[Any]]:
    """A named cron coroutine that runs one recurring CEO goal (arq passes no args)."""
    async def _job(ctx: dict[str, Any]) -> Any:
        return await scheduled_ceo_goal(ctx, goal=goal, name=name)

    _job.__name__ = f"ceo_{name.replace('-', '_')}"
    return _job


def _build_cron_jobs() -> list:
    """Cron schedule: orphan reaper (always) + news fetch + reflection consolidation
    + autonomous CEO goals. All run through the Execution Engine.

    Interval jobs are minute-of-hour based — they fire at ``range(0, 60, N)`` (at
    N=60, once per hour at minute 0). CEO goals are daily/weekly at a fixed hour.
    """
    jobs = [cron(reap_orphaned_runs, minute=set(range(0, 60, 5)))]  # every 5 min
    settings = get_settings()

    if settings.news_schedule_enabled:
        every = max(5, min(settings.news_fetch_interval_minutes, 60))
        minutes = {0} if every >= 60 else set(range(0, 60, every))
        jobs.append(cron(scheduled_news_fetch, minute=minutes))

    if settings.reflection_enabled:
        every = max(5, min(settings.reflection_interval_minutes, 60))
        minutes = {0} if every >= 60 else set(range(0, 60, every))
        jobs.append(cron(run_reflection, minute=minutes))

    if settings.ceo_schedule_enabled:
        schedules = list(CEO_SCHEDULES)
        # Digest EMAILS activate only once Gmail is connected (a recipient exists).
        # They run as CEO goals that delegate composition to News, whose gmail_send
        # is frozen for human approval — so a scheduled digest queues an approval.
        if settings.gmail_sender:
            schedules += gmail_digest_schedules(settings.gmail_sender)
        for s in schedules:
            kwargs: dict[str, Any] = {"hour": s["hour"], "minute": s["minute"]}
            if "weekday" in s:
                kwargs["weekday"] = s["weekday"]
            jobs.append(
                cron(_make_ceo_cron(s["goal"], s["name"]), name=s["name"], **kwargs)  # type: ignore[arg-type]
            )

    return jobs


class WorkerSettings:
    """arq worker configuration."""

    functions = [run_agent_job]
    cron_jobs = _build_cron_jobs()
    redis_settings = redis_settings()
    on_startup = _on_startup
    max_jobs = 10


if __name__ == "__main__":
    run_worker(WorkerSettings)  # type: ignore[arg-type]
