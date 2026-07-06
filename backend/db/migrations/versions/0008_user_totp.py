"""MFA/TOTP: per-user TOTP secret + enabled flag (H-21 hardening).

Revision ID: 0008_user_totp
Revises: 0007_goal_details
Create Date: 2026-07-04

Two additive, nullable-safe columns on ``users`` — the minimum needed to store a
per-user TOTP secret and whether MFA is active. No auth redesign: the existing
JWT/Argon2 flow is unchanged; these columns gate the *second* factor. ``totp_secret``
is set at enrolment (still inactive) and ``totp_enabled`` flips true only after the
user confirms a code, so a half-finished enrolment never locks anyone out.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008_user_totp"
down_revision: str | None = "0007_goal_details"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("totp_secret", sa.Text(), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "totp_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "totp_enabled")
    op.drop_column("users", "totp_secret")
