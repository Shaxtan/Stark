"""Scheduled triggers that feed goals to the CEO (MVP §1, §10).

Phase 1 canonical schedule: weekday 07:00 "morning news brief"
(Settings.morning_brief_cron). For MVP the scheduler runs in-process in the API.

NOTE: structure only.
"""
from __future__ import annotations

from typing import Any


def build_scheduler() -> Any:
    """Construct and configure the APScheduler instance with Phase-1 triggers."""
    raise NotImplementedError


async def emit_morning_brief_goal() -> None:
    """Trigger callback: create the 'morning brief' goal and hand to the CEO."""
    raise NotImplementedError
