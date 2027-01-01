"""add share_token to year_reviews

Revision ID: 0049_add_year_review_share_token
Revises: 0048_add_user_token_version
Create Date: 2027-01-01

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0049_add_year_review_share_token"
down_revision = "0048_add_user_token_version"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "year_reviews",
        sa.Column("share_token", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_year_reviews_share_token",
        "year_reviews",
        ["share_token"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_year_reviews_share_token", table_name="year_reviews")
    op.drop_column("year_reviews", "share_token")
