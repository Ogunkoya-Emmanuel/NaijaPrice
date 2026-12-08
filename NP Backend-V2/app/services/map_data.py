"""
Map view backend.

Markets already carry hardcoded lat/long from the seeder (25 markets
across 8 cities - see seed/seeder.py MARKETS), so no geocoding step is
needed here. This just assembles the response: plain market pins with
no commodity filter, or pins annotated with each market's trusted
crowd price for a given commodity when one is requested.
"""
from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy.orm import Session
from app import models
from app.services.trust_score import aggregate_market, contributor_trust


def get_map_markets(db: Session, commodity_id: Optional[int] = None, days_back: int = 30) -> list[dict]:
    markets = db.query(models.Market).order_by(models.Market.city, models.Market.name).all()

    if commodity_id is None:
        return [
            {
                "market_id": m.id, "name": m.name, "city": m.city, "state": m.state,
                "zone": m.zone, "latitude": m.latitude, "longitude": m.longitude,
                "median_price": None, "submission_count": 0, "contributor_count": 0,
                "demo_share": 0.0, "is_verified": False,
            }
            for m in markets
        ]

    cutoff = datetime.utcnow() - timedelta(days=days_back)
    rows = (
        db.query(models.PriceSubmission)
        .filter(
            models.PriceSubmission.commodity_id == commodity_id,
            models.PriceSubmission.submitted_at >= cutoff,
            models.PriceSubmission.is_flagged == False,
        )
        .all()
    )

    rows_by_market: dict[int, list] = {}
    for r in rows:
        rows_by_market.setdefault(r.market_id, []).append(r)

    trust = contributor_trust(db, (r.submitter_hash for r in rows))

    results = []
    for m in markets:
        market_rows = rows_by_market.get(m.id, [])
        agg = aggregate_market(market_rows, trust)  # one vote per person + MAD outlier removal
        results.append({
            "market_id": m.id, "name": m.name, "city": m.city, "state": m.state,
            "zone": m.zone, "latitude": m.latitude, "longitude": m.longitude,
            "median_price": agg["median_price"] if agg else None,
            "submission_count": len(market_rows),
            "contributor_count": agg["contributor_count"] if agg else 0,
            "demo_share": agg["demo_share"] if agg else 0.0,
            "is_verified": agg is not None,
        })
    return results
