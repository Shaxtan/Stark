"""Cross-cutting enums shared across API, agents, memory, and bus.

These mirror the PostgreSQL native enums defined in db/models.py (MVP §5).
"""
from __future__ import annotations

from enum import StrEnum


class AgentStatus(StrEnum):
    IDLE = "idle"
    RUNNING = "running"
    DEGRADED = "degraded"
    OFFLINE = "offline"


class GoalStatus(StrEnum):
    OPEN = "open"
    PLANNING = "planning"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskStatus(StrEnum):
    QUEUED = "queued"
    DISPATCHED = "dispatched"
    RUNNING = "running"
    BLOCKED = "blocked"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCESS = "success"
    ERROR = "error"
    TIMEOUT = "timeout"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class RiskLevel(StrEnum):
    AUTO = "auto"
    APPROVE = "approve"
    DENY = "deny"


class MessageType(StrEnum):
    COMMAND = "command"
    EVENT = "event"
    QUERY = "query"
    RESPONSE = "response"
    APPROVAL_REQUEST = "approval_request"
    HEARTBEAT = "heartbeat"


class EpisodeKind(StrEnum):
    """Kinds of episodic-memory entries (stored as TEXT in `episodes.kind`)."""

    OBSERVATION = "observation"
    ACTION = "action"
    OUTCOME = "outcome"
    REFLECTION = "reflection"


class OpportunityStatus(StrEnum):
    """Career-opportunity funnel stages (stored as TEXT in `opportunities.status`).

    TEXT + this app-level enum (not a native PG enum) so the funnel can gain
    stages without an enum-alter migration (H-17).
    """

    DISCOVERED = "discovered"
    INTERESTED = "interested"
    APPLIED = "applied"
    INTERVIEWING = "interviewing"
    OFFER = "offer"
    REJECTED = "rejected"
    CLOSED = "closed"
