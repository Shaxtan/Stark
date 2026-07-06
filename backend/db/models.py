"""SQLAlchemy ORM models — the 16 Phase-1 tables (MVP §5).

The executable source of truth for the schema is the Alembic migration
(db/migrations/versions/0001_initial_schema.py); these models mirror it exactly
and are what the application queries against.

Tables:
    users, agents, agent_health, goals, tasks, agent_runs, messages,
    episodes, facts, playbooks, kb_documents, kb_chunks, approvals,
    audit_log, integrations, cost_ledger

Deferred to Phase 5 (Trading): signals, orders, positions.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    REAL,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from shared.config import get_settings
from shared.schemas import (
    AgentStatus,
    ApprovalStatus,
    GoalStatus,
    MessageType,
    OpportunityStatus,
    RiskLevel,
    RunStatus,
    TaskStatus,
)

# Embedding dimension is fixed at table-definition time and MUST match the
# embedding model in use (Settings.embedding_dim).
EMBEDDING_DIM = get_settings().embedding_dim


def _pg_enum(python_enum: type, name: str) -> SAEnum:
    """Build a native PostgreSQL enum that stores the enum *values* (lowercase).

    ``create_type=False`` because the enum types are owned by the migration, not
    by ``metadata.create_all``.
    """
    return SAEnum(
        python_enum,
        name=name,
        native_enum=True,
        create_type=False,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
    )


# ── Identity ──────────────────────────────────────────────────────────────
class User(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str | None] = mapped_column(Text)
    password_hash: Mapped[str | None] = mapped_column(Text)  # Argon2id (H-01)
    role: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="admin"
    )  # admin | operator | viewer (RBAC)
    # MFA/TOTP (H-21): secret set at enrolment; enabled only after code confirmation.
    totp_secret: Mapped[str | None] = mapped_column(Text)
    totp_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )


# ── Agent registry + health ───────────────────────────────────────────────
class Agent(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "agents"

    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)  # runtime/graph kind (e.g. "tool", "react")
    status: Mapped[AgentStatus] = mapped_column(
        _pg_enum(AgentStatus, "agent_status"),
        nullable=False,
        server_default=AgentStatus.IDLE.value,
    )
    # Agent platform (Phase 3): human-facing description + selected model id.
    # Free-form tuning (temperature, max_tokens, graph options) stays in ``config``.
    description: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    config: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class AgentHealth(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "agent_health"
    __table_args__ = (
        Index("idx_health_agent_time", "agent_id", text("heartbeat_at DESC")),
    )

    agent_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
    )
    heartbeat_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=text("now()"), type_=DateTime(timezone=True)
    )
    status: Mapped[AgentStatus] = mapped_column(_pg_enum(AgentStatus, "agent_status"), nullable=False)
    detail: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))


# ── Goals → Tasks → Runs ───────────────────────────────────────────────────
class Goal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "goals"

    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[GoalStatus] = mapped_column(
        _pg_enum(GoalStatus, "goal_status"), nullable=False, server_default=GoalStatus.OPEN.value
    )
    source: Mapped[str] = mapped_column(Text, nullable=False, server_default="user")
    priority: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="5")
    # Phase 8: forward-growth seam (mirrors ``opportunities.details``) — deadline,
    # success_criteria, milestones, explicit progress, and cross-links to
    # memories / opportunities / CEO plans / agent runs / external actions.
    details: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class Task(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("idx_tasks_status", "status"),
        Index("idx_tasks_agent", "assigned_agent", "status"),
    )

    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("goals.id", ondelete="CASCADE")
    )
    assigned_agent: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agents.id")
    )
    parent_task_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tasks.id")
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    status: Mapped[TaskStatus] = mapped_column(
        _pg_enum(TaskStatus, "task_status"), nullable=False, server_default=TaskStatus.QUEUED.value
    )
    priority: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="5")
    depends_on: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(PGUUID(as_uuid=True)), nullable=False, server_default=text("'{}'")
    )
    idempotency_key: Mapped[str | None] = mapped_column(Text, unique=True)  # H-02
    scheduled_for: Mapped[datetime | None] = mapped_column(
        type_=DateTime(timezone=True)
    )
    expected_window_s: Mapped[int | None] = mapped_column(Integer)  # stall SLA (H-19)


class AgentRun(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        Index("idx_runs_agent_time", "agent_id", text("started_at DESC")),
        Index("idx_runs_parent", "parent_run_id"),
    )

    agent_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agents.id"), nullable=False
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL")
    )
    # CEO orchestration (Phase 5): the run that delegated this one (self-FK).
    # NULL for top-level runs; set on delegated sub-runs → the execution graph.
    parent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agent_runs.id", ondelete="SET NULL")
    )
    status: Mapped[RunStatus] = mapped_column(
        _pg_enum(RunStatus, "run_status"), nullable=False, server_default=RunStatus.RUNNING.value
    )
    trace_id: Mapped[str | None] = mapped_column(Text)  # Langfuse trace
    started_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=text("now()"),
        type_=DateTime(timezone=True),
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        type_=DateTime(timezone=True)
    )
    tokens_in: Mapped[int] = mapped_column(Integer, server_default="0")
    tokens_out: Mapped[int] = mapped_column(Integer, server_default="0")
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), server_default="0")
    error: Mapped[str | None] = mapped_column(Text)
    # Agent platform (Phase 3): how the run was triggered + its I/O envelope.
    trigger: Mapped[str] = mapped_column(Text, nullable=False, server_default="manual")  # manual|task|schedule|event
    input_data: Mapped[dict] = mapped_column(
        "input", JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    output_data: Mapped[dict] = mapped_column(
        "output", JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


# ── Agent platform: prompts, tools, execution logs (Phase 3) ────────────────
class Prompt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A versioned prompt template. Many versions per (agent, name); one active.

    ``agent_id`` NULL = a global/shared prompt available to any agent.
    """

    __tablename__ = "prompts"
    __table_args__ = (
        Index("idx_prompts_agent_name", "agent_id", "name"),
        Index(
            "uq_prompts_active",
            "agent_id",
            "name",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agents.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    description: Mapped[str | None] = mapped_column(Text)
    variables: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))


