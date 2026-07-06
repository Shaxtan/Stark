"""Declarative schedule registry — the single source of truth for recurring work.

Both the arq worker (``scripts/run_worker.py``, which turns these into real cron
jobs) and the dashboard (``DashboardService.get_brief`` / the Active Schedules
widget, which lists them) read from here, so the two never drift. This module is
pure data + a describe helper — it imports nothing heavy, so the API can import it
without pulling in arq.
"""
from __future__ import annotations

from typing import Any

from shared.config import Settings

#: Recurring CEO goals → real CEO runs (daily at the given UTC hour:minute).
#: Weekly items set ``weekday``. Each becomes an autonomous orchestration through
#: the Execution Engine (trigger=scheduled).
CEO_SCHEDULES: list[dict[str, Any]] = [
    {"name": "morning-brief", "hour": 7, "minute": 0,
     "goal": "Give me a concise morning briefing: the most important current AI/tech "
             "news and anything relevant to my career. Delegate to the specialists."},
    {"name": "daily-career", "hour": 8, "minute": 0,
     "goal": "Review today's job-market and technology trends and advise me on my "
             "next career move. Use the career and news specialists."},
    {"name": "tech-updates", "hour": 13, "minute": 0,
     "goal": "Summarize the latest technology updates developers should know about today."},
    {"name": "weekly-summary", "weekday": "mon", "hour": 9, "minute": 0,
     "goal": "Give me a weekly summary of AI/tech developments and their impact on my career."},
]


def gmail_digest_schedules(sender: str) -> list[dict[str, Any]]:
    """Digest-email CEO goals — active only once a Gmail recipient exists. They
    delegate composition to News, whose gmail_send is frozen for human approval."""
    return [
        {"name": "daily-ai-digest", "hour": 7, "minute": 30,
         "goal": f"Compose today's AI news digest and email it to {sender}. "
                 "Delegate to the News agent to gather and send it."},
        {"name": "weekly-tech-report", "weekday": "fri", "hour": 16, "minute": 0,
         "goal": f"Compose a weekly technology report and email it to {sender}. "
                 "Delegate to the News agent to gather and send it."},
    ]


def _daily_cadence(s: dict[str, Any]) -> str:
    hhmm = f"{s['hour']:02d}:{s['minute']:02d} UTC"
    if "weekday" in s:
        return f"Weekly · {str(s['weekday']).capitalize()} {hhmm}"
    return f"Daily · {hhmm}"


def describe_active_schedules(settings: Settings) -> list[dict[str, Any]]:
    """Every configured recurring job with its cadence + enabled state.

    Mirrors exactly what ``run_worker._build_cron_jobs`` wires, derived from the
    same settings — so the dashboard reflects the worker's real schedule.
    """
    out: list[dict[str, Any]] = [
        {"name": "orphan-reaper", "category": "system",
         "cadence": "Every 5 min", "enabled": True},
    ]

    news_every = max(5, min(settings.news_fetch_interval_minutes, 60))
    out.append({
        "name": "news-fetch", "category": "news",
        "cadence": f"Every {news_every} min",
        "enabled": settings.news_schedule_enabled,
    })

    refl_every = max(5, min(settings.reflection_interval_minutes, 60))
    out.append({
        "name": "reflection-consolidation", "category": "memory",
        "cadence": f"Every {refl_every} min",
        "enabled": settings.reflection_enabled,
    })

    schedules = list(CEO_SCHEDULES)
    if settings.gmail_sender:
        schedules += gmail_digest_schedules(settings.gmail_sender)
    for s in schedules:
        out.append({
            "name": s["name"], "category": "ceo",
            "cadence": _daily_cadence(s),
            "enabled": settings.ceo_schedule_enabled,
        })
    return out
