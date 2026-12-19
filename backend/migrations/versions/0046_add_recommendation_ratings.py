"""add rating, reply_note, and rated_at to music_recommendations

Revision ID: 0046_add_recommendation_ratings
Revises: 0045_add_jukebox_shortcut_token
Create Date: 2026-12-19

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0046_add_recommendation_ratings"
down_revision = "0045_add_jukebox_shortcut_token"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "music_recommendations",
        sa.Column("rating", sa.String(length=8), nullable=True),
    )
    op.add_column(
        "music_recommendations",
        sa.Column("reply_note", sa.String(length=280), nullable=True),
    )
    op.add_column(
        "music_recommendations",
        sa.Column("rated_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("music_recommendations", "rated_at")
    op.drop_column("music_recommendations", "reply_note")
    op.drop_column("music_recommendations", "rating")
