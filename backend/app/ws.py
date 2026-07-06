"""WebSocket / SSE connection manager for the live activity feed.

Fans out bus events (events.*) to connected dashboard clients. For MVP the
primary transport is SSE via the /events/stream route; this manager backs it.

NOTE: structure only.
"""
from __future__ import annotations

from typing import Any


class ConnectionManager:
    """Tracks connected clients and broadcasts bus events to them."""

    def __init__(self) -> None:
        self._connections: list[Any] = []

    async def connect(self, websocket: Any) -> None:
        raise NotImplementedError

    async def disconnect(self, websocket: Any) -> None:
        raise NotImplementedError

    async def broadcast(self, event: dict[str, Any]) -> None:
        raise NotImplementedError


manager = ConnectionManager()
