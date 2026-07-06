"""Agent platform: prompts, tools, agent_tools, agent_logs + agent/run columns.

Revision ID: 0004_agent_platform
Revises: 0003_dashboard_indexes
Create Date: 2026-06-30

Phase 3 — the reusable Agent Platform foundation every future agent consumes:
  * ``agents``      +description, +model (selected model id)
  * ``agent_runs``  +trigger, +input, +output (execution I/O envelope)
  * ``prompts``     versioned prompt templates (one active per agent+name)
  * ``tools``       registry metadata for code-backed tools
  * ``agent_tools`` which tools an agent may use (M2M)
  * ``agent_logs``  structured per-run execution log lines

Status fields use TEXT (not native enums) so the platform can evolve the
allowed values without enum-alter pain; ``agent_runs.status`` keeps the existing
``run_status`` enum.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID

# revision identifiers, used by Alembic.
revision: str = "0004_agent_platform"
down_revision: str | None = "0003_dashboard_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ── agents: description + selected model ──────────────────────────────
    op.add_column("agents", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("agents", sa.Column("model", sa.Text(), nullable=True))

    # ── agent_runs: trigger + I/O envelope ────────────────────────────────
    op.add_column(
        "agent_runs",
        sa.Column("trigger", sa.Text(), nullable=False, server_default="manual"),
    )
    op.add_column(
        "agent_runs",
        sa.Column("input", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.add_column(
        "agent_runs",
        sa.Column("output", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )

    # ── prompts (versioned templates) ─────────────────────────────────────
    op.create_table(
        "prompts",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("agent_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("variables", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["agent_id"], ["agents.id"], name="fk_prompts_agent_id_agents", ondelete="CASCADE"
        ),
    )
    op.create_index("idx_prompts_agent_name", "prompts", ["agent_id", "name"])
    op.create_index(
        "uq_prompts_active", "prompts", ["agent_id", "name"],
        unique=True, postgresql_where=sa.text("is_active"),
    )

    # ── tools (registry metadata) ─────────────────────────────────────────
    op.create_table(
        "tools",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("handler", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("input_schema", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("side_effecting", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("name", name="uq_tools_name"),
    )

    # ── agent_tools (M2M) ─────────────────────────────────────────────────
    op.create_table(
        "agent_tools",
        sa.Column("agent_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("tool_id", PGUUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["agent_id"], ["agents.id"], name="fk_agent_tools_agent_id_agents", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["tool_id"], ["tools.id"], name="fk_agent_tools_tool_id_tools", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("agent_id", "tool_id", name="pk_agent_tools"),
    )

    # ── agent_logs (per-run execution trace) ──────────────────────────────
    op.create_table(
        "agent_logs",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("run_id", PGUUID(as_uuid=True), nullable=False),
        sa.Column("agent_id", PGUUID(as_uuid=True), nullable=True),
        sa.Column("level", sa.Text(), nullable=False, server_default="info"),
        sa.Column("node", sa.Text(), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("data", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["run_id"], ["agent_runs.id"], name="fk_agent_logs_run_id_agent_runs", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["agent_id"], ["agents.id"], name="fk_agent_logs_agent_id_agents", ondelete="SET NULL"
        ),
    )
    op.create_index("idx_agent_logs_run_time", "agent_logs", ["run_id", "created_at"])
    op.create_index(
        "idx_agent_logs_agent_time", "agent_logs", ["agent_id", sa.text("created_at DESC")]
    )


def downgrade() -> None:
    op.drop_table("agent_logs")
    op.drop_table("agent_tools")
    op.drop_table("tools")
    op.drop_index("uq_prompts_active", table_name="prompts")
    op.drop_index("idx_prompts_agent_name", table_name="prompts")
    op.drop_table("prompts")
    op.drop_column("agent_runs", "output")
    op.drop_column("agent_runs", "input")
    op.drop_column("agent_runs", "trigger")
    op.drop_column("agents", "model")
    op.drop_column("agents", "description")
