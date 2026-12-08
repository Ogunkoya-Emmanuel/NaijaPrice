"""baseline

Revision ID: 727f5320ff3c
Revises:
Create Date: 2026-09-04 13:16:11.680011

Creates the schema as it stood when Alembic was introduced.

This file used to be empty ("pass"), which only worked because the
production database had already been created by Base.metadata.create_all()
before Alembic was added and was then stamped at this revision. On a fresh
database that meant `alembic upgrade head` crashed at the next migration
(forecasts_cache didn't exist). Databases already stamped at this revision
never re-run it, so filling it in is safe for production.

Columns added by later migrations (forecasts_cache.current_price,
price_submissions.is_demo) are deliberately NOT created here.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '727f5320ff3c'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "commodities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("category", sa.String(50)),
        sa.Column("unit", sa.String(50)),
        sa.Column("is_agricultural", sa.Boolean()),
    )
    op.create_index("ix_commodities_id", "commodities", ["id"])
    op.create_index("ix_commodities_name", "commodities", ["name"], unique=True)

    op.create_table(
        "markets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("state", sa.String(100), nullable=False),
        sa.Column("zone", sa.String(50)),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.UniqueConstraint("name", "city", name="uq_market_name_city"),
    )
    op.create_index("ix_markets_id", "markets", ["id"])

    op.create_table(
        "nbs_historical_prices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("commodity_id", sa.Integer(), sa.ForeignKey("commodities.id"), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("avg_price_ngn", sa.Float(), nullable=False),
        sa.Column("mom_pct", sa.Float(), nullable=True),
        sa.Column("yoy_pct", sa.Float(), nullable=True),
        sa.Column("highest_state", sa.String(100), nullable=True),
        sa.Column("highest_price", sa.Float(), nullable=True),
        sa.Column("lowest_state", sa.String(100), nullable=True),
        sa.Column("lowest_price", sa.Float(), nullable=True),
        sa.Column("source", sa.String(20)),
        sa.UniqueConstraint("commodity_id", "date", name="uq_nbs_commodity_date"),
    )
    op.create_index("ix_nbs_historical_prices_id", "nbs_historical_prices", ["id"])
    op.create_index("ix_nbs_historical_prices_date", "nbs_historical_prices", ["date"])

    op.create_table(
        "price_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("commodity_id", sa.Integer(), sa.ForeignKey("commodities.id"), nullable=False),
        sa.Column("market_id", sa.Integer(), sa.ForeignKey("markets.id"), nullable=False),
        sa.Column("price_ngn", sa.Float(), nullable=False),
        sa.Column("quantity_unit", sa.String(50), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("is_flagged", sa.Boolean()),
        sa.Column("flag_reason", sa.String(50), nullable=True),
    )
    op.create_index("ix_price_submissions_id", "price_submissions", ["id"])

    op.create_table(
        "market_price_aggregates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("commodity_id", sa.Integer(), sa.ForeignKey("commodities.id"), nullable=False),
        sa.Column("market_id", sa.Integer(), sa.ForeignKey("markets.id"), nullable=False),
        sa.Column("period", sa.Date(), nullable=False),
        sa.Column("median_price", sa.Float(), nullable=True),
        sa.Column("submission_count", sa.Integer()),
        sa.Column("last_updated", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("commodity_id", "market_id", "period", name="uq_aggregate"),
    )
    op.create_index("ix_market_price_aggregates_id", "market_price_aggregates", ["id"])

    op.create_table(
        "pms_fuel_prices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("national_avg_pms_ngn", sa.Float(), nullable=True),
        sa.Column("mom_pct", sa.Float(), nullable=True),
        sa.Column("yoy_pct", sa.Float(), nullable=True),
    )
    op.create_index("ix_pms_fuel_prices_id", "pms_fuel_prices", ["id"])
    op.create_index("ix_pms_fuel_prices_date", "pms_fuel_prices", ["date"], unique=True)

    op.create_table(
        "exchange_rates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("avg_closing_rate", sa.Float(), nullable=True),
        sa.Column("avg_weighted_rate", sa.Float(), nullable=True),
        sa.Column("month_end_close", sa.Float(), nullable=True),
        sa.Column("trading_days", sa.Integer(), nullable=True),
    )
    op.create_index("ix_exchange_rates_id", "exchange_rates", ["id"])
    op.create_index("ix_exchange_rates_date", "exchange_rates", ["date"], unique=True)

    op.create_table(
        "harvest_calendar",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("commodity_id", sa.Integer(), sa.ForeignKey("commodities.id"), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("is_harvest_month", sa.Boolean()),
        sa.Column("is_lean_month", sa.Boolean()),
        sa.Column("harvest_months", sa.String(50), nullable=True),
        sa.Column("lean_months", sa.String(50), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.UniqueConstraint("commodity_id", "month", name="uq_harvest_commodity_month"),
    )
    op.create_index("ix_harvest_calendar_id", "harvest_calendar", ["id"])

    op.create_table(
        "forecasts_cache",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("commodity_id", sa.Integer(), sa.ForeignKey("commodities.id"), nullable=False),
        sa.Column("forecast_date", sa.Date(), nullable=False),
        sa.Column("target_month", sa.Date(), nullable=False),
        sa.Column("forecast_pct", sa.Float(), nullable=True),
        sa.Column("direction", sa.String(10), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("buying_advice", sa.String(20), nullable=True),
        sa.Column("ai_explanation", sa.Text(), nullable=True),
        sa.Column("seasonal_signal", sa.Float(), nullable=True),
        sa.Column("harvest_adj", sa.Float(), nullable=True),
        sa.Column("fuel_adj", sa.Float(), nullable=True),
        sa.Column("fx_adj", sa.Float(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("commodity_id", "forecast_date", name="uq_forecast_commodity_date"),
    )
    op.create_index("ix_forecasts_cache_id", "forecasts_cache", ["id"])


def downgrade() -> None:
    for table in [
        "forecasts_cache", "harvest_calendar", "exchange_rates", "pms_fuel_prices",
        "market_price_aggregates", "price_submissions", "nbs_historical_prices",
        "markets", "commodities",
    ]:
        op.drop_table(table)
