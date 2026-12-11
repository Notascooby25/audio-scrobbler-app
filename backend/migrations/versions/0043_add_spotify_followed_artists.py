"""add spotify followed artists table

Revision ID: 0043_add_spotify_followed_artists
Revises: 0042_add_discovered_gig_classification
Create Date: 2026-12-11

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0043_add_spotify_followed_artists"
down_revision = "0042_add_discovered_gig_classification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "spotify_followed_artists",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("spotify_artist_id", sa.String(length=128), nullable=False),
        sa.Column("artist_name", sa.String(length=255), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "spotify_artist_id", name="uq_spotify_followed_artist_user_artist"),
    )
    op.create_index("ix_spotify_followed_artists_id", "spotify_followed_artists", ["id"])
    op.create_index("ix_spotify_followed_artists_user_id", "spotify_followed_artists", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_spotify_followed_artists_user_id", table_name="spotify_followed_artists")
    op.drop_index("ix_spotify_followed_artists_id", table_name="spotify_followed_artists")
    op.drop_table("spotify_followed_artists")
