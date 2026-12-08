"""Day-scoped forecast cache (forecasts_cache table).

Each commodity is computed at most once per calendar day. The same row stores
the AI explanation for the detail page.
"""
from datetime import date, datetime
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert
from app import models


def get_cached_forecast(commodity_id: int, db: Session) -> dict | None:
    row = (
        db.query(models.ForecastCache)
        .filter(
            models.ForecastCache.commodity_id == commodity_id,
            models.ForecastCache.forecast_date == date.today(),
        )
        .first()
    )
    if not row:
        return None
    return {
        "target_month": row.target_month.strftime("%B %Y") if row.target_month else None,
        "current_price": row.current_price,
        "forecast_pct": row.forecast_pct,
        "direction": row.direction,
        "confidence": row.confidence,
        "buying_advice": row.buying_advice,
    }


def save_forecast_to_cache(commodity_id: int, target_month, result: dict, db: Session) -> None:
    """Upserts today's row for this commodity (ON CONFLICT, so concurrent
    requests don't collide). target_month arrives as a "%B %Y" string and
    is parsed back to a date."""
    if isinstance(target_month, str):
        target_month = datetime.strptime(target_month, "%B %Y").date()

    stmt = pg_insert(models.ForecastCache).values(
        commodity_id=commodity_id,
        forecast_date=date.today(),
        target_month=target_month,
        current_price=result["current_price"],
        forecast_pct=result["forecast_pct"],
        direction=result["direction"],
        confidence=result["confidence"],
        buying_advice=result["buying_advice"],
    )
    stmt = stmt.on_conflict_do_update(
        constraint="uq_forecast_commodity_date",
        set_={
            "current_price": stmt.excluded.current_price,
            "forecast_pct": stmt.excluded.forecast_pct,
            "direction": stmt.excluded.direction,
            "confidence": stmt.excluded.confidence,
            "buying_advice": stmt.excluded.buying_advice,
        },
    )
    db.execute(stmt)
    db.commit()


def get_cached_explanation(commodity_id: int, db: Session) -> str | None:
    row = (
        db.query(models.ForecastCache.ai_explanation)
        .filter(
            models.ForecastCache.commodity_id == commodity_id,
            models.ForecastCache.forecast_date == date.today(),
        )
        .first()
    )
    return row[0] if row and row[0] else None


def save_forecast_with_explanation(commodity_id: int, result: dict, explanation: str, db: Session) -> None:
    """Upserts today's row including the AI explanation."""
    target_month = result["target_month"]
    if isinstance(target_month, str):
        target_month = datetime.strptime(target_month, "%B %Y").date()

    values = dict(
        commodity_id=commodity_id,
        forecast_date=date.today(),
        target_month=target_month,
        current_price=result["current_price"],
        forecast_pct=result["forecast_pct"],
        direction=result["direction"],
        confidence=result["confidence"],
        buying_advice=result["buying_advice"],
        ai_explanation=explanation,
    )
    stmt = pg_insert(models.ForecastCache).values(**values)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_forecast_commodity_date",
        set_={k: getattr(stmt.excluded, k) for k in values if k not in ("commodity_id", "forecast_date")},
    )
    db.execute(stmt)
    db.commit()
