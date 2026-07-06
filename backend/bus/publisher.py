"""Event publisher (MVP §9).

Publishing an envelope:
  1. (optional) Publish-side idempotency — an ``idempotency_key`` is claimed in
     Redis so the same logical message is never published twice (H-02).
  2. Durable persistence — the envelope is written to the ``messages`` table via
     an idempotent INSERT … ON CONFLICT DO NOTHING (replay source of truth).
  3. Transport — the envelope is appended to its topic's Redis Stream.
  4. CEO monitoring — ``event`` envelopes are mirrored to the ``events.all``
     fan-in stream so the CEO can observe all events from one place.
"""
from __future__ import annotations

from redis.asyncio import Redis
from sqlalchemy.dialects.postgresql import insert as pg_insert

from bus.client import StreamClient
from bus.envelope import Envelope
from bus.topics import EVENTS_ALL
from db.models import Message
from db.session import session_scope
from shared.schemas import MessageType

# How long a publish-side idempotency claim is retained.
IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60


class Publisher:
    """Publishes envelopes with durability, idempotency, and event fan-in."""

    def __init__(
        self,
        redis: Redis,
        *,
        mirror_events: bool = True,
        stream_maxlen: int = 100_000,
        persist: bool = True,
    ) -> None:
        self._redis = redis
        self._stream = StreamClient(redis)
        self._mirror_events = mirror_events
        self._maxlen = stream_maxlen
        self._persist = persist

    async def publish(self, envelope: Envelope, *, dedupe: bool = True) -> str:
        """Publish an envelope. Returns the logical message id (``message_id``).

        ``dedupe=False`` bypasses the publish-side idempotency claim — used when
        intentionally redriving a message (replay / DLQ).
        """
        if dedupe and envelope.idempotency_key:
            claim_key = f"bus:idem:{envelope.idempotency_key}"
            claimed = await self._redis.set(
                claim_key, str(envelope.message_id), nx=True, ex=IDEMPOTENCY_TTL_SECONDS
            )
            if not claimed:
                # Already published under this key — return the original id.
                existing = await self._redis.get(claim_key)
                return existing or str(envelope.message_id)

        if self._persist:
            await self._persist_message(envelope)

        fields = envelope.to_redis_fields()
        await self._stream.add(envelope.topic, fields, maxlen=self._maxlen)

        if self._mirror_events and envelope.type == MessageType.EVENT:
            await self._stream.add(EVENTS_ALL, fields, maxlen=self._maxlen)

        return str(envelope.message_id)

    async def _persist_message(self, envelope: Envelope) -> None:
        """Write the envelope to the ``messages`` table (idempotent on id)."""
        stmt = (
            pg_insert(Message)
            .values(
                id=envelope.message_id,
                trace_id=envelope.trace_id,
                correlation_id=envelope.correlation_id,
                type=envelope.type,
                topic=envelope.topic,
                sender=envelope.sender,
                recipient=envelope.recipient,
                priority=envelope.priority,
                schema_version=envelope.schema_version,
                payload=envelope.payload,
                created_at=envelope.created_at,
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )
        async with session_scope() as session:
            await session.execute(stmt)
