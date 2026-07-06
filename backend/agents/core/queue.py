"""Execution queue — enqueue agent runs onto arq (Redis-backed).

A thin enqueue surface so the control plane can hand a run to the worker pool
instead of executing it inline. The connection pool is cached and reused across
enqueues. The job itself (``run_agent_job``) lives in :mod:`agents.core.jobs`.
"""
from __future__ import annotations

import uuid
from typing import Any

from arq import create_pool
from arq.connections import RedisSettings

from shared.config import get_settings

_pool: Any = None


def redis_settings() -> RedisSettings:
    """arq Redis settings derived from the app's ``redis_url``.

    arq's stock defaults (``conn_timeout=1s``, ``retry_on_timeout=False``) are
    too aggressive for container networking on some hosts (notably Docker
    Desktop on Windows/macOS): a single >1s connect/reconnect latency raises
    ``TimeoutError`` which, being un-retried, propagates out of the worker's
    poll loop and kills the process — Docker then restart-loops it. We widen the
    connect timeout and enable timeout retries so the worker survives latency
    spikes. Both the enqueue-side pool and the worker use this one factory, so
    the hardening applies uniformly. Values are configurable (see Settings).
    """
    settings = get_settings()
    redis = RedisSettings.from_dsn(settings.redis_url)
    redis.conn_timeout = settings.redis_conn_timeout
    redis.conn_retries = settings.redis_conn_retries
    redis.retry_on_timeout = True
    return redis


async def get_pool() -> Any:
    """Return a cached arq connection pool (created on first use)."""
    global _pool
    if _pool is None:
        _pool = await create_pool(redis_settings())
    return _pool


async def enqueue_agent_run(
    *,
    run_id: uuid.UUID,
    agent_id: uuid.UUID,
    trigger: str,
    input_data: dict[str, Any] | None,
    user_id: uuid.UUID | None = None,
) -> None:
    """Enqueue a ``run_agent_job`` for the worker pool to execute."""
    pool = await get_pool()
    await pool.enqueue_job(
        "run_agent_job",
        run_id=str(run_id),
        agent_id=str(agent_id),
        trigger=trigger,
        input_data=input_data or {},
        user_id=str(user_id) if user_id else None,
    )
