"""Forecasts, today's-price estimates (nowcast) and core endpoints."""
import pandas as pd
import os


def test_every_commodity_gets_a_forecast(client):
    for c in client.get("/commodities/").json():
        r = client.get(f"/forecast/{c['id']}")
        assert r.status_code == 200, c["name"]
        assert r.json()["data_as_of"]


def test_imported_items_get_an_exchange_rate_effect(client, ids):
    # "nan" harvest months must not make imported items look local
    for cid in (ids["rice_imported"], ids["wheat"]):
        comps = client.get(f"/forecast/{cid}").json()["components"]
        assert comps["fx_adjustment"] != 0


def test_ml_items_use_the_model_with_year_by_year_history(client, ids):
    f = client.get(f"/forecast/{ids['rice_imported']}").json()
    assert f["model_used"] == "ml"
    assert len(f["yoy_breakdown"]) > 5 and "month_pct_change" in f["yoy_breakdown"][0]


def test_nowcast_grows_official_price_by_food_inflation(client, ids, db_setup):
    n = client.get(f"/prices/nowcast/{ids['beans']}").json()
    infl = pd.read_csv(os.path.join(os.environ["DATA_DIR"], "nbs_food_inflation_monthly.csv"))
    factor = 1.0
    for m in infl[infl["date"] > "2026-05-01"]["food_mom_pct"]:
        factor *= 1 + m / 100
    assert n["method"] == "food_inflation"
    assert abs(n["price"] - n["official_price"] * factor) < 0.05
    assert n["as_of"] == "October 2026" and n["official_month"] == "May 2026"


def test_nowcast_prefers_real_crowd_reports_and_ignores_demo(client, add_report, ids):
    for i in range(6):
        add_report(ids["beans"], ids["lagos_markets"][i % 6], 1500, f"demo{i}", demo=True)
    assert client.get(f"/prices/nowcast/{ids['beans']}").json()["method"] == "food_inflation"
    for i in range(5):
        add_report(ids["beans"], ids["lagos_markets"][i % 6], 1500, f"shopper{i}")
    # add_report bypasses the API, so clear the crowd cache manually
    from app.services.response_cache import clear_group
    clear_group("crowd")
    n = client.get(f"/prices/nowcast/{ids['beans']}").json()
    assert n["method"] == "crowd" and n["price"] == 1500 and n["people"] == 5


def test_dashboard_batch_has_all_items_with_estimates(client):
    rows = client.get("/forecast/batch/all").json()
    assert len(rows) == 42
    assert all(r["nowcast_price"] for r in rows) and all(r["category"] for r in rows)


def test_trends_mark_estimated_history(client, ids):
    sources = {p["source"] for p in client.get(f"/prices/trends/{ids['beans']}").json()["data_points"]}
    assert sources == {"NBS", "WB_RTFP"}


def test_model_performance_uses_fair_metrics(client):
    perf = client.get("/forecast/meta/model-performance").json()
    assert perf["deep_history_9"]["model_direction_accuracy_pct"] > perf["deep_history_9"]["baseline_direction_accuracy_pct"]
    assert "direction" in perf["summary"]


def test_migrations_match_models(db_setup):
    from alembic import command
    command.check(db_setup["alembic_cfg"])  # raises if models and migrations disagree


def test_responses_are_compressed(client, ids):
    r = client.get(f"/prices/trends/{ids['beans']}", headers={"Accept-Encoding": "gzip"})
    assert r.headers.get("content-encoding") == "gzip"


def test_dashboard_uses_a_handful_of_queries_and_then_memory(client):
    # The dashboard must stay within a small, fixed number of queries.
    from sqlalchemy import event
    from app.database import engine
    count = {"n": 0}

    def on_query(*_a, **_k):
        count["n"] += 1

    event.listen(engine, "before_cursor_execute", on_query)
    try:
        assert len(client.get("/forecast/batch/all").json()) == 42
        first = count["n"]
        count["n"] = 0
        client.get("/forecast/batch/all")
        second = count["n"]
    finally:
        event.remove(engine, "before_cursor_execute", on_query)
    assert first <= 12, f"dashboard ran {first} queries"
    assert second == 0, "second visit should come from memory"


def test_dashboard_matches_single_item_calculations(client, db):
    from app.services.ml_forecast_engine import compute_forecast
    from app.services.nowcast import compute_nowcast
    for row in client.get("/forecast/batch/all").json():
        one = compute_forecast(row["commodity_id"], db)
        assert one["forecast_pct"] == row["forecast_pct"] and one["confidence"] == row["confidence"]
        nc = compute_nowcast(row["commodity_id"], db)
        assert (nc["price"] if nc else None) == row["nowcast_price"]
