"""
Turns raw crowd submissions into a trustworthy market price.

Three steps, in this order:

1. ONE VOTE PER PERSON (Fix 1)
   Each submitter's LATEST report for a market counts; their earlier ones
   are dropped. Re-submitting therefore corrects a typo instead of adding
   weight. Old rows with no submitter_hash count as their own person each,
   so pre-existing data behaves as before.

2. ROBUST OUTLIER REMOVAL (Fix 3)
   Uses the median absolute deviation (MAD) instead of mean +/- 2 standard
   deviations. Fake prices drag the mean and inflate the SD, so they hide
   inside a mean/SD band. The median and MAD only look at the middle of the
   data, so a minority of fakes can't move the yardstick they're measured
   with. Rule (Iglewicz & Hoaglin): robust z = 0.6745 * |x - median| / MAD,
   drop anything above 3.5 (MAD floored at 5% of the median - see below).

3. TRUST-WEIGHTED MEDIAN (contributor trust scores)
   Each person's vote is weighted by their track record (see
   contributor_trust): a brand-new device counts 0.6, rising to 1.0 as its
   earlier reports (older than a day) prove clean; devices whose reports
   keep getting flagged count less. The market price is the weighted median.

4. VERIFIED = AT LEAST 3 DIFFERENT PEOPLE *AND* ENOUGH TOTAL TRUST
   A price is only shown once 3+ different people remain after steps 1-2
   AND their trust adds up to at least MIN_TOTAL_TRUST (2.0). Three brand-new
   phones (3 x 0.6 = 1.8) are not enough on their own; four are, or three
   with some history.

Limitation, stated honestly: if fakes are MORE than half of the people
reporting at a market, they become the median and no statistic can tell.
That's what the city price band in spam_detection.py (Fix 2) is for.
"""
import numpy as np
from typing import Iterable, List
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func
from app import models


MIN_CONTRIBUTORS = 3   # different people needed before a price is shown as verified
MIN_TOTAL_TRUST = 2.0  # and their trust weights must add up to at least this

# Contributor trust (weights between TRUST_FLOOR and 1.0)
TRUST_NEW = 0.6          # a device with no track record
TRUST_STEP = 0.1         # + per earlier clean report (older than TRUST_AGE_HOURS)
TRUST_FLOOR = 0.2
TRUST_AGE_HOURS = 24     # reports must be this old to build trust (no instant farming)
TRUST_LOOKBACK_DAYS = 90
MIN_SUBMISSIONS = MIN_CONTRIBUTORS  # old name, still imported elsewhere
MAD_Z_THRESHOLD = 3.5


MAD_FLOOR_PCT = 5.0  # the "typical spread" is never assumed smaller than 5% of the median


def robust_inlier_mask(values: Iterable[float], z_threshold: float = MAD_Z_THRESHOLD) -> np.ndarray:
    """
    True for values that are NOT outliers by the MAD rule:
        robust z = 0.6745 x |price - median| / spread,   drop if z > 3.5
    where spread = MAD, but never less than 5% of the median.

    Why the 5% floor: if most people report almost the same price (N1,300,
    N1,301, N1,302) the MAD is ~N1, and an honest N1,310 would score z = 5.7
    and be thrown away. Real sellers differ by more than that. With the floor,
    a price is only dropped if it's more than about 26% (3.5 / 0.6745 x 5%)
    from the middle - fakes far away are still caught.
    """
    arr = np.asarray(list(values), dtype=float)
    if len(arr) < 3:
        return np.ones(len(arr), dtype=bool)

    med = np.median(arr)
    abs_dev = np.abs(arr - med)
    spread = max(np.median(abs_dev), abs(med) * MAD_FLOOR_PCT / 100)
    if spread == 0:
        return np.ones(len(arr), dtype=bool)
    return 0.6745 * abs_dev / spread <= z_threshold


def _person_key(row: models.PriceSubmission) -> str:
    return row.submitter_hash or f"row-{row.id}"


def latest_vote_per_person(rows: List[models.PriceSubmission]) -> List[models.PriceSubmission]:
    latest: dict[str, models.PriceSubmission] = {}
    for r in rows:
        k = _person_key(r)
        if k not in latest or r.submitted_at > latest[k].submitted_at:
            latest[k] = r
    return list(latest.values())


def contributor_trust(db: Session, submitter_hashes: Iterable[str]) -> dict[str, float]:
    """
    Trust weight for each submitter, from their own history:

        weight = min(1, 0.6 + 0.1 x clean reports older than 24h)
                 x (1 - 0.75 x share of their reports that got flagged)
        (never below 0.2)

    Why "older than 24h": otherwise someone could instantly build trust by
    firing off a batch of believable prices. Why the flagged share: someone
    whose prices keep landing far from everyone else's is probably careless
    or dishonest, so their vote counts less.
    """
    hashes = [h for h in set(submitter_hashes) if h]
    if not hashes:
        return {}
    now = datetime.utcnow()
    since = now - timedelta(days=TRUST_LOOKBACK_DAYS)
    aged_before = now - timedelta(hours=TRUST_AGE_HOURS)
    rows = (
        db.query(
            models.PriceSubmission.submitter_hash,
            func.count(models.PriceSubmission.id).filter(
                models.PriceSubmission.is_flagged == False,  # noqa: E712
                models.PriceSubmission.submitted_at < aged_before,
            ),
            func.count(models.PriceSubmission.id).filter(models.PriceSubmission.is_flagged == True),  # noqa: E712
            func.count(models.PriceSubmission.id),
        )
        .filter(
            models.PriceSubmission.submitter_hash.in_(hashes),
            models.PriceSubmission.submitted_at >= since,
        )
        .group_by(models.PriceSubmission.submitter_hash)
        .all()
    )
    out = {h: TRUST_NEW for h in hashes}
    for h, clean_aged, flagged, total in rows:
        w = min(1.0, TRUST_NEW + TRUST_STEP * (clean_aged or 0))
        if total:
            w *= 1 - 0.75 * ((flagged or 0) / total)
        out[h] = round(max(TRUST_FLOOR, w), 3)
    return out


