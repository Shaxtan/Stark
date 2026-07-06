"""Integration tests for the Event Bus (Redis Streams + Postgres persistence).

Exercise the real Redis and PostgreSQL services. Skipped automatically when
those are unreachable. Run with the stack up and migrations applied:

    cd infrastructure && docker compose up -d postgres redis
    cd ../backend && alembic upgrade head
    pytest tests/test_bus.py -v
"""
from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import select, text

from bus import DeadLetterQueue, Envelope, Publisher, Replayer, Subscriber
from bus.client import StreamClient
from bus.topics import EVENTS_ALL, consumer_group
from db.models import Message
from db.session import session_scope
from shared.redis import get_redis


# ── Availability guards ─────────────────────────────────────────────────────
async def _db_ready() -> bool:
    try:
        async with session_scope() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def _redis_ready() -> bool:
    try:
        return bool(await get_redis().ping())
    except Exception:
        return False


@pytest.fixture
async def require_redis():
    if not await _redis_ready():
        pytest.skip("Redis not reachable; bring the stack up")


@pytest.fixture
async def require_stack():
    if not await _redis_ready() or not await _db_ready():
        pytest.skip("Redis/Postgres not reachable; bring the stack up and run migrations")


def _topic() -> str:
    return f"events.test.{uuid.uuid4().hex}"


async def _drain(sub: Subscriber, rounds: int = 5) -> int:
    total = 0
    for _ in range(rounds):
        total += await sub.poll_once()
    return total


# ── 3 + 4. Persistence + real-time delivery ─────────────────────────────────
async def test_publish_persists_streams_and_mirrors(require_stack):
    redis = get_redis()
    pub = Publisher(redis)
    sc = StreamClient(redis)
    topic = _topic()

    env = Envelope.event(topic=topic, sender="news", payload={"headline": "hello"})
    msg_id = await pub.publish(env)
    assert msg_id == str(env.message_id)

    # Transport: present on the topic stream.
    assert await sc.length(topic) == 1
    # CEO monitoring: mirrored to the events.all fan-in (requirement #10).
    mirrored = await sc.range(EVENTS_ALL, count=1000)
    assert any(Envelope.from_redis_fields(f).message_id == env.message_id for _i, f in mirrored)

    # Persistence: durable row in the messages table.
    async with session_scope() as session:
        row = (await session.execute(select(Message).where(Message.id == env.message_id))).scalar_one()
        assert row.topic == topic and row.payload == {"headline": "hello"}


# ── 4. Publish-side idempotency ─────────────────────────────────────────────
async def test_publish_idempotent(require_stack):
    redis = get_redis()
    pub = Publisher(redis)
    sc = StreamClient(redis)
    topic = _topic()

    env = Envelope.command(
        topic=topic, sender="ceo", recipient="news", payload={"x": 1},
        idempotency_key=f"idem-{uuid.uuid4().hex}",
    )
    first = await pub.publish(env)
    second = await pub.publish(env)  # same idempotency_key
    assert first == second
    assert await sc.length(topic) == 1  # published exactly once


# ── 1 + 9. Delivery to a handler, then acknowledged ─────────────────────────
async def test_subscriber_delivers_and_acks(require_redis):
    redis = get_redis()
    pub = Publisher(redis, persist=False)
    topic = _topic()
    received: list[Envelope] = []

    async def handler(env: Envelope) -> None:
        received.append(env)

    sub = Subscriber(redis, group=consumer_group(f"g{uuid.uuid4().hex}"),
                     consumer="c1", handler=handler, block_ms=100)
    await sub.subscribe(topic)
    await pub.publish(Envelope.command(topic=topic, sender="ceo", recipient="news", payload={"n": 1}))

    await _drain(sub)
    assert len(received) == 1 and received[0].payload == {"n": 1}


# ── 2/4. Consumer-side effectively-once on redelivery ───────────────────────
async def test_subscriber_effectively_once(require_redis):
    redis = get_redis()
    sc = StreamClient(redis)
    topic = _topic()
    calls: list[uuid.UUID] = []

    async def handler(env: Envelope) -> None:
        calls.append(env.message_id)

    sub = Subscriber(redis, group=consumer_group(f"g{uuid.uuid4().hex}"),
                     consumer="c1", handler=handler, block_ms=100)
    await sub.subscribe(topic)

    env = Envelope.event(topic=topic, sender="news", payload={"k": "v"})
    fields = env.to_redis_fields()
    await sc.add(topic, fields)   # original
    await sc.add(topic, fields)   # duplicate (same message_id, new stream id)

    await _drain(sub)
    assert calls.count(env.message_id) == 1  # processed exactly once


