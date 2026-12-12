"""add friend_digest_enabled and ticket_price

Revision ID: 0044_add_friend_digest_and_ticket_price
Revises: 0043_add_spotify_followed_artists
Create Date: 2026-12-12

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0044_add_friend_digest_and_ticket_price"
down_revision = "0043_add_spotify_followed_artists"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "user_preferences",
        sa.Column("friend_digest_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "attended_concerts",
        sa.Column("ticket_price", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("attended_concerts", "ticket_price")
    op.drop_column("user_preferences", "friend_digest_enabled")
