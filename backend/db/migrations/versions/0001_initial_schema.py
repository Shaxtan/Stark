"""Initial Phase-1 schema (16 tables, 7 enums, pgvector indexes).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-06-25

Creates the full Phase-1 data model (MVP §5). The embedding dimension is taken
from Settings.embedding_dim and must match the embedding model in use.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from shared.config import get_settings

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMBEDDING_DIM = get_settings().embedding_dim

# Native enum types (created up-front, referenced with create_type=False).
ENUMS: dict[str, tuple[str, ...]] = {
    "agent_status": ("idle", "running", "degraded", "offline"),
    "goal_status": ("open", "planning", "in_progress", "done", "failed", "cancelled"),
    "task_status": ("queued", "dispatched", "running", "blocked", "done", "failed", "cancelled"),
    "run_status": ("running", "success", "error", "timeout"),
    "approval_status": ("pending", "approved", "rejected", "expired"),
    "risk_level": ("auto", "approve", "deny"),
    "msg_type": ("command", "event", "query", "response", "approval_request", "heartbeat"),
}


def _enum(name: str) -> postgresql.ENUM:
    return postgresql.ENUM(*ENUMS[name], name=name, create_type=False)


def upgrade() -> None:
    # Extensions (idempotent — also created by the docker init script).
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    # Enum types.
    for name, values in ENUMS.items():
        labels = ", ".join(f"'{v}'" for v in values)
        op.execute(f"CREATE TYPE {name} AS ENUM ({labels})")

    uuid_pk = sa.text("gen_random_uuid()")
    now = sa.text("now()")

    # ── users ──────────────────────────────────────────────────────────────
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("email", sa.Text(), nullable=False, unique=True),
        sa.Column("name", sa.Text()),
        sa.Column("password_hash", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )

    # ── agents ─────────────────────────────────────────────────────────────
    op.create_table(
        "agents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("status", _enum("agent_status"), nullable=False, server_default="idle"),
        sa.Column("config", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )

    # ── agent_health ───────────────────────────────────────────────────────
    op.create_table(
        "agent_health",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("status", _enum("agent_status"), nullable=False),
        sa.Column("detail", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb")),
    )
    op.execute("CREATE INDEX idx_health_agent_time ON agent_health (agent_id, heartbeat_at DESC)")

    # ── goals ──────────────────────────────────────────────────────────────
    op.create_table(
        "goals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("status", _enum("goal_status"), nullable=False, server_default="open"),
        sa.Column("source", sa.Text(), nullable=False, server_default="user"),
        sa.Column("priority", sa.SmallInteger(), nullable=False, server_default="5"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )

    # ── tasks ──────────────────────────────────────────────────────────────
    op.create_table(
        "tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("goal_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("goals.id", ondelete="CASCADE")),
        sa.Column("assigned_agent", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id")),
        sa.Column("parent_task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tasks.id")),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", _enum("task_status"), nullable=False, server_default="queued"),
        sa.Column("priority", sa.SmallInteger(), nullable=False, server_default="5"),
        sa.Column("depends_on", postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
                  nullable=False, server_default=sa.text("'{}'")),
        sa.Column("idempotency_key", sa.Text(), unique=True),
        sa.Column("scheduled_for", sa.DateTime(timezone=True)),
        sa.Column("expected_window_s", sa.Integer()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.execute("CREATE INDEX idx_tasks_status ON tasks (status)")
    op.execute("CREATE INDEX idx_tasks_agent ON tasks (assigned_agent, status)")

    # ── agent_runs ─────────────────────────────────────────────────────────
    op.create_table(
        "agent_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id"), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tasks.id", ondelete="SET NULL")),
        sa.Column("status", _enum("run_status"), nullable=False, server_default="running"),
        sa.Column("trace_id", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("tokens_in", sa.Integer(), server_default="0"),
        sa.Column("tokens_out", sa.Integer(), server_default="0"),
        sa.Column("cost_usd", sa.Numeric(10, 4), server_default="0"),
        sa.Column("error", sa.Text()),
    )
    op.execute("CREATE INDEX idx_runs_agent_time ON agent_runs (agent_id, started_at DESC)")

    # ── messages ───────────────────────────────────────────────────────────
    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("trace_id", sa.Text()),
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True)),
        sa.Column("type", _enum("msg_type"), nullable=False),
        sa.Column("topic", sa.Text(), nullable=False),
        sa.Column("sender", sa.Text(), nullable=False),
        sa.Column("recipient", sa.Text()),
        sa.Column("priority", sa.SmallInteger(), nullable=False, server_default="5"),
        sa.Column("schema_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.execute("CREATE INDEX idx_msg_topic_time ON messages (topic, created_at DESC)")
    op.execute("CREATE INDEX idx_msg_corr ON messages (correlation_id)")

    # ── episodes ───────────────────────────────────────────────────────────
    op.create_table(
        "episodes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id")),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb")),
        sa.Column("importance", sa.SmallInteger(), server_default="5"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.execute("CREATE INDEX idx_episodes_agent_time ON episodes (agent_id, created_at DESC)")
    op.execute("CREATE INDEX idx_episodes_importance ON episodes (importance DESC, created_at DESC)")

    # ── facts (semantic memory) ────────────────────────────────────────────
    op.create_table(
        "facts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("subject", sa.Text()),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source_episode", postgresql.UUID(as_uuid=True), sa.ForeignKey("episodes.id")),
        sa.Column("confidence", sa.REAL(), server_default="0.8"),
        sa.Column("embedding", Vector(EMBEDDING_DIM)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.execute(
        "CREATE INDEX idx_facts_embedding ON facts "
        "USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)"
    )

    # ── playbooks (procedural memory) ──────────────────────────────────────
    op.create_table(
        "playbooks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("agent_scope", sa.Text()),
        sa.Column("steps", postgresql.JSONB(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )

    # ── kb_documents ───────────────────────────────────────────────────────
    op.create_table(
        "kb_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("source", sa.Text()),
        sa.Column("doc_type", sa.Text()),
        sa.Column("metadata", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )

    # ── kb_chunks ──────────────────────────────────────────────────────────
    op.create_table(
        "kb_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("document_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("kb_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(EMBEDDING_DIM)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.execute("CREATE INDEX idx_chunks_doc ON kb_chunks (document_id)")
    op.execute(
        "CREATE INDEX idx_chunks_embedding ON kb_chunks "
        "USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)"
    )

    # ── approvals ──────────────────────────────────────────────────────────
    op.create_table(
        "approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id"), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tasks.id", ondelete="SET NULL")),
        sa.Column("action_type", sa.Text(), nullable=False),
        sa.Column("action_payload", postgresql.JSONB(), nullable=False),
        sa.Column("payload_hash", sa.Text()),
        sa.Column("risk", _enum("risk_level"), nullable=False),
        sa.Column("status", _enum("approval_status"), nullable=False, server_default="pending"),
        sa.Column("rationale", sa.Text()),
        sa.Column("decided_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id")),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.execute("CREATE INDEX idx_approvals_status ON approvals (status, created_at)")

    # ── audit_log ──────────────────────────────────────────────────────────
    op.create_table(
        "audit_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("target", sa.Text()),
        sa.Column("payload", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb")),
        sa.Column("approval_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("approvals.id")),
        sa.Column("prev_hash", sa.Text()),
        sa.Column("entry_hash", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.execute("CREATE INDEX idx_audit_time ON audit_log (created_at DESC)")

    # ── integrations ───────────────────────────────────────────────────────
    op.create_table(
        "integrations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("secret_ref", sa.Text(), nullable=False),
        sa.Column("config", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb")),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )

    # ── cost_ledger ────────────────────────────────────────────────────────
    op.create_table(
        "cost_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=uuid_pk),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id")),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agent_runs.id")),
        sa.Column("goal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("goals.id")),
        sa.Column("model", sa.String()),
        sa.Column("tokens_in", sa.Integer(), server_default="0"),
        sa.Column("tokens_out", sa.Integer(), server_default="0"),
        sa.Column("cost_usd", sa.Numeric(10, 4), server_default="0"),
        sa.Column("reserved", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.execute("CREATE INDEX idx_cost_agent_time ON cost_ledger (agent_id, created_at DESC)")
    op.execute("CREATE INDEX idx_cost_goal ON cost_ledger (goal_id)")


def downgrade() -> None:
    for table in (
        "cost_ledger",
        "integrations",
        "audit_log",
        "approvals",
        "kb_chunks",
        "kb_documents",
        "playbooks",
        "facts",
        "episodes",
        "messages",
        "agent_runs",
        "tasks",
        "goals",
        "agent_health",
        "agents",
        "users",
    ):
        op.drop_table(table)

    for name in ENUMS:
        op.execute(f"DROP TYPE IF EXISTS {name}")
