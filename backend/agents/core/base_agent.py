"""BaseAgent — lifecycle, bus connectivity, memory access, policy hooks (MVP §4.1).

Every agent: reads tasks.{agent}, subscribes to events.{domain}, writes
episodes/facts, acts ONLY through the Policy Engine, records cost + traces,
heartbeats, and honors the kill switch.

NOTE: structure only — subclasses (CEO, News) implement their graphs.
"""
from __future__ import annotations

from typing import Any


class BaseAgent:
    name: str = "base"

    async def handle_task(self, task: Any) -> Any:
        """Consume a directed command and run the agent's reasoning loop."""
        raise NotImplementedError

    async def propose_action(self, action_type: str, payload: dict, rationale: str) -> Any:
        """Route a side-effecting action through the Policy Engine (never direct)."""
        raise NotImplementedError

    async def heartbeat(self) -> None:
        """Emit a heartbeat to system.health and check the kill switch (H-21)."""
        raise NotImplementedError