# ── 6. Dead-letter queue on repeated failure ────────────────────────────────
async def test_dlq_on_failure(require_redis):
    redis = get_redis()
    pub = Publisher(redis, persist=False)
    dlq = DeadLetterQueue(redis)
    topic = _topic()

    async def failing(env: Envelope) -> None:
        raise RuntimeError("boom")

    sub = Subscriber(redis, group=consumer_group(f"g{uuid.uuid4().hex}"),
                     consumer="c1", handler=failing, dlq=dlq,
                     max_deliveries=1, block_ms=100)
    await sub.subscribe(topic)
    await pub.publish(Envelope.event(topic=topic, sender="news", payload={"bad": True}))

    await _drain(sub)
    assert await dlq.length(topic) == 1
    entries = await dlq.list(topic)
    assert entries[0]["error"] == "boom"


# ── 6. Malformed entry routed to DLQ ────────────────────────────────────────
async def test_malformed_entry_to_dlq(require_redis):
    redis = get_redis()
    sc = StreamClient(redis)
    dlq = DeadLetterQueue(redis)
    topic = _topic()
    handled: list[Envelope] = []

    async def handler(env: Envelope) -> None:
        handled.append(env)

    sub = Subscriber(redis, group=consumer_group(f"g{uuid.uuid4().hex}"),
                     consumer="c1", handler=handler, dlq=dlq, block_ms=100)
    await sub.subscribe(topic)
    await sc.add(topic, {"garbage": "no data field"})

    await _drain(sub)
    assert not handled
    assert await dlq.length(topic) == 1


# ── 7. Unsupported schema version routed to DLQ ─────────────────────────────
async def test_future_version_to_dlq(require_redis):
    redis = get_redis()
    sc = StreamClient(redis)
    dlq = DeadLetterQueue(redis)
    topic = _topic()
    handled: list[Envelope] = []

    async def handler(env: Envelope) -> None:
        handled.append(env)

    sub = Subscriber(redis, group=consumer_group(f"g{uuid.uuid4().hex}"),
                     consumer="c1", handler=handler, dlq=dlq, block_ms=100)
    await sub.subscribe(topic)

    env = Envelope.event(topic=topic, sender="news", payload={})
    data = json.loads(env.model_dump_json())
    data["schema_version"] = 99
    await sc.add(topic, {"data": json.dumps(data)})

    await _drain(sub)
    assert not handled
    assert await dlq.length(topic) == 1


# ── 6. DLQ redrive back onto the topic ──────────────────────────────────────
async def test_dlq_redrive(require_redis):
    redis = get_redis()
    pub = Publisher(redis, persist=False)
    dlq = DeadLetterQueue(redis)
    topic = _topic()

    async def failing(env: Envelope) -> None:
        raise RuntimeError("nope")

    bad_sub = Subscriber(redis, group=consumer_group(f"g{uuid.uuid4().hex}"),
                         consumer="c1", handler=failing, dlq=dlq,
                         max_deliveries=1, block_ms=100)
    await bad_sub.subscribe(topic)
    await pub.publish(Envelope.event(topic=topic, sender="news", payload={"id": 7}))
    await _drain(bad_sub)
    assert await dlq.length(topic) == 1

    # Fix the consumer, redrive, and confirm successful processing.
    received: list[Envelope] = []

    async def good(env: Envelope) -> None:
        received.append(env)

    good_sub = Subscriber(redis, group=consumer_group(f"g{uuid.uuid4().hex}"),
                          consumer="c1", handler=good, block_ms=100)
    await good_sub.subscribe(topic)
    redriven = await dlq.redrive(topic, pub)
    assert redriven == 1
    await _drain(good_sub)
    assert len(received) == 1 and received[0].payload == {"id": 7}
    assert await dlq.length(topic) == 0


# ── 5. Replay from stream and from the durable messages table ───────────────
async def test_replay_stream_and_database(require_stack):
    redis = get_redis()
    pub = Publisher(redis)
    replay = Replayer(redis)
    topic = _topic()

    sent = []
    for i in range(3):
        env = Envelope.event(topic=topic, sender="news", payload={"i": i})
        await pub.publish(env)
        sent.append(env.message_id)

    from_stream = await replay.from_stream(topic)
    assert [e.message_id for e in from_stream] == sent

    from_db = await replay.from_database(topic=topic)
    assert [e.message_id for e in from_db] == sent
    assert all(e.payload["i"] == i for i, e in enumerate(from_db))
