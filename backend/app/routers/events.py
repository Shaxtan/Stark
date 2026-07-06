"""Events router — live SSE stream of bus events to the dashboard.

Push-based: each connection tails the ``events.all`` Redis Stream (every
``event`` envelope is mirrored there by the publisher) from the moment it
connects, forwarding new entries as Server-Sent Events. No polling — the read
blocks until the next event or a heartbeat interval, so the feed is real-time
and cheap. Authenticated like the REST API (session cookie via the proxy).
"""
from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.deps import CurrentUser
from bus.client import StreamClient
from bus.envelope import Envelope
from bus.topics import EVENTS_ALL
from shared.config import get_settings

router = APIRouter()

_HEARTBEAT_BLOCK_MS = 15_000  # block this long per read; emit a keep-alive on idle
_MAX_SECONDS = 1800.0  # cap a single connection (EventSource auto-reconnects)


@router.get("/stream")
async def stream_events(_user: CurrentUser) -> StreamingResponse:
    """Server-Sent Events stream of live bus events (type, topic, sender, payload, created_at)."""
    return StreamingResponse(_event_stream(), media_type="text/event-stream")


async def _event_stream() -> AsyncIterator[str]:
    from redis.asyncio import from_url

    redis = from_url(get_settings().redis_url, decode_responses=True)
    client = StreamClient(redis)
    last_id = "$"  # only events emitted after this connection opened
    started = time.monotonic()
    try:
        yield ": connected\n\n"
        while time.monotonic() - started < _MAX_SECONDS:
            entries = await client.tail(
                {EVENTS_ALL: last_id}, count=100, block_ms=_HEARTBEAT_BLOCK_MS
            )
            if not entries:
                yield ": keep-alive\n\n"
                continue
            for _stream, items in entries:
                for entry_id, fields in items:
                    last_id = entry_id
                    try:
                        envelope = Envelope.from_redis_fields(fields)
                    except Exception:
                        continue  # skip a malformed entry, keep tailing
                    yield _sse_event(envelope)
    finally:
        await redis.aclose()


def _sse_event(envelope: Envelope) -> str:
    data = {
        "type": envelope.type.value,
        "topic": envelope.topic,
        "sender": envelope.sender,
        "payload": envelope.payload,
        "created_at": envelope.created_at.isoformat(),
    }
    return f"event: event\ndata: {json.dumps(data, default=str)}\n\n"
