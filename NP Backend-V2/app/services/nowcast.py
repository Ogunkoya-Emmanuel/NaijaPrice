"""
Nowcasting: an estimate of what an item costs NOW, not at the last official
survey.

Problem: NBS's Selected Food Price Watch (item-level prices) lags months
behind - in December 2026 the latest is May 2026. But NBS's monthly CPI
report, which includes a food price index, is out to October 2026.

Two ways to estimate today's price, best first:

1. CROWD (when enough real people have reported in the last 30 days)
   Trust-weighted median of real, non-demo reports from at least
   MIN_CROWD_PEOPLE different people across all cities. This is a direct
   measurement, so it wins when available.

2. FOOD INFLATION (otherwise)
   Take the last official price and grow it by the food index's month-on-month
   changes since then:

       estimate = official price x (1 + m1/100) x (1 + m2/100) x ...

   Example: beans N1,345 in May; food prices then rose +3.75%, +5.56%,
   +1.02%, -1.55%, -0.75% (Jun-Oct) -> N1,345 x 1.081 = about N1,454 in October.

   Honest limitation: this assumes the item moved like the AVERAGE food
   basket. Tomatoes and onions swing far more than that, so this is a rough
   guide, labelled as an estimate everywhere it's shown.
"""
from datetime import datetime, timedelta
import numpy as np
from sqlalchemy.orm import Session
from app import models
from app.services.trust_score import (
    latest_vote_per_person, robust_inlier_mask, contributor_trust, vote_weight, weighted_median,
)

MIN_CROWD_PEOPLE = 5


def _crowd_estimate(commodity_id: int, db: Session, days_back: int = 30) -> dict | None:
    cutoff = datetime.utcnow() - timedelta(days=days_back)
    rows = (
        db.query(models.PriceSubmission)
        .filter(
            models.PriceSubmission.commodity_id == commodity_id,
            models.PriceSubmission.submitted_at >= cutoff,
            models.PriceSubmission.is_flagged == False,  # noqa: E712
            models.PriceSubmission.is_demo == False,     # noqa: E712  simulated data never counts here
        )
        .all()
    )
    votes = latest_vote_per_person(rows)
    if len(votes) < MIN_CROWD_PEOPLE:
        return None
    prices = np.array([v.price_ngn for v in votes], dtype=float)
    mask = robust_inlier_mask(prices)
    kept = [v for v, k in zip(votes, mask) if k]
    if len(kept) < MIN_CROWD_PEOPLE:
        return None
    trust = contributor_trust(db, (v.submitter_hash for v in kept))
    weights = np.array([vote_weight(v, trust) for v in kept], dtype=float)
    return {
        "price": round(weighted_median(np.array([v.price_ngn for v in kept], dtype=float), weights), 2),
        "people": len(kept),
        "as_of": datetime.utcnow().date(),
    }


def compute_nowcast(commodity_id: int, db: Session) -> dict | None:
    latest = (
        db.query(models.NBSHistoricalPrice)
        .filter(models.NBSHistoricalPrice.commodity_id == commodity_id)
        .order_by(models.NBSHistoricalPrice.date.desc())
        .first()
    )
    if latest is None:
        return None
    official_price, official_month = latest.avg_price_ngn, latest.date

    base = {
        "official_price": round(official_price, 2),
        "official_month": official_month.strftime("%B %Y"),
    }

    crowd = _crowd_estimate(commodity_id, db)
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

    months = (
        db.query(models.FoodInflation)
        .filter(models.FoodInflation.date > official_month)
        .order_by(models.FoodInflation.date)
        .all()
    )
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
