"""
The dashboard's "all commodities" data, built fast and kept in memory.

1. FEW QUERIES: PreloadedForecastData loads everything for all 42 items in
   about 9 queries; every forecast and price estimate is then worked out in
   memory. (Before: 169-541 queries, one item at a time.)

2. MEMORY CACHE: the finished list is kept in the server's memory for
   CACHE_SECONDS. Within that window a dashboard visit doesn't touch the
   database at all. The inputs change slowly (official data monthly, crowd
   estimates only once 5+ real people report), so 10 minutes is plenty fresh.
   After a Render free-tier sleep the memory is empty and the first visit
   rebuilds it - which now takes a second or two instead of a minute.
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
    # Only one request rebuilds at a time; others arriving meanwhile wait and
    # then get the fresh copy instead of all rebuilding together.
    with _lock:
        if _cache["rows"] is not None and time.monotonic() - _cache["built_at"] < CACHE_SECONDS:
            return _cache["rows"]
        rows = build_dashboard(db)
        _cache.update(rows=rows, built_at=time.monotonic())
        return rows


def clear_dashboard_cache() -> None:
    _cache.update(rows=None, built_at=0.0)
