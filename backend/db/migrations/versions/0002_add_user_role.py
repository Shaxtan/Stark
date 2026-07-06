"""Add users.role for RBAC (Phase 2 — Authentication).

Revision ID: 0002_add_user_role
Revises: 0001_initial_schema
Create Date: 2026-06-29

Adds a non-null ``role`` column to ``users`` (default ``admin``) so the control
plane can support role-based access control. Existing rows backfill to ``admin``.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_add_user_role"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "role",
            sa.Text(),
            nullable=False,
            server_default="admin",
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "role")
