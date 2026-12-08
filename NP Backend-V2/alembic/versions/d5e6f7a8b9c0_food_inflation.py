"""add food_inflation table (NBS monthly food inflation, for nowcasting)

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-12-08 09:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd5e6f7a8b9c0'
down_revision: Union[str, Sequence[str], None] = 'c4d5e6f7a8b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "food_inflation",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("food_mom_pct", sa.Float(), nullable=False),
        sa.Column("food_yoy_pct", sa.Float(), nullable=True),
        sa.Column("source", sa.String(120), nullable=True),
    )
    op.create_index("ix_food_inflation_id", "food_inflation", ["id"])
    op.create_index("ix_food_inflation_date", "food_inflation", ["date"], unique=True)


def downgrade() -> None:
    op.drop_table("food_inflation")
