"""Message replay (MVP §9).

Two replay sources:

  - **Stream replay** reads entries still resident in a Redis Stream (fast, but
    bounded by stream trimming).
  - **Durable replay** reconstructs envelopes from the ``messages`` table, which
    is the persistent source of truth and survives stream trimming and restarts.

Replayed envelopes can be redriven onto the bus via a ``Publisher`` (with
publish-side deduplication disabled, since a replay is intentional).
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from redis.asyncio import Redis
from sqlalchemy import select

from bus.client import StreamClient
from bus.envelope import Envelope
from db.models import Message
from db.session import session_scope

if TYPE_CHECKING:
    from bus.publisher import Publisher


class Replayer:
    """Reads historical envelopes from Redis Streams or the messages table."""

    def __init__(self, redis: Redis) -> None:
        self._stream = StreamClient(redis)

    async def from_stream(
        self, topic: str, *, start: str = "-", end: str = "+", count: int | None = None
    ) -> list[Envelope]:
        """Replay envelopes still present in a topic's Redis Stream."""
        entries = await self._stream.range(topic, start=start, end=end, count=count)
        envelopes: list[Envelope] = []
        for _entry_id, fields in entries:
            if "data" in fields:
                envelopes.append(Envelope.from_redis_fields(fields))
        return envelopes

    async def from_database(
        self,
        *,
        topic: str | None = None,
        sender: str | None = None,
        correlation_id: uuid.UUID | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 1000,
    ) -> list[Envelope]:
        """Replay envelopes from the durable ``messages`` table, oldest first."""
        stmt = select(Message).order_by(Message.created_at.asc()).limit(limit)
        if topic is not None:
            stmt = stmt.where(Message.topic == topic)
        if sender is not None:
            stmt = stmt.where(Message.sender == sender)
        if correlation_id is not None:
            stmt = stmt.where(Message.correlation_id == correlation_id)
        if since is not None:
            stmt = stmt.where(Message.created_at >= since)
        if until is not None:
            stmt = stmt.where(Message.created_at <= until)

        async with session_scope() as session:
            rows = (await session.execute(stmt)).scalars().all()
        return [self._row_to_envelope(row) for row in rows]

    async def redrive(self, envelopes: list[Envelope], publisher: "Publisher") -> int:
        """Republish a list of envelopes onto the bus. Returns the count redriven."""
        for envelope in envelopes:
            await publisher.publish(envelope, dedupe=False)
        return len(envelopes)

    @staticmethod
    def _row_to_envelope(row: Message) -> Envelope:
        """Reconstruct an Envelope from a persisted ``messages`` row."""
        return Envelope(
            message_id=row.id,
            schema_version=row.schema_version,
            trace_id=row.trace_id,
            correlation_id=row.correlation_id,
            type=row.type,
            topic=row.topic,
            sender=row.sender,
            recipient=row.recipient,
            priority=row.priority,
            payload=row.payload,
            created_at=row.created_at,
        )
