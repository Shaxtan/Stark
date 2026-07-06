"""Event subscriber (MVP §9).

Consumes a consumer group across one or more topics with at-least-once delivery
and turns it into *effectively-once* processing:

  - Consumer-side idempotency — a per-(group, message) marker is claimed in Redis
    before the handler runs, so a redelivered message is not processed twice (H-02).
  - Bounded retries — a failed message is left unacknowledged and later reclaimed
    via ``XAUTOCLAIM``; once its delivery count reaches ``max_deliveries`` it is
    routed to the DLQ and acknowledged, so nothing retries forever (H-06).
  - Event versioning — a message with a schema version newer than this build
    understands is sent to the DLQ rather than mis-processed (H-07).

The CEO monitors all events by subscribing to the ``events.all`` fan-in topic.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

from redis.asyncio import Redis

from bus.client import StreamClient
from bus.dlq import DeadLetterQueue
from bus.envelope import Envelope

Handler = Callable[[Envelope], Awaitable[None]]

# How long a processed-marker is retained (consumer-side idempotency window).
PROCESSED_TTL_SECONDS = 24 * 60 * 60


class Subscriber:
    """A consumer-group subscriber that delivers envelopes to a handler."""

    def __init__(
        self,
        redis: Redis,
        *,
        group: str,
        consumer: str,
        handler: Handler,
        dlq: DeadLetterQueue | None = None,
        max_deliveries: int = 5,
        batch: int = 10,
        block_ms: int = 5000,
        reclaim_min_idle_ms: int = 30_000,
        processed_ttl_seconds: int = PROCESSED_TTL_SECONDS,
    ) -> None:
        self._redis = redis
        self._stream = StreamClient(redis)
        self._group = group
        self._consumer = consumer
        self._handler = handler
        self._dlq = dlq or DeadLetterQueue(redis)
        self._max_deliveries = max_deliveries
        self._batch = batch
        self._block_ms = block_ms
        self._reclaim_min_idle_ms = reclaim_min_idle_ms
        self._processed_ttl = processed_ttl_seconds
        self._topics: list[str] = []
        self._running = False

    async def subscribe(self, *topics: str) -> None:
        """Register topics and ensure their consumer groups exist."""
        for topic in topics:
            await self._stream.ensure_group(topic, self._group)
            if topic not in self._topics:
                self._topics.append(topic)

    async def poll_once(self) -> int:
        """Run one reclaim + read cycle. Returns the number of entries processed.

        Drives the subscriber deterministically (used by ``run`` and by tests).
        """
        processed = await self._reclaim()
        streams = {topic: ">" for topic in self._topics}
        batches = await self._stream.read_group(
            self._group, self._consumer, streams, count=self._batch, block_ms=self._block_ms
        )
        for stream_name, entries in batches:
            for entry_id, fields in entries:
                await self._process(stream_name, entry_id, fields)
                processed += 1
        return processed

    async def run(self) -> None:
        """Continuously poll until ``stop()`` is called."""
        self._running = True
        while self._running:
            await self.poll_once()

    def stop(self) -> None:
        """Signal the ``run`` loop to exit after the current cycle."""
        self._running = False

    # ── Internals ───────────────────────────────────────────────────────────
    async def _reclaim(self) -> int:
        """Reclaim and reprocess entries stuck pending past the idle threshold."""
        processed = 0
        for topic in self._topics:
            _cursor, entries = await self._stream.autoclaim(
                topic,
                self._group,
                self._consumer,
                min_idle_ms=self._reclaim_min_idle_ms,
                count=self._batch,
            )
            for entry_id, fields in entries:
                await self._process(topic, entry_id, fields)
                processed += 1
        return processed

    async def _process(self, stream: str, entry_id: str, fields: dict[str, str]) -> None:
        # 1. Parse — malformed entries go straight to the DLQ.
        try:
            envelope = Envelope.from_redis_fields(fields)
        except Exception as exc:  # noqa: BLE001 — any parse error is terminal here
            await self._dlq.move_raw(stream, entry_id, fields, error=f"parse error: {exc}")
            await self._stream.ack(stream, self._group, entry_id)
            return

        # 2. Version gate — unsupported future versions are not mis-processed.
        if envelope.schema_version > Envelope.SCHEMA_VERSION:
            await self._dlq.move(
                envelope,
                origin_stream=stream,
                origin_id=entry_id,
                error=f"unsupported schema_version {envelope.schema_version}",
            )
            await self._stream.ack(stream, self._group, entry_id)
            return

        # 3. Consumer-side idempotency — claim a per-(group, message) marker.
        done_key = f"bus:done:{self._group}:{envelope.message_id}"
        first_time = await self._redis.set(done_key, "1", nx=True, ex=self._processed_ttl)
        if not first_time:
            # Already processed by this group — acknowledge the duplicate and skip.
            await self._stream.ack(stream, self._group, entry_id)
            return

        # 4. Handle, with bounded retry / DLQ on failure.
        try:
            await self._handler(envelope)
            await self._stream.ack(stream, self._group, entry_id)
        except Exception as exc:  # noqa: BLE001 — handler failures are routed, not raised
            # Release the marker so a retry is allowed to reprocess.
            await self._redis.delete(done_key)
            deliveries = await self._stream.delivery_count(stream, self._group, entry_id)
            if deliveries >= self._max_deliveries:
                await self._dlq.move(
                    envelope,
                    origin_stream=stream,
                    origin_id=entry_id,
                    error=str(exc),
                    deliveries=deliveries,
                )
                await self._stream.ack(stream, self._group, entry_id)
            # Otherwise leave unacknowledged: it will be reclaimed and retried.
