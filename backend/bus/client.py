"""Low-level Redis Streams transport (MVP §9).

A thin, typed wrapper over the Redis Streams commands used by the publisher,
subscriber, replay, and DLQ layers. Holds no business logic — it only speaks
``XADD`` / ``XREADGROUP`` / ``XACK`` / ``XAUTOCLAIM`` / ``XPENDING`` / ``XRANGE``.

The client is constructed with a ``decode_responses=True`` Redis handle, so all
stream ids and field values are returned as ``str``.
"""
from __future__ import annotations

from redis.asyncio import Redis
from redis.exceptions import ResponseError

# A stream entry as returned by redis-py: (entry_id, {field: value}).
StreamEntry = tuple[str, dict[str, str]]


class StreamClient:
    """Typed accessor for the Redis Streams primitives STARK relies on."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def ensure_group(self, stream: str, group: str) -> None:
        """Create a consumer group (and the stream) if it does not already exist."""
        try:
            await self._redis.xgroup_create(name=stream, groupname=group, id="0", mkstream=True)
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def add(
        self, stream: str, fields: dict[str, str], *, maxlen: int | None = None
    ) -> str:
        """Append an entry (``XADD``). Returns the generated entry id."""
        return await self._redis.xadd(stream, fields, maxlen=maxlen, approximate=True)

    async def read_group(
        self,
        group: str,
        consumer: str,
        streams: dict[str, str],
        *,
        count: int = 10,
        block_ms: int | None = None,
    ) -> list[tuple[str, list[StreamEntry]]]:
        """Read new (never-delivered) entries for a consumer group (``XREADGROUP``)."""
        result = await self._redis.xreadgroup(
            groupname=group,
            consumername=consumer,
            streams=streams,
            count=count,
            block=block_ms,
        )
        return result or []

    async def tail(
        self,
        streams: dict[str, str],
        *,
        count: int = 50,
        block_ms: int = 15000,
    ) -> list[tuple[str, list[StreamEntry]]]:
        """Block for new entries past the given ids (``XREAD``), no consumer group.

        Each caller tails independently — used for fan-out SSE where every
        connection should receive every new entry. Pass ``"$"`` as the id to
        start from "only entries added after this call".
        """
        result = await self._redis.xread(streams, count=count, block=block_ms)
        return result or []

    async def ack(self, stream: str, group: str, *entry_ids: str) -> int:
        """Acknowledge processing of one or more entries (``XACK``)."""
        if not entry_ids:
            return 0
        return await self._redis.xack(stream, group, *entry_ids)

    async def autoclaim(
        self,
        stream: str,
        group: str,
        consumer: str,
        *,
        min_idle_ms: int,
        start: str = "0-0",
        count: int = 10,
    ) -> tuple[str, list[StreamEntry]]:
        """Reclaim entries idle longer than ``min_idle_ms`` (``XAUTOCLAIM``).

        Returns ``(next_cursor, claimed_entries)``. Entries deleted from the
        stream while pending are filtered out.
        """
        result = await self._redis.xautoclaim(
            name=stream,
            groupname=group,
            consumername=consumer,
            min_idle_time=min_idle_ms,
            start_id=start,
            count=count,
        )
        # redis-py returns (cursor, claimed) on server <7 and
        # (cursor, claimed, deleted) on server >=7.
        next_cursor = result[0]
        claimed = result[1]
        entries = [(eid, fields) for eid, fields in claimed if fields is not None]
        return next_cursor, entries

    async def delivery_count(self, stream: str, group: str, entry_id: str) -> int:
        """Return how many times an entry has been delivered (``XPENDING``)."""
        pending = await self._redis.xpending_range(
            name=stream, groupname=group, min=entry_id, max=entry_id, count=1
        )
        if not pending:
            return 0
        return int(pending[0]["times_delivered"])

    async def range(
        self, stream: str, *, start: str = "-", end: str = "+", count: int | None = None
    ) -> list[StreamEntry]:
        """Read entries by id range (``XRANGE``) — used for replay and DLQ reads."""
        return await self._redis.xrange(stream, min=start, max=end, count=count)

    async def length(self, stream: str) -> int:
        """Number of entries in a stream (``XLEN``)."""
        return await self._redis.xlen(stream)

    async def delete_entries(self, stream: str, *entry_ids: str) -> int:
        """Delete specific entries from a stream (``XDEL``)."""
        if not entry_ids:
            return 0
        return await self._redis.xdel(stream, *entry_ids)

    async def trim(self, stream: str, *, maxlen: int) -> int:
        """Trim a stream to an approximate maximum length (``XTRIM``)."""
        return await self._redis.xtrim(stream, maxlen=maxlen, approximate=True)

    @property
    def redis(self) -> Redis:
        """The underlying Redis handle (for idempotency keys and flags)."""
        return self._redis
