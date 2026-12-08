from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.services.ml_forecast_engine import compute_forecast, ML_ELIGIBLE_COMMODITIES
from app.services.ai_explainer import get_forecast_explanation, determine_dominant_driver
from app.services.anomaly_detection import is_latest_month_anomalous
from app.services.dashboard import get_dashboard
from app.services.forecast_cache import get_cached_explanation, save_forecast_with_explanation
import json, os

router = APIRouter(prefix="/forecast", tags=["Forecast"])


@router.get("/{commodity_id}", response_model=schemas.ForecastDetailOut)
def get_forecast(commodity_id: int, db: Session = Depends(get_db)):
    commodity = db.query(models.Commodity).filter(
        models.Commodity.id == commodity_id
    ).first()
    if not commodity:
        raise HTTPException(status_code=404, detail="Commodity not found")

    result = compute_forecast(commodity_id, db)
    if not result:
        raise HTTPException(
            status_code=422,
            detail="Not enough historical data to generate a forecast for this commodity."
        )

    dominant_driver = determine_dominant_driver(
        result["components"], result["is_harvest_month"], result["is_lean_month"]
    )

    # The numbers are cheap to recompute; the AI explanation is not (network
    # call + API quota), so it's cached once per commodity per day.
    explanation = get_cached_explanation(commodity_id, db)
    if explanation is None:
        explanation = get_forecast_explanation(
            commodity       = commodity.name,
            current_price   = result["current_price"],
            forecast_pct    = result["forecast_pct"],
            direction       = result["direction"],
            confidence      = result["confidence"],
            buying_advice   = result["buying_advice"],
            is_harvest      = result["is_harvest_month"],
            is_lean         = result["is_lean_month"],
            fuel_trend      = result["fuel_trend"],
            fx_trend        = result["fx_trend"],
            dominant_driver = dominant_driver,
        )
        save_forecast_with_explanation(commodity_id, result, explanation, db)

    return schemas.ForecastDetailOut(
        commodity        = commodity.name,
        current_price    = result["current_price"],
        target_month     = result["target_month"],
        data_as_of       = result.get("data_as_of"),
        forecast_pct     = result["forecast_pct"],
        direction        = result["direction"],
        confidence       = result["confidence"],
        buying_advice    = result["buying_advice"],
        ai_explanation   = explanation,
        dominant_driver  = dominant_driver,
        components       = schemas.ForecastComponentsOut(**result["components"]),
        is_harvest_month = result["is_harvest_month"],
        is_lean_month    = result["is_lean_month"],
        data_points_used = result["data_points_used"],
        yoy_breakdown    = result["yoy_breakdown"],
        model_used       = result.get("model_used", "rule_based"),
        recent_anomaly   = is_latest_month_anomalous(commodity_id, db),
    )


@router.get("/meta/model-performance")
def get_model_performance(db: Session = Depends(get_db)):
    """
    Backtested accuracy for the trained forecasting model vs. a seasonal-naive
    baseline, broken out by data-history depth. See app/ml/train_model.py for
    how these numbers were produced (rolling time-based validation, never
    trained on the future relative to what it predicts).
    """
    path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ml", "model_performance.json"
    )
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Model performance data not available.")
    with open(path) as f:
        perf = json.load(f)

    deep = perf.get("deep_history_9", {})
    shallow = perf.get("shallow_history_33", {})
    total = db.query(models.Commodity).count() or 42
    n_ml = len(ML_ELIGIBLE_COMMODITIES)

    perf["summary"] = (
        f"On the {n_ml} commodities with deep (2007-2026) price history, the trained model "
        f"called the direction of next month's price (up / down / stable) correctly "
        f"{deep.get('model_direction_accuracy_pct')}% of the time, versus "
        f"{deep.get('baseline_direction_accuracy_pct')}% for the seasonal-naive baseline, "
        f"and its average miss was {deep.get('model_mae')} percentage points versus "
        f"{deep.get('baseline_mae')}. So those {n_ml} are routed to the model. On the other "
        f"{total - n_ml} commodities, which only have ~18 months of history, the simple "
        f"rule-based approach did better (direction {shallow.get('baseline_direction_accuracy_pct')}% "
        f"vs {shallow.get('model_direction_accuracy_pct')}%), so they stay rule-based. "
        f"See model_used on each forecast for which path was taken."
    )
    perf["ml_eligible_commodity_count"] = n_ml
    perf["rule_based_commodity_count"] = total - n_ml
    return perf


@router.get("/batch/all")
def get_all_forecasts(
    limit: int = Query(42, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Forecasts + today's estimates for every commodity. Powers the dashboard.

    Built in ~9 database queries and kept in memory for 10 minutes
    (app/services/dashboard.py), so most visits don't touch the database.
    """
    return get_dashboard(db)[:limit]
