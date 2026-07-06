"""Global kill switch — the single, shared pause flag (H-21).

One low-level Redis-backed flag every execution path consults on its hot path
(the Execution Engine, the trigger service, scheduled jobs, and approval
execution). Kept in ``shared`` so both the runtime (``agents/core``) and the app
layer can read it without importing each other. Redis is the fast live cache;
durability + defense-in-depth comes from the append-only ``audit_log`` (every
kill/resume is audited) which the API re-primes this flag from on startup.
"""
from __future__ import annotations

from typing import Any

SYSTEM_PAUSED_KEY = "stark:system:paused"


async def _redis(redis: Any | None) -> Any:
    if redis is not None:
        return redis
    from shared.redis import get_redis

    return get_redis()


async def is_paused(redis: Any | None = None) -> bool:
    """True when the kill switch is engaged (all execution/external actions halt).

    Best-effort: if Redis is unreachable, fail **open** to running (a transient
    Redis blip must not silently pause the whole system)."""
    try:
        val = await (await _redis(redis)).get(SYSTEM_PAUSED_KEY)
    except Exception:
        return False
    if val is None:
        return False
    text = val.decode() if isinstance(val, bytes) else str(val)
    return text == "1"


async def set_paused(paused: bool, redis: Any | None = None) -> None:
    """Engage (``True``) or release (``False``) the kill switch."""
    r = await _redis(redis)
    if paused:
        await r.set(SYSTEM_PAUSED_KEY, "1")
    else:
        await r.set(SYSTEM_PAUSED_KEY, "0")
