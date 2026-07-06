"""Working memory — Redis TTL scratchpad, private to a task (MVP §8).

Key pattern: ``wm:{task_id}:{slot}``. Entries expire after a TTL so a task's
private state disappears when the task ends. Values are stored as strings; JSON
helpers are provided for structured scratch data.
"""
from __future__ import annotations

import json
from typing import Any

from redis.asyncio import Redis

from shared.config import get_settings


class WorkingMemory:
    """Task-scoped ephemeral key/value store backed by Redis."""

    def __init__(self, redis: Redis, default_ttl_seconds: int | None = None) -> None:
        self._redis = redis
        self._default_ttl = default_ttl_seconds or get_settings().working_memory_ttl_seconds

    @staticmethod
    def _key(task_id: str, slot: str) -> str:
        return f"wm:{task_id}:{slot}"

    async def set(self, task_id: str, slot: str, value: str, ttl_seconds: int | None = None) -> None:
        """Store a string value with a TTL (defaults to the configured TTL)."""
        await self._redis.set(self._key(task_id, slot), value, ex=ttl_seconds or self._default_ttl)

    async def set_json(
        self, task_id: str, slot: str, value: Any, ttl_seconds: int | None = None
    ) -> None:
        """Store a JSON-serializable value with a TTL."""
        await self.set(task_id, slot, json.dumps(value), ttl_seconds)

    async def get(self, task_id: str, slot: str) -> str | None:
        """Return the string value for a slot, or ``None`` if absent/expired."""
        return await self._redis.get(self._key(task_id, slot))

    async def get_json(self, task_id: str, slot: str) -> Any | None:
        """Return the JSON-decoded value for a slot, or ``None`` if absent."""
        raw = await self.get(task_id, slot)
        return None if raw is None else json.loads(raw)

    async def delete(self, task_id: str, slot: str) -> None:
        """Delete a single slot."""
        await self._redis.delete(self._key(task_id, slot))

    async def keys(self, task_id: str) -> list[str]:
        """Return all slot names currently held for a task."""
        prefix = f"wm:{task_id}:"
        found: list[str] = []
        async for key in self._redis.scan_iter(match=f"{prefix}*"):
            found.append(key[len(prefix):])
        return found

    async def clear(self, task_id: str) -> int:
        """Delete all slots for a task. Returns the number of keys removed."""
        batch = [key async for key in self._redis.scan_iter(match=f"wm:{task_id}:*")]
        if not batch:
            return 0
        return await self._redis.delete(*batch)
