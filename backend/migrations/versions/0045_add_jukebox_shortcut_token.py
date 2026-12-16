"""add jukebox_shortcut_token_hash to user_preferences

Revision ID: 0045_add_jukebox_shortcut_token
Revises: 0044_add_friend_digest_and_ticket_price
Create Date: 2026-12-16

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0045_add_jukebox_shortcut_token"
down_revision = "0044_add_friend_digest_and_ticket_price"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "user_preferences",
        sa.Column("jukebox_shortcut_token_hash", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_user_preferences_jukebox_shortcut_token_hash",
        "user_preferences",
        ["jukebox_shortcut_token_hash"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_user_preferences_jukebox_shortcut_token_hash", table_name="user_preferences")
    op.drop_column("user_preferences", "jukebox_shortcut_token_hash")
