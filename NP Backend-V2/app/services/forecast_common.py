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
    """
    An item with no local harvest months is treated as imported (its price
    follows the exchange rate). The old seeder stored missing values as the
    string "nan", which made every imported item look locally grown - this
    treats those placeholder strings as missing too.
    """
    if harvest_row is None:
        return True
    value = (harvest_row.harvest_months or "").strip().lower()
    return value in _MISSING


def _prev_month(d: date) -> date:
    return date(d.year - 1, 12, 1) if d.month == 1 else date(d.year, d.month - 1, 1)


def macro_change_pct(db: Session, model, column: str, as_of: date) -> tuple[float, date | None]:
    """
    Month-over-month % change of a monthly macro series (fuel price or
    exchange rate) for the month the food data is "as of".

    Why as_of and not simply the latest row: the model was trained on
    "fuel/FX change in the same month as the last known food price". If the
    food data stops in May but FX data runs to December, using the
    December change would feed the model a signal from 6 months later than
    it ever saw in training. Falls back to the latest two rows only when
    the as_of month isn't in the table at all.

    Returns (pct_change, month_used).
    """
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
