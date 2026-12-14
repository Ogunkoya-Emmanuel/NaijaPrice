"""Dashboard data for all commodities.

PreloadedForecastData loads everything in a handful of queries and every
forecast is computed in memory. The finished list is kept in memory for
CACHE_SECONDS.
"""
import threading
import time
from sqlalchemy.orm import Session
from app.services.forecast_common import PreloadedForecastData
from app.services.ml_forecast_engine import compute_forecast
from app.services.nowcast import compute_nowcast

CACHE_SECONDS = 600

_lock = threading.Lock()
_cache: dict = {"built_at": 0.0, "rows": None}


def build_dashboard(db: Session) -> list[dict]:
    data = PreloadedForecastData(db)
    rows = []
    for c in data.commodities:
        r = compute_forecast(c.id, db, data)
        if not r:
            continue
        nc = compute_nowcast(c.id, db, data)
        rows.append({
            "commodity_id": c.id,
            "commodity": c.name,
            "category": c.category,
            "unit": c.unit,
            "direction": r["direction"],
            "forecast_pct": r["forecast_pct"],
            "confidence": r["confidence"],
            "buying_advice": r["buying_advice"],
            "current_price": r["current_price"],
            "target_month": r["target_month"],
            "data_as_of": r.get("data_as_of"),
            "model_used": r.get("model_used", "rule_based"),
            "nowcast_price": nc["price"] if nc else None,
            "nowcast_as_of": nc["as_of"] if nc else None,
            "nowcast_method": nc["method"] if nc else None,
        })
    return rows


def get_dashboard(db: Session) -> list[dict]:
    now = time.monotonic()
    rows = _cache["rows"]
    if rows is not None and now - _cache["built_at"] < CACHE_SECONDS:
        return rows
    # Only one request rebuilds at a time; others wait for its result.
    with _lock:
        if _cache["rows"] is not None and time.monotonic() - _cache["built_at"] < CACHE_SECONDS:
            return _cache["rows"]
        rows = build_dashboard(db)
        _cache.update(rows=rows, built_at=time.monotonic())
        return rows


def clear_dashboard_cache() -> None:
    _cache.update(rows=None, built_at=0.0)
