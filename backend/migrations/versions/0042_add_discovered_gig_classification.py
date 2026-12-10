"""add discovered_gigs.scale and category columns with backfill

Revision ID: 0042_add_discovered_gig_classification
Revises: 0041_add_discovered_gig_source_url
Create Date: 2026-12-10 18:05:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0042_add_discovered_gig_classification"
down_revision: Union[str, None] = "0041_add_discovered_gig_source_url"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "discovered_gigs",
        sa.Column("scale", sa.String(length=24), nullable=False, server_default="grassroots"),
    )
    op.add_column(
        "discovered_gigs",
        sa.Column("category", sa.String(length=32), nullable=False, server_default="original"),
    )
    op.create_index("ix_discovered_gigs_scale", "discovered_gigs", ["scale"], unique=False)
    op.create_index("ix_discovered_gigs_category", "discovered_gigs", ["category"], unique=False)

    # Backfill existing cached gigs so scale and music-type filters work immediately on deploy.
    op.execute("UPDATE discovered_gigs SET scale = 'major' WHERE source IN ('gigstamp', 'ticketmaster')")
    op.execute(
        "UPDATE discovered_gigs SET category = 'tribute' "
        "WHERE category = 'original' AND ("
        "LOWER(event_name) LIKE '%tribute%' "
        "OR LOWER(event_name) LIKE '%soundalike%' "
        "OR LOWER(event_name) LIKE '%impersonator%' "
        "OR LOWER(event_name) LIKE '%celebrating the music of%' "
        "OR LOWER(event_name) LIKE '%the music of%')"
    )
    op.execute(
        "UPDATE discovered_gigs SET category = 'open_mic' "
        "WHERE category = 'original' AND ("
        "LOWER(event_name) LIKE '%open mic%' "
        "OR LOWER(event_name) LIKE '%open-mic%' "
        "OR LOWER(event_name) LIKE '%jam night%' "
        "OR LOWER(event_name) LIKE '%jam session%' "
        "OR LOWER(event_name) LIKE '%folk session%')"
    )
    op.execute(
        "UPDATE discovered_gigs SET category = 'covers' "
        "WHERE category = 'original' AND ("
        "LOWER(event_name) LIKE '%covers band%' "
        "OR LOWER(event_name) LIKE '%cover band%' "
        "OR LOWER(event_name) LIKE '%covers night%' "
        "OR LOWER(event_name) LIKE '%party band%' "
        "OR LOWER(event_name) LIKE '%function band%')"
    )
    op.execute(
        "UPDATE discovered_gigs SET category = 'classical' "
        "WHERE category = 'original' AND ("
        "LOWER(event_name) LIKE '%candlelight%' "
        "OR LOWER(event_name) LIKE '%symphony%' "
        "OR LOWER(event_name) LIKE '%philharmonic%' "
        "OR LOWER(event_name) LIKE '%orchestra%' "
        "OR LOWER(event_name) LIKE '%string quartet%' "
        "OR LOWER(event_name) LIKE '%chamber music%' "
        "OR LOWER(event_name) LIKE '%classical%' "
        "OR LOWER(event_name) LIKE '%concerto%')"
    )


def downgrade() -> None:
    op.drop_index("ix_discovered_gigs_category", table_name="discovered_gigs")
    op.drop_index("ix_discovered_gigs_scale", table_name="discovered_gigs")
    op.drop_column("discovered_gigs", "category")
    op.drop_column("discovered_gigs", "scale")
