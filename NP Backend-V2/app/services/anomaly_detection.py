"""Anomaly detection on NBS commodity price history.

Flags months where a commodity's month-over-month % change is unusually
large (z-score against its own history). Used for the anomalies endpoint and
as a flag on forecasts built on top of an anomalous month.
"""
import numpy as np
from sqlalchemy.orm import Session
from app import models

DEFAULT_Z_THRESHOLD = 2.0
MIN_POINTS_REQUIRED = 4  # need a meaningful distribution before flagging anything


def detect_price_anomalies(
    commodity_id: int,
    db: Session,
    z_threshold: float = DEFAULT_Z_THRESHOLD,
) -> dict | None:
    rows = (
        db.query(models.NBSHistoricalPrice)
        .filter(
            models.NBSHistoricalPrice.commodity_id == commodity_id,
            models.NBSHistoricalPrice.mom_pct.isnot(None),
        )
        .order_by(models.NBSHistoricalPrice.date)
        .all()
    )

    if len(rows) < MIN_POINTS_REQUIRED:
        return None

    values = np.array([r.mom_pct for r in rows], dtype=float)
    mean, std = float(values.mean()), float(values.std())

    anomalies = []
    latest_is_anomaly = False

    if std > 0:
        for i, (r, v) in enumerate(zip(rows, values)):
            z = (v - mean) / std
            if abs(z) > z_threshold:
                anomalies.append({
                    "date": r.date,
                    "mom_pct": round(float(v), 2),
                    "z_score": round(float(z), 2),
                    "direction": "spike" if v > 0 else "drop",
                })
                if i == len(rows) - 1:
                    latest_is_anomaly = True

    return {
        "mean_mom_pct": round(mean, 2),
        "std_mom_pct": round(std, 2),
        "threshold_z": z_threshold,
        "anomalies": anomalies,
        "latest_month_is_anomaly": latest_is_anomaly,
    }


def is_latest_month_anomalous(commodity_id: int, db: Session) -> bool:
    """Whether the latest month is flagged, without building the full list."""
    result = detect_price_anomalies(commodity_id, db)
    return bool(result and result["latest_month_is_anomaly"])
