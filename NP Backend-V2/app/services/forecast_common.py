"""
Helpers shared by the rule-based and ML forecast engines.

Kept in one place so both engines make exactly the same decisions about
direction thresholds, buying advice, imported vs local items, and which
months of fuel / exchange-rate data to use.
"""
from datetime import date
from typing import Optional
from sqlalchemy.orm import Session
from app import models

_MISSING = {"", "nan", "none", "n/a", "null"}


def get_next_month(month: int) -> int:
    return (month % 12) + 1


def target_month_label(as_of: date) -> str:
    next_month = get_next_month(as_of.month)
    year = as_of.year if next_month > as_of.month else as_of.year + 1
    return date(year, next_month, 1).strftime("%B %Y")


def get_direction(pct: float) -> str:
    if pct > 3:
        return "up"
    if pct < -3:
        return "down"
    return "stable"


def get_buying_advice(direction: str, is_harvest: bool, is_lean: bool) -> str:
    if direction == "up" or is_lean:
        return "buy_now"
    if direction == "down" or is_harvest:
        return "wait"
    return "stable"


def is_import_commodity(harvest_row: Optional[models.HarvestCalendar]) -> bool:
    """An item with no local harvest months is treated as imported (its price
    follows the exchange rate). Placeholder strings like "nan" count as missing."""
    if harvest_row is None:
        return True
    value = (harvest_row.harvest_months or "").strip().lower()
    return value in _MISSING


def _prev_month(d: date) -> date:
    return date(d.year - 1, 12, 1) if d.month == 1 else date(d.year, d.month - 1, 1)


def macro_change_pct(db: Session, model, column: str, as_of: date) -> tuple[float, date | None]:
    """Month-over-month % change of a macro series (fuel price or exchange rate)
    for the month the food data is "as of", matching how the model's
    training features were built. Falls back to the latest two rows when
    that month isn't available.

    Returns (pct_change, month_used)."""
    as_of = date(as_of.year, as_of.month, 1)
    cur = db.query(model).filter(model.date == as_of).first()
    prev = db.query(model).filter(model.date == _prev_month(as_of)).first()
    if cur is None or prev is None:
        # Prefer the latest pair at or before as_of; only then the latest pair overall.
        rows = db.query(model).filter(model.date <= as_of).order_by(model.date.desc()).limit(2).all()
        if len(rows) < 2:
            rows = db.query(model).order_by(model.date.desc()).limit(2).all()
        if len(rows) < 2:
            return 0.0, None
        cur, prev = rows[0], rows[1]

    new, old = getattr(cur, column), getattr(prev, column)
    if not new or not old:
        return 0.0, None
    return ((new - old) / old) * 100, cur.date


# ── Data providers ────────────────────────────────────────────────────────────
#   DbForecastData        - fetches on demand (single commodity).
#   PreloadedForecastData - loads data for all commodities up front (dashboard).

from collections import defaultdict
from datetime import datetime, timedelta


def _macro_change_from_rows(rows: list, column: str, as_of: date) -> tuple[float, date | None]:
    """Same rule as macro_change_pct, on rows already loaded (sorted by date)."""
    as_of = date(as_of.year, as_of.month, 1)
    by_date = {r.date: r for r in rows}
    cur, prev = by_date.get(as_of), by_date.get(_prev_month(as_of))
    if cur is None or prev is None:
        earlier = [r for r in rows if r.date <= as_of]
        pair = earlier[-2:] if len(earlier) >= 2 else rows[-2:]
        if len(pair) < 2:
            return 0.0, None
        prev, cur = pair[0], pair[1]
    new, old = getattr(cur, column), getattr(prev, column)
    if not new or not old:
        return 0.0, None
    return ((new - old) / old) * 100, cur.date


_MACRO = {
    "fuel": (models.PMSFuelPrice, "national_avg_pms_ngn"),
    "fx": (models.ExchangeRate, "avg_closing_rate"),
}
CROWD_WINDOW_DAYS = 30


