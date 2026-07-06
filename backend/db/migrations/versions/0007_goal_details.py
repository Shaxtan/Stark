"""Goals as first-class objects: add ``goals.details`` JSONB (Phase 8, Part 2).

Revision ID: 0007_goal_details
Revises: 0006_run_parent
Create Date: 2026-07-04

A single additive ``details`` JSONB column — the same forward-growth seam already
proven on ``opportunities.details`` (H-17). It carries everything Phase 8 promotes
onto a goal without new tables or join tables: ``deadline``, ``success_criteria``,
``milestones``, explicit ``progress``, and cross-links to memories / opportunities /
CEO plans / agent runs / external actions. Nullable-by-default (server default
``'{}'``) so existing rows and inserts that omit it are unaffected.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

# revision identifiers, used by Alembic.
revision: str = "0007_goal_details"
down_revision: str | None = "0006_run_parent"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "goals",
        sa.Column(
            "details",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    # Deadline lookups + open-goal ordering are the common reads on the home
    # dashboard; a plain index over the status column already exists implicitly
    # via the enum, so index only what the goals list actually sorts on.
    op.create_index("idx_goals_created", "goals", [sa.text("created_at DESC")])


def downgrade() -> None:
    op.drop_index("idx_goals_created", table_name="goals")
    op.drop_column("goals", "details")