class Tool(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Registry metadata for a code-backed tool.

    The callable lives in the in-process tool registry keyed by ``handler``;
    this row carries the discoverable contract (name, schema, risk).
    """

    __tablename__ = "tools"

    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    handler: Mapped[str] = mapped_column(Text, nullable=False)  # registry key of the callable
    description: Mapped[str | None] = mapped_column(Text)
    input_schema: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    side_effecting: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class AgentTool(Base):
    """Association: which tools an agent is allowed to use."""

    __tablename__ = "agent_tools"

    agent_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agents.id", ondelete="CASCADE"), primary_key=True
    )
    tool_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tools.id", ondelete="CASCADE"), primary_key=True
    )


class AgentLog(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A structured log line emitted during an agent run (execution trace)."""

    __tablename__ = "agent_logs"
    __table_args__ = (
        Index("idx_agent_logs_run_time", "run_id", "created_at"),
        Index("idx_agent_logs_agent_time", "agent_id", text("created_at DESC")),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agents.id", ondelete="SET NULL")
    )
    level: Mapped[str] = mapped_column(Text, nullable=False, server_default="info")  # debug|info|warning|error
    node: Mapped[str | None] = mapped_column(Text)  # graph node that emitted the line
    message: Mapped[str] = mapped_column(Text, nullable=False)
    data: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))


# ── Message log (persisted bus envelopes) ──────────────────────────────────
class Message(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("idx_msg_topic_time", "topic", text("created_at DESC")),
        Index("idx_msg_corr", "correlation_id"),
    )

    trace_id: Mapped[str | None] = mapped_column(Text)
    correlation_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))
    type: Mapped[MessageType] = mapped_column(_pg_enum(MessageType, "msg_type"), nullable=False)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    sender: Mapped[str] = mapped_column(Text, nullable=False)
    recipient: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="5")
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")  # H-07
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))


# ── Memory: episodic / semantic / procedural ───────────────────────────────
class Episode(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "episodes"
    __table_args__ = (
        Index("idx_episodes_agent_time", "agent_id", text("created_at DESC")),
        Index("idx_episodes_importance", text("importance DESC"), text("created_at DESC")),
    )

    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agents.id")
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)  # observation|action|outcome|reflection
    content: Mapped[str] = mapped_column(Text, nullable=False)
    meta: Mapped[dict] = mapped_column(
        "metadata", JSONB, server_default=text("'{}'::jsonb")
    )
    importance: Mapped[int] = mapped_column(SmallInteger, server_default="5")