class DbForecastData:
    """Fetches from the database on demand (memoised within one request)."""

    def __init__(self, db: Session):
        self.db = db
        self._nbs: dict[int, list] = {}
        self._macro: dict[str, list] = {}
        self._food: list | None = None

    def commodity(self, commodity_id: int):
        return self.db.query(models.Commodity).filter(models.Commodity.id == commodity_id).first()

    def nbs_rows(self, commodity_id: int) -> list:
        if commodity_id not in self._nbs:
            self._nbs[commodity_id] = (
                self.db.query(models.NBSHistoricalPrice)
                .filter(models.NBSHistoricalPrice.commodity_id == commodity_id)
                .order_by(models.NBSHistoricalPrice.date)
                .all()
            )
        return self._nbs[commodity_id]

    def harvest_row(self, commodity_id: int, month: int):
        return (
            self.db.query(models.HarvestCalendar)
            .filter(models.HarvestCalendar.commodity_id == commodity_id,
                    models.HarvestCalendar.month == month)
            .first()
        )

    def macro_change(self, kind: str, as_of: date) -> tuple[float, date | None]:
        model, column = _MACRO[kind]
        if kind not in self._macro:
            self._macro[kind] = self.db.query(model).order_by(model.date).all()  # tiny tables
        return _macro_change_from_rows(self._macro[kind], column, as_of)

    def food_months_after(self, d: date) -> list:
        if self._food is None:
            self._food = self.db.query(models.FoodInflation).order_by(models.FoodInflation.date).all()
        return [m for m in self._food if m.date > d]

    def crowd_rows(self, commodity_id: int) -> list:
        """Real (non-demo), unflagged reports from the last 30 days, all cities."""
        cutoff = datetime.utcnow() - timedelta(days=CROWD_WINDOW_DAYS)
        return (
            self.db.query(models.PriceSubmission)
            .filter(
                models.PriceSubmission.commodity_id == commodity_id,
                models.PriceSubmission.submitted_at >= cutoff,
                models.PriceSubmission.is_flagged == False,  # noqa: E712
                models.PriceSubmission.is_demo == False,     # noqa: E712
            )
            .all()
        )

    def trust(self, hashes) -> dict[str, float]:
        from app.services.trust_score import contributor_trust
        return contributor_trust(self.db, hashes)


class PreloadedForecastData(DbForecastData):
    """Loads everything the dashboard needs for all commodities up front."""

    def __init__(self, db: Session):
        super().__init__(db)
        self.commodities = db.query(models.Commodity).order_by(models.Commodity.id).all()
        self._by_id = {c.id: c for c in self.commodities}

        nbs = defaultdict(list)
        for r in db.query(models.NBSHistoricalPrice).order_by(
            models.NBSHistoricalPrice.commodity_id, models.NBSHistoricalPrice.date
        ):
            nbs[r.commodity_id].append(r)
        self._nbs = nbs

        self._harvest = {(h.commodity_id, h.month): h for h in db.query(models.HarvestCalendar)}
        self._macro = {k: db.query(m).order_by(m.date).all() for k, (m, _c) in _MACRO.items()}
        self._food = db.query(models.FoodInflation).order_by(models.FoodInflation.date).all()

        cutoff = datetime.utcnow() - timedelta(days=CROWD_WINDOW_DAYS)
        crowd = defaultdict(list)
        for s in db.query(models.PriceSubmission).filter(
            models.PriceSubmission.submitted_at >= cutoff,
            models.PriceSubmission.is_flagged == False,  # noqa: E712
            models.PriceSubmission.is_demo == False,     # noqa: E712
        ):
            crowd[s.commodity_id].append(s)
        self._crowd = crowd
        hashes = {s.submitter_hash for rows in crowd.values() for s in rows if s.submitter_hash}
        self._trust = super().trust(hashes) if hashes else {}

    def commodity(self, commodity_id: int):
        return self._by_id.get(commodity_id)

    def nbs_rows(self, commodity_id: int) -> list:
        return self._nbs.get(commodity_id, [])

    def harvest_row(self, commodity_id: int, month: int):
        return self._harvest.get((commodity_id, month))

    def crowd_rows(self, commodity_id: int) -> list:
        return self._crowd.get(commodity_id, [])

    def trust(self, hashes) -> dict[str, float]:
        return self._trust
