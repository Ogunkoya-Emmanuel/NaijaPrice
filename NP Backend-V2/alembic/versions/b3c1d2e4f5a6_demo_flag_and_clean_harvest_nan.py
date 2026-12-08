"""add is_demo to price_submissions; clean 'nan' strings in harvest_calendar

Revision ID: b3c1d2e4f5a6
Revises: 7a097fa04cb4
Create Date: 2026-12-08 07:00:00

Two changes:

1. price_submissions.is_demo - marks the simulated submissions the seeder
   creates, so they can be refreshed (seed/refresh_demo.py) or removed
   without touching real user submissions.

2. The old seeder wrote str(NaN) == "nan" into harvest_months/lean_months
   for imported items (rice imported, wheat flour, frozen fish, milk...).
   The forecast engines treat "has harvest months" as "grown locally", so
   every imported item was wrongly treated as local and the exchange-rate
   effect was never applied. This turns those strings back into NULL.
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
    # Label demo rows created by the OLD seeder so refresh_demo can replace them.
    # The old seeder used one `now` and subtracted whole days, so every demo row
    # from one seeding run has the exact same time of day (to the microsecond).
    # Real submissions get the server's now() and never pile up 100+ deep on one
    # microsecond, so any time-of-day shared by 100+ rows is a seeding run.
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
