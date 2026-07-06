"""Dead Letter Queue (MVP §9, H-06).

Messages that cannot be processed — repeated handler failures, malformed
payloads, or unsupported schema versions — are routed to a per-topic dead-letter
stream (``dlq.<topic>``) instead of being retried forever. Each DLQ entry keeps
the original envelope plus failure metadata, and can be inspected or redriven
back onto its origin topic once the underlying problem is fixed.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from redis.asyncio import Redis

from bus.client import StreamClient, StreamEntry
from bus.envelope import Envelope
from bus.topics import dlq_key

if TYPE_CHECKING:
    from bus.publisher import Publisher


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class DeadLetterQueue:
    """Per-topic dead-letter storage and redrive."""

    def __init__(self, redis: Redis, *, maxlen: int = 100_000) -> None:
        self._stream = StreamClient(redis)
        self._maxlen = maxlen

    async def move(
        self,
        envelope: Envelope,
        *,
        origin_stream: str,
        error: str,
        origin_id: str | None = None,
        deliveries: int = 0,
    ) -> str:
        """Route a parsed envelope to its topic's DLQ with failure metadata."""
        fields = {
            "data": envelope.model_dump_json(),
            "error": error,
            "origin_stream": origin_stream,
            "origin_id": origin_id or "",
            "deliveries": str(deliveries),
            "failed_at": _utcnow_iso(),
        }
        return await self._stream.add(dlq_key(origin_stream), fields, maxlen=self._maxlen)

    async def move_raw(
        self, origin_stream: str, origin_id: str, fields: dict[str, str], *, error: str
    ) -> str:
        """Route an unparseable raw entry to the DLQ (cannot reconstruct an envelope)."""
        entry = {
            **fields,
            "error": error,
            "origin_stream": origin_stream,
            "origin_id": origin_id,
            "failed_at": _utcnow_iso(),
        }
        return await self._stream.add(dlq_key(origin_stream), entry, maxlen=self._maxlen)

    async def length(self, topic: str) -> int:
        """Number of dead-lettered entries for a topic."""
        return await self._stream.length(dlq_key(topic))

    async def list(self, topic: str, *, count: int = 50) -> list[dict[str, Any]]:
        """List DLQ entries for a topic with their failure metadata."""
        entries: list[StreamEntry] = await self._stream.range(dlq_key(topic), count=count)
        return [{"dlq_id": entry_id, **fields} for entry_id, fields in entries]

    async def redrive(self, topic: str, publisher: "Publisher", *, count: int = 100) -> int:
        """Republish DLQ entries back onto their origin topic and remove them.

        Republishes with ``dedupe=False`` so an existing idempotency claim does
        not silently drop the redriven message. Returns the number redriven.
        """
        key = dlq_key(topic)
        entries: list[StreamEntry] = await self._stream.range(key, count=count)
        redriven = 0
        for entry_id, fields in entries:
            data = fields.get("data")
            if data is not None:
                envelope = Envelope.model_validate_json(data)
                await publisher.publish(envelope, dedupe=False)
                redriven += 1
            await self._stream.delete_entries(key, entry_id)
        return redriven

    async def purge(self, topic: str) -> int:
        """Delete the entire DLQ stream for a topic. Returns keys removed (0/1)."""
        return await self._stream.redis.delete(dlq_key(topic))
