"""Nowcast: an estimate of an item's current price.

NBS item-level prices lag several months behind, while the CPI food index is
more recent. The estimate uses, in order of preference:

1. Crowd: trust-weighted median of real, unflagged reports from the last
   30 days, when at least MIN_CROWD_PEOPLE different people have reported.

2. Food inflation: the last official price grown by the food index's
   month-on-month changes since then:

       estimate = official price x (1 + m1/100) x (1 + m2/100) x ...

   This assumes the item moved like the average food basket, so it is
   always labelled as an estimate.
"""
from datetime import datetime
import numpy as np
from sqlalchemy.orm import Session
from app.services.trust_score import (
    latest_vote_per_person, robust_inlier_mask, vote_weight, weighted_median,
)
from app.services.forecast_common import DbForecastData

MIN_CROWD_PEOPLE = 5


def _crowd_estimate(commodity_id: int, data: DbForecastData) -> dict | None:
    votes = latest_vote_per_person(data.crowd_rows(commodity_id))  # real, unflagged, last 30 days
    if len(votes) < MIN_CROWD_PEOPLE:
        return None
    prices = np.array([v.price_ngn for v in votes], dtype=float)
    mask = robust_inlier_mask(prices)
    kept = [v for v, k in zip(votes, mask) if k]
    if len(kept) < MIN_CROWD_PEOPLE:
        return None
    trust = data.trust({v.submitter_hash for v in kept if v.submitter_hash})
    weights = np.array([vote_weight(v, trust) for v in kept], dtype=float)
    return {
        "price": round(weighted_median(np.array([v.price_ngn for v in kept], dtype=float), weights), 2),
        "people": len(kept),
        "as_of": datetime.utcnow().date(),
    }


def compute_nowcast(commodity_id: int, db: Session, data: DbForecastData | None = None) -> dict | None:
    data = data or DbForecastData(db)
    rows = data.nbs_rows(commodity_id)
    if not rows:
        return None
    latest = rows[-1]
    official_price, official_month = latest.avg_price_ngn, latest.date

    base = {
        "official_price": round(official_price, 2),
        "official_month": official_month.strftime("%B %Y"),
    }

    crowd = _crowd_estimate(commodity_id, data)
    if crowd:
        return {
            **base,
            "price": crowd["price"],
            "as_of": crowd["as_of"].strftime("%d %B %Y"),
            "as_of_date": crowd["as_of"].isoformat(),
            "method": "crowd",
            "people": crowd["people"],
            "change_since_official_pct": round((crowd["price"] / official_price - 1) * 100, 2),
            "explanation": f"Median of {crowd['people']} people's reports in the last 30 days.",
        }

    months = data.food_months_after(official_month)
    if not months:
        return None

    factor = 1.0
    for m in months:
        factor *= 1 + m.food_mom_pct / 100
    price = official_price * factor
    as_of = months[-1].date.strftime("%B %Y")
    return {
        **base,
        "price": round(price, 2),
        "as_of": as_of,
        "as_of_date": months[-1].date.isoformat(),
        "method": "food_inflation",
        "people": 0,
        "change_since_official_pct": round((factor - 1) * 100, 2),
        "explanation": (
            f"The {base['official_month']} official price, adjusted by NBS food inflation "
            f"through {as_of} ({(factor - 1) * 100:+.1f}%). Assumes this item moved like the "
            f"average food basket, so treat it as a rough guide."
        ),
    }
