"""add discovered_gigs.source_url for listing page attribution links

Revision ID: 0041_add_discovered_gig_source_url
Revises: 0040_backfill_gig_albums
Create Date: 2026-12-10 15:50:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0041_add_discovered_gig_source_url"
down_revision: Union[str, None] = "0040_backfill_gig_albums"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "discovered_gigs",
        sa.Column("source_url", sa.String(length=512), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("discovered_gigs", "source_url")
