"""Shared async Redis client.

One connection pool serves working memory, the bus, the queue, and caching
(MVP §7). ``decode_responses=True`` so string values round-trip as ``str``.
"""
from __future__ import annotations

from redis.asyncio import Redis

from shared.config import get_settings

_client: Redis | None = None


def get_redis() -> Redis:
    """Return the process-wide async Redis client (lazily constructed)."""
    global _client
    if _client is None:
        _client = Redis.from_url(
            get_settings().redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return _client


async def close_redis() -> None:
    """Close the Redis client and its pool (call on application shutdown)."""
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
