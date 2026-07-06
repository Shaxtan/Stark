"""Career domain: opportunities (Phase 4, Milestone M4).

Revision ID: 0005_opportunities
Revises: 0004_agent_platform
Create Date: 2026-06-30

Opportunity is a first-class career-domain entity the Career agent discovers,
stores, updates, retrieves, and reasons over. ``status`` is TEXT (not a native
enum) so the funnel can gain stages without enum-alter pain (H-17); the
``details`` JSONB column is the forward-growth seam so salary, deadlines,
recruiter contacts, interview stages, and ATS references can be added later
without a schema redesign.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID

# revision identifiers, used by Alembic.
revision: str = "0005_opportunities"
down_revision: str | None = "0004_agent_platform"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "opportunities",
        sa.Column(
            "id", PGUUID(as_uuid=True), primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("company", sa.Text(), nullable=True),
        sa.Column("location", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="discovered"),
        sa.Column("relevance_score", sa.REAL(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("details", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("idx_opportunities_status", "opportunities", ["status"])
    op.create_index(
        "idx_opportunities_score", "opportunities", [sa.text("relevance_score DESC NULLS LAST")]
    )
    op.create_index("idx_opportunities_created", "opportunities", [sa.text("created_at DESC")])
    op.create_index(
        "uq_opportunities_url", "opportunities", ["url"],
        unique=True, postgresql_where=sa.text("url IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_table("opportunities")  # indexes drop with the table
