"""Best-effort domain-event publishing.

A single place to fire-and-forget an event onto the bus without letting a
transport hiccup break the caller (run state is already durable in Postgres).
Used by the execution engine and the policy engine so neither reimplements the
envelope-build-and-publish dance.
"""
from __future__ import annotations

from typing import Any

from shared.config import get_settings


async def publish_event(
    sender: str,
    event: str,
    payload: dict[str, Any],
    *,
    redis: Any | None = None,
    domain: str = "agent",
) -> None:
    """Publish ``{event, **payload}`` to the domain events stream. Never raises.

    Pass ``redis`` to reuse a shared connection; otherwise a transient one is
    created for this call.
    """
    try:
        from bus.envelope import Envelope
        from bus.publisher import Publisher
        from bus.topics import events_topic
        from shared.schemas import MessageType

        conn = redis
        if conn is None:
            from redis.asyncio import from_url

            conn = from_url(get_settings().redis_url, decode_responses=True)
        env = Envelope(
            type=MessageType.EVENT,
            topic=events_topic(domain),
            sender=sender,
            payload={"event": event, **payload},
        )
        await Publisher(conn).publish(env, dedupe=False)
    except Exception:
        # Bus is best-effort observability; durable state lives in Postgres.
        pass
