"""add token_version to users

Revision ID: 0048_add_user_token_version
Revises: 0047_spotify_rate_gate
Create Date: 2026-12-26

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0048_add_user_token_version"
down_revision = "0047_spotify_rate_gate"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("token_version", sa.Integer(), server_default="1", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "token_version")
