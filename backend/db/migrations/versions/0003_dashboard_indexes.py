"""Indexes backing the dashboard knowledge-graph queries (Phase 2.5).

Revision ID: 0003_dashboard_indexes
Revises: 0002_add_user_role
Create Date: 2026-06-30

The Knowledge Graph widget groups facts by ``subject`` (node weights) and
self-joins facts on ``source_episode`` (co-occurrence edges). Neither column was
indexed — Postgres does not auto-index foreign keys — so both queries fell back
to sequential scans. These btree indexes keep them cheap as ``facts`` grows
(the ivfflat embedding index does not help scalar grouping/joins).

``messages.correlation_id`` (Recent Conversations, 2.7) and the agent-run time
indexes (System Timeline / Activity) already exist from the initial schema.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_dashboard_indexes"
down_revision: str | None = "0002_add_user_role"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Node weights: GROUP BY subject (subjects with a value only).
    op.create_index(
        "idx_facts_subject",
        "facts",
        ["subject"],
        postgresql_where=sa.text("subject IS NOT NULL"),
    )
    # Co-occurrence edges: self-join on shared source episode.
    op.create_index(
        "idx_facts_source_episode",
        "facts",
        ["source_episode"],
        postgresql_where=sa.text("source_episode IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("idx_facts_source_episode", table_name="facts")
    op.drop_index("idx_facts_subject", table_name="facts")
