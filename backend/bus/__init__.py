"""Event bus: Redis Streams transport, envelope, publisher, subscriber,
replay, and dead-letter queue (MVP §9).

Built on Redis Streams (not plain Pub/Sub) so the bus provides consumer groups,
durable persistence, replay, idempotency, and a dead-letter queue while still
delivering messages in real time via blocking reads.
"""
from __future__ import annotations

from bus.client import StreamClient
from bus.dlq import DeadLetterQueue
from bus.envelope import CURRENT_SCHEMA_VERSION, Envelope
from bus.publisher import Publisher
from bus.replay import Replayer
from bus.subscriber import Subscriber
from bus.topics import (
    EVENTS_ALL,
    consumer_group,
    dlq_key,
    events_topic,
    tasks_topic,
)

__all__ = [
    "Envelope",
    "CURRENT_SCHEMA_VERSION",
    "StreamClient",
    "Publisher",
    "Subscriber",
    "Replayer",
    "DeadLetterQueue",
    "EVENTS_ALL",
    "consumer_group",
    "dlq_key",
    "events_topic",
    "tasks_topic",
]