class Fact(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "facts"
    __table_args__ = (
        Index(
            "idx_facts_embedding",
            "embedding",
            postgresql_using="ivfflat",
            postgresql_with={"lists": 100},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        # Dashboard knowledge-graph (Phase 2.5): subject grouping + co-occurrence
        # self-join. Partial — rows without these values carry no graph identity.
        Index("idx_facts_subject", "subject", postgresql_where=text("subject IS NOT NULL")),
        Index(
            "idx_facts_source_episode",
            "source_episode",
            postgresql_where=text("source_episode IS NOT NULL"),
        ),
    )

    subject: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_episode: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("episodes.id")
    )
    confidence: Mapped[float] = mapped_column(REAL, server_default="0.8")
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))


class Playbook(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "playbooks"

    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    agent_scope: Mapped[str | None] = mapped_column(Text)  # null = global
    steps: Mapped[dict] = mapped_column(JSONB, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")


# ── Knowledge base (RAG) ───────────────────────────────────────────────────
class KBDocument(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "kb_documents"

    title: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str | None] = mapped_column(Text)
    doc_type: Mapped[str | None] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column("metadata", JSONB, server_default=text("'{}'::jsonb"))


class KBChunk(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "kb_chunks"
    __table_args__ = (
        Index("idx_chunks_doc", "document_id"),
        Index(
            "idx_chunks_embedding",
            "embedding",
            postgresql_using="ivfflat",
            postgresql_with={"lists": 100},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("kb_documents.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))


# ── Career domain (Phase 4) ─────────────────────────────────────────────────
class Opportunity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A job/career opportunity the Career agent discovers, tracks, and reasons over.

    ``status`` is TEXT (not a native enum) so the funnel can evolve without
    enum-alter pain (H-17); valid values live in
    :class:`shared.schemas.OpportunityStatus`. ``details`` JSONB is the
    forward-growth seam — salary, deadlines, recruiter contacts, interview
    stages, and ATS references attach there without a schema redesign.
    """

    __tablename__ = "opportunities"
    __table_args__ = (
        Index("idx_opportunities_status", "status"),
        Index("idx_opportunities_score", text("relevance_score DESC NULLS LAST")),
        Index("idx_opportunities_created", text("created_at DESC")),
        # Dedupe on canonical posting URL (partial — many opportunities have none).
        Index(
            "uq_opportunities_url", "url",
            unique=True, postgresql_where=text("url IS NOT NULL"),
        ),
    )

    title: Mapped[str] = mapped_column(Text, nullable=False)
    company: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=OpportunityStatus.DISCOVERED.value
    )
    relevance_score: Mapped[float | None] = mapped_column(REAL)
    notes: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


# ── Approvals + audit ──────────────────────────────────────────────────────
class Approval(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "approvals"
    __table_args__ = (
        Index("idx_approvals_status", "status", "created_at"),
    )

    agent_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agents.id"), nullable=False
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL")
    )
    action_type: Mapped[str] = mapped_column(Text, nullable=False)
    action_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)  # FROZEN (H-03)
    payload_hash: Mapped[str | None] = mapped_column(Text)  # hash of frozen payload (H-03)
    risk: Mapped[RiskLevel] = mapped_column(_pg_enum(RiskLevel, "risk_level"), nullable=False)
    status: Mapped[ApprovalStatus] = mapped_column(
        _pg_enum(ApprovalStatus, "approval_status"),
        nullable=False,
        server_default=ApprovalStatus.PENDING.value,
    )
    rationale: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id")
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        type_=DateTime(timezone=True)
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        type_=DateTime(timezone=True)
    )


class AuditLog(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        Index("idx_audit_time", text("created_at DESC")),
    )

    actor: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    target: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    approval_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("approvals.id")
    )
    prev_hash: Mapped[str | None] = mapped_column(Text)  # hash chain (H-04)
    entry_hash: Mapped[str | None] = mapped_column(Text)  # hash chain (H-04)


# ── Integrations (secrets referenced, never stored) ────────────────────────
class Integration(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "integrations"

    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    secret_ref: Mapped[str] = mapped_column(Text, nullable=False)  # vault path — NOT the secret
    config: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


# ── Cost ledger (autonomous LLM spend control) ─────────────────────────────
class CostLedger(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "cost_ledger"
    __table_args__ = (
        Index("idx_cost_agent_time", "agent_id", text("created_at DESC")),
        Index("idx_cost_goal", "goal_id"),
    )

    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agents.id")
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agent_runs.id")
    )
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("goals.id")
    )  # per-goal ceiling (H-23)
    model: Mapped[str | None] = mapped_column(String)
    tokens_in: Mapped[int] = mapped_column(Integer, server_default="0")
    tokens_out: Mapped[int] = mapped_column(Integer, server_default="0")
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), server_default="0")
    reserved: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )  # pre-flight reservation (H-22)
