"""The structured event envelope (MVP §9.1).

One uniform, schema-versioned envelope carries every message on the bus —
commands, events, queries, responses, approval requests, and heartbeats. This
uniformity is what lets new agents be added without changing the transport.

The envelope is serialized to a single ``data`` field for Redis Streams and is
also persisted to the ``messages`` table for durable replay.
"""
from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field

from shared.schemas import MessageType

# Current envelope schema version (event versioning, H-07). Bump on a breaking
# change to the envelope shape and add an upgrade path in the subscriber.
CURRENT_SCHEMA_VERSION = 1


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Envelope(BaseModel):
    """Uniform bus message envelope."""

    # Unknown fields from a newer producer are ignored for forward compatibility.
    model_config = ConfigDict(extra="ignore")

    SCHEMA_VERSION: ClassVar[int] = CURRENT_SCHEMA_VERSION

    message_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    schema_version: int = CURRENT_SCHEMA_VERSION
    trace_id: str | None = None
    correlation_id: uuid.UUID | None = None
    type: MessageType
    topic: str
    sender: str
    recipient: str | None = None
    priority: int = Field(default=5, ge=1, le=9)
    requires_ack: bool = False
    idempotency_key: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=_utcnow)

    # ── Serialization for Redis Streams ────────────────────────────────────
    def to_redis_fields(self) -> dict[str, str]:
        """Serialize to a flat Redis Stream field map (single JSON ``data`` field)."""
        return {"data": self.model_dump_json()}

    @classmethod
    def from_redis_fields(cls, fields: Mapping[str, str]) -> "Envelope":
        """Reconstruct an envelope from a Redis Stream field map."""
        if "data" not in fields:
            raise ValueError("stream entry is missing the 'data' field")
        return cls.model_validate_json(fields["data"])

    # ── Convenience constructors (agent-to-agent communication) ────────────
    @classmethod
    def command(
        cls,
        *,
        topic: str,
        sender: str,
        recipient: str,
        payload: dict[str, Any],
        idempotency_key: str | None = None,
        correlation_id: uuid.UUID | None = None,
        trace_id: str | None = None,
        priority: int = 5,
        requires_ack: bool = False,
    ) -> "Envelope":
        """A directed command from one actor to a specific agent."""
        return cls(
            type=MessageType.COMMAND,
            topic=topic,
            sender=sender,
            recipient=recipient,
            payload=payload,
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
            trace_id=trace_id,
            priority=priority,
            requires_ack=requires_ack,
        )

    @classmethod
    def event(
        cls,
        *,
        topic: str,
        sender: str,
        payload: dict[str, Any],
        trace_id: str | None = None,
        priority: int = 5,
    ) -> "Envelope":
        """A broadcast observation on the blackboard (mirrored to the CEO fan-in)."""
        return cls(
            type=MessageType.EVENT,
            topic=topic,
            sender=sender,
            payload=payload,
            trace_id=trace_id,
            priority=priority,
        )

    @classmethod
    def query(
        cls,
        *,
        topic: str,
        sender: str,
        recipient: str,
        payload: dict[str, Any],
        correlation_id: uuid.UUID | None = None,
        trace_id: str | None = None,
    ) -> "Envelope":
        """A request expecting a correlated response."""
        return cls(
            type=MessageType.QUERY,
            topic=topic,
            sender=sender,
            recipient=recipient,
            payload=payload,
            correlation_id=correlation_id or uuid.uuid4(),
            trace_id=trace_id,
            requires_ack=True,
        )

    @classmethod
    def response(
        cls,
        *,
        topic: str,
        sender: str,
        recipient: str,
        correlation_id: uuid.UUID,
        payload: dict[str, Any],
        trace_id: str | None = None,
    ) -> "Envelope":
        """A reply carrying the originating query's ``correlation_id``."""
        return cls(
            type=MessageType.RESPONSE,
            topic=topic,
            sender=sender,
            recipient=recipient,
            correlation_id=correlation_id,
            payload=payload,
            trace_id=trace_id,
        )