def vote_weight(row: models.PriceSubmission, trust: dict[str, float]) -> float:
    # Demo rows and old rows without a device ID keep full weight (previous behaviour).
    if row.is_demo or not row.submitter_hash:
        return 1.0
    return trust.get(row.submitter_hash, TRUST_NEW)


def weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    """The value where half the total weight lies below and half above."""
    order = np.argsort(values)
    v, w = values[order], weights[order]
    cum = np.cumsum(w)
    return float(v[np.searchsorted(cum, cum[-1] / 2.0)])


def aggregate_market(rows: List[models.PriceSubmission], trust: dict[str, float] | None = None) -> dict | None:
    """Trusted price for one market from its (unflagged, in-window) submissions.
    Returns None unless MIN_CONTRIBUTORS people with MIN_TOTAL_TRUST remain."""
    if not rows:
        return None
    trust = trust or {}
    votes = latest_vote_per_person(rows)
    prices = np.array([v.price_ngn for v in votes], dtype=float)
    mask = robust_inlier_mask(prices)
    kept_votes = [v for v, keep in zip(votes, mask) if keep]
    if len(kept_votes) < MIN_CONTRIBUTORS:
        return None

    kept_prices = np.array([v.price_ngn for v in kept_votes], dtype=float)
    weights = np.array([vote_weight(v, trust) for v in kept_votes], dtype=float)
    if weights.sum() < MIN_TOTAL_TRUST:
        return None

    return {
        "median_price": round(weighted_median(kept_prices, weights), 2),
        "contributor_count": len(kept_votes),
        "trust_total": round(float(weights.sum()), 2),
        "submission_count": len(rows),
        "outliers_removed": int((~mask).sum()),
        # share of the counted people who are SIMULATED demo reports (0-1)
        "demo_share": round(sum(1 for v in kept_votes if v.is_demo) / len(kept_votes), 2),
        "last_updated": max(r.submitted_at for r in rows),
        "is_verified": True,
    }


def compute_trusted_price(prices: List[float]) -> float | None:
    """Kept for backwards compatibility: price-only version (each price = one person)."""
    arr = np.asarray(prices, dtype=float)
    if len(arr) < MIN_CONTRIBUTORS:
        return None
    kept = arr[robust_inlier_mask(arr)]
    if len(kept) < MIN_CONTRIBUTORS:
        return None
    return round(float(np.median(kept)), 2)


def _recent_city_rows(commodity_id: int, city: str, db: Session, days_back: int):
    cutoff = datetime.utcnow() - timedelta(days=days_back)
    return (
        db.query(models.PriceSubmission, models.Market)
        .join(models.Market, models.PriceSubmission.market_id == models.Market.id)
        .filter(
            models.PriceSubmission.commodity_id == commodity_id,
            models.Market.city.ilike(city),
            models.PriceSubmission.submitted_at >= cutoff,
            models.PriceSubmission.is_flagged == False,  # noqa: E712
        )
        .all()
    )


def get_market_prices(
    commodity_id: int,
    city: str,
    db: Session,
    days_back: int = 30,
) -> List[dict]:
    """Verified prices for a commodity across all markets in a city, cheapest first."""
    by_market: dict[int, dict] = {}
    for submission, market in _recent_city_rows(commodity_id, city, db, days_back):
        g = by_market.setdefault(market.id, {"market": market, "rows": []})
        g["rows"].append(submission)

    all_rows = [r for g in by_market.values() for r in g["rows"]]
    trust = contributor_trust(db, (r.submitter_hash for r in all_rows))

    results = []
    for mid, g in by_market.items():
        agg = aggregate_market(g["rows"], trust)
        if agg is None:
            continue
        m = g["market"]
        results.append({
            "market_id": mid,
            "market_name": m.name,
            "city": m.city,
            "state": m.state,
            **agg,
        })

    return sorted(results, key=lambda x: x["median_price"])


MIN_CITY_REFERENCE_PEOPLE = 5


def city_reference_price(
    commodity_id: int,
    city: str,
    db: Session,
    exclude_submitter: str | None = None,
    days_back: int = 30,
) -> float | None:
    """
    The "normal" price of an item in a city right now: robust median of each
    person's latest report across all the city's markets, excluding the person
    currently submitting (so they can't set their own yardstick). None if fewer
    than MIN_CITY_REFERENCE_PEOPLE different people have reported.
    """
    rows = [s for s, _m in _recent_city_rows(commodity_id, city, db, days_back)
            if not (exclude_submitter and s.submitter_hash == exclude_submitter)]
    # one vote per person per market, across the city
    latest: dict[tuple, models.PriceSubmission] = {}
    for r in rows:
        k = (_person_key(r), r.market_id)
        if k not in latest or r.submitted_at > latest[k].submitted_at:
            latest[k] = r
    people = {_person_key(r) for r in latest.values()}
    if len(people) < MIN_CITY_REFERENCE_PEOPLE:
        return None
    prices = np.array([r.price_ngn for r in latest.values()], dtype=float)
    kept = prices[robust_inlier_mask(prices)]
    return float(np.median(kept)) if len(kept) else None
