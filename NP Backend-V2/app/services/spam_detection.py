"""
Checks run on every crowd-submitted price, before it's saved.

REJECTED outright (HTTP 429, nothing saved):
  1. Speed limits - one device may submit at most N prices per hour, one IP
     at most M per hour (IP limit is looser because many people share a
     mobile-carrier IP).
  2. Double-submit - the SAME person sending the same price for the same
     item and market within 90 seconds (a double tap / retried request).
     Scoped to the person, so two different shoppers who both see N1,400
     aren't blocked.

SAVED BUT FLAGGED (kept for review, not counted in prices):
  3. Price band (Fix 2) - compared with the item's recent "normal" price in
     the SAME CITY (robust median of other people's reports). More than
     city_price_band_pct (default 40%) away -> flagged. If the city doesn't
     have enough reports yet, compared with the NBS national average using a
     wider band (default 60%), since national averages hide city differences.
  4. Burst - an unusual number of reports for one item at one market in
     5 minutes. Could be a genuine market-day rush, so flagged, not rejected.

Flagged rows are excluded from every price calculation (trust_score.py).
"""
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func
from fastapi import HTTPException
from app import models
from app.config import get_settings
from app.services.trust_score import city_reference_price

DUPLICATE_WINDOW_SECONDS = 90
BURST_WINDOW_MINUTES = 5
BURST_THRESHOLD = 8


def enforce_rate_limits(submitter_hash: str, ip_hash: str, db: Session) -> None:
    s = get_settings()
    since = datetime.utcnow() - timedelta(hours=1)

    by_device = (
        db.query(func.count(models.PriceSubmission.id))
        .filter(models.PriceSubmission.submitter_hash == submitter_hash,
                models.PriceSubmission.submitted_at >= since)
        .scalar()
    )
    if by_device >= s.max_submissions_per_device_hour:
        raise HTTPException(
            status_code=429,
            detail=(f"You've submitted {by_device} prices in the last hour - thank you! "
                    "Please take a short break and try again later."),
        )

    by_ip = (
        db.query(func.count(models.PriceSubmission.id))
        .filter(models.PriceSubmission.ip_hash == ip_hash,
                models.PriceSubmission.submitted_at >= since)
        .scalar()
    )
    if by_ip >= s.max_submissions_per_ip_hour:
        raise HTTPException(
            status_code=429,
            detail="Too many submissions from this network right now. Please try again later.",
        )


def reject_if_exact_duplicate(
    commodity_id: int, market_id: int, price_ngn: float, submitter_hash: str, db: Session
) -> None:
    cutoff = datetime.utcnow() - timedelta(seconds=DUPLICATE_WINDOW_SECONDS)
    dup = (
        db.query(models.PriceSubmission.id)
        .filter(
            models.PriceSubmission.commodity_id == commodity_id,
            models.PriceSubmission.market_id == market_id,
            models.PriceSubmission.price_ngn == price_ngn,
            models.PriceSubmission.submitter_hash == submitter_hash,
            models.PriceSubmission.submitted_at >= cutoff,
        )
        .first()
    )
    if dup:
        raise HTTPException(
            status_code=429,
            detail="You just submitted this exact price - it's already been recorded.",
        )


def evaluate_submission(
    commodity_id: int,
    market: models.Market,
    price_ngn: float,
    submitter_hash: str,
    db: Session,
) -> tuple[bool, str | None, float | None]:
    """Returns (is_flagged, flag_reason, reference_price_used)."""
    s = get_settings()

    # 1. City price band (falls back to national NBS average)
    reference = city_reference_price(commodity_id, market.city, db, exclude_submitter=submitter_hash)
    if reference is not None:
        band, reason = s.city_price_band_pct / 100, "outside_city_range"
    else:
        latest_nbs = (
            db.query(models.NBSHistoricalPrice.avg_price_ngn)
            .filter(models.NBSHistoricalPrice.commodity_id == commodity_id)
            .order_by(models.NBSHistoricalPrice.date.desc())
            .first()
        )
        reference = latest_nbs[0] if latest_nbs else None
        band, reason = s.national_price_band_pct / 100, "outside_national_range"

    if reference:
        low, high = reference * (1 - band), reference * (1 + band)
        if not (low <= price_ngn <= high):
            return True, reason, round(reference, 2)

    # 2. Burst of reports for this item at this market
    burst_cutoff = datetime.utcnow() - timedelta(minutes=BURST_WINDOW_MINUTES)
    recent_count = (
        db.query(func.count(models.PriceSubmission.id))
        .filter(
            models.PriceSubmission.commodity_id == commodity_id,
            models.PriceSubmission.market_id == market.id,
            models.PriceSubmission.submitted_at >= burst_cutoff,
        )
        .scalar()
    )
    if recent_count is not None and recent_count >= BURST_THRESHOLD:
        return True, "submission_burst", round(reference, 2) if reference else None

    return False, None, round(reference, 2) if reference else None
