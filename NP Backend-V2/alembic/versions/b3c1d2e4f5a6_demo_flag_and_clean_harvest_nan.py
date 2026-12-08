"""add is_demo to price_submissions; clean 'nan' strings in harvest_calendar

Revision ID: b3c1d2e4f5a6
Revises: 7a097fa04cb4
Create Date: 2026-12-08 07:00:00

1. price_submissions.is_demo marks simulated seed submissions so they can be
   refreshed or removed without touching real ones.
2. Replaces "nan" strings in harvest_months/lean_months with NULL so imported
   items are recognised as imported.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b3c1d2e4f5a6'
down_revision: Union[str, Sequence[str], None] = '7a097fa04cb4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "price_submissions",
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    # Existing seeded rows share an identical time of day (one seeding run),
    # so any time-of-day shared by 100+ rows is marked as demo data.
    op.execute(
        """
        UPDATE price_submissions SET is_demo = TRUE
        WHERE (submitted_at AT TIME ZONE 'UTC')::time IN (
            SELECT (submitted_at AT TIME ZONE 'UTC')::time
            FROM price_submissions
            GROUP BY 1
            HAVING count(*) >= 100
        )
        """
    )
    op.execute(
        "UPDATE harvest_calendar SET harvest_months = NULL "
        "WHERE lower(trim(harvest_months)) IN ('nan', 'none', 'n/a', '')"
    )
    op.execute(
        "UPDATE harvest_calendar SET lean_months = NULL "
        "WHERE lower(trim(lean_months)) IN ('nan', 'none', 'n/a', '')"
    )


def downgrade() -> None:
    op.drop_column("price_submissions", "is_demo")
