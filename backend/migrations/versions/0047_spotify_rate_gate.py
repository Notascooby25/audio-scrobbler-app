"""add spotify_api_state table and followed_artists cursor fields

Revision ID: 0047_spotify_rate_gate
Revises: 0046_add_recommendation_ratings
Create Date: 2026-12-26

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0047_spotify_rate_gate"
down_revision = "0046_add_recommendation_ratings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "spotify_api_state",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("next_request_at", sa.DateTime(), nullable=True),
        sa.Column("blocked_until", sa.DateTime(), nullable=True),
        sa.Column("last_status_code", sa.Integer(), nullable=True),
        sa.Column("last_job", sa.String(length=64), nullable=True),
        sa.Column("last_endpoint", sa.String(length=128), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column(
        "user_scrobble_settings",
        sa.Column("followed_artists_cursor", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "user_scrobble_settings",
        sa.Column("followed_artists_last_synced_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("user_scrobble_settings", "followed_artists_last_synced_at")
    op.drop_column("user_scrobble_settings", "followed_artists_cursor")
    op.drop_table("spotify_api_state")
