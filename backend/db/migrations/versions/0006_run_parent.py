"""CEO orchestration: link delegated sub-runs to their parent run (Phase 5).

Revision ID: 0006_run_parent
Revises: 0005_opportunities
Create Date: 2026-07-03

Adds ``agent_runs.parent_run_id`` (self-referential FK) so a delegated sub-run
records which run spawned it. This turns the CEO orchestrator's delegations into
a real, queryable **execution graph** (parent CEO run → delegated agent runs)
without any parallel bookkeeping. Nullable — top-level runs have no parent.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID as PGUUID

# revision identifiers, used by Alembic.
revision: str = "0006_run_parent"
down_revision: str | None = "0005_opportunities"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "agent_runs",
        sa.Column("parent_run_id", PGUUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_agent_runs_parent_run_id_agent_runs",
        "agent_runs",
        "agent_runs",
        ["parent_run_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_runs_parent", "agent_runs", ["parent_run_id"])


def downgrade() -> None:
    op.drop_index("idx_runs_parent", table_name="agent_runs")
    op.drop_constraint(
        "fk_agent_runs_parent_run_id_agent_runs", "agent_runs", type_="foreignkey"
    )
    op.drop_column("agent_runs", "parent_run_id")
