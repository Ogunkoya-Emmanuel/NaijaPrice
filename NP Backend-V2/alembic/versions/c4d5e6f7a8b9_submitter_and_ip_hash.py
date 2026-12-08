"""add submitter_hash and ip_hash to price_submissions

Revision ID: c4d5e6f7a8b9
Revises: b3c1d2e4f5a6
Create Date: 2026-12-08 08:00:00

submitter_hash: salted hash of an anonymous per-device ID, so "verified"
can mean 3 different people instead of 3 clicks from one person.
ip_hash: salted hash of the client IP, used only for rate limiting.

Existing rows keep NULL; the price logic treats each NULL row as its own
submitter, so old data behaves exactly as before.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c4d5e6f7a8b9'
down_revision: Union[str, Sequence[str], None] = 'b3c1d2e4f5a6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("price_submissions", sa.Column("submitter_hash", sa.String(64), nullable=True))
    op.add_column("price_submissions", sa.Column("ip_hash", sa.String(64), nullable=True))
    op.create_index("ix_price_submissions_submitter_hash", "price_submissions", ["submitter_hash"])
    op.create_index("ix_price_submissions_ip_hash", "price_submissions", ["ip_hash"])


def downgrade() -> None:
    op.drop_index("ix_price_submissions_ip_hash", table_name="price_submissions")
    op.drop_index("ix_price_submissions_submitter_hash", table_name="price_submissions")
    op.drop_column("price_submissions", "ip_hash")
    op.drop_column("price_submissions", "submitter_hash")
