"""
Test setup. Runs against a REAL Postgres database (the app uses Postgres-only
features), which it WIPES and rebuilds - so it refuses to run unless the
database name contains "test".

    # once: create an empty database, e.g.  createdb naijaprice_test
    set TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/naijaprice_test   (Windows: set / PowerShell: $env:)
    pytest -q
"""
import os
import sys
from datetime import datetime, timedelta

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

TEST_DB = os.environ.get("TEST_DATABASE_URL")
if not TEST_DB:
    pytest.exit("Set TEST_DATABASE_URL to an empty Postgres database whose name contains 'test'.", returncode=2)
from sqlalchemy.engine import make_url  # noqa: E402
if "test" not in (make_url(TEST_DB).database or "").lower():
    pytest.exit("Refusing to run: TEST_DATABASE_URL's database name must contain 'test' (the tests wipe it).", returncode=2)

# Must be set BEFORE any app module is imported (settings are read at import time)
os.environ["DATABASE_URL"] = TEST_DB
os.environ["SUBMITTER_SALT"] = "pytest-salt"
os.environ["ANTHROPIC_API_KEY"] = ""     # never call the real AI API in tests
os.environ["TRUSTED_PROXY_COUNT"] = "1"
os.environ["DATA_DIR"] = os.path.join(ROOT, "data")


@pytest.fixture(scope="session")
def db_setup():
    """Fresh schema via the real migrations (so migrations are tested too) + reference data."""
    from alembic.config import Config
    from alembic import command
    from sqlalchemy import text
    from app.database import engine

    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))

    cfg = Config(os.path.join(ROOT, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(ROOT, "alembic"))
    command.upgrade(cfg, "head")

    from seed import seeder
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        name_to_id = seeder.seed_commodities(db)
        market_map = seeder.seed_markets(db)
        seeder.seed_nbs_prices(db, name_to_id)
        seeder.seed_wb_backfill(db, name_to_id)
        seeder.seed_pms_prices(db)
        seeder.seed_exchange_rates(db)
        seeder.seed_harvest_calendar(db, name_to_id)
        seeder.seed_food_inflation(db)
    finally:
        db.close()
    return {"commodities": name_to_id, "markets": market_map, "alembic_cfg": cfg}


@pytest.fixture()
def db(db_setup):
    from app.database import SessionLocal
    from sqlalchemy import text
    s = SessionLocal()
    # every test starts with no submissions and no cached forecasts
    s.execute(text("TRUNCATE price_submissions, forecasts_cache RESTART IDENTITY"))
    s.commit()
    from app.services.dashboard import clear_dashboard_cache
    clear_dashboard_cache()  # the dashboard keeps results in memory between requests
    yield s
    s.close()


@pytest.fixture()
def client(db):
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)


@pytest.fixture()
def ids(db_setup):
    c, m = db_setup["commodities"], db_setup["markets"]
    return {
        "beans": c["Beans Brown"],
        "rice_imported": c["Rice Long-Grain Imported"],
        "wheat": c["Wheat Flour 2kg"],
        "mile12": m[("Mile 12 Market", "Lagos")],
        "oshodi": m[("Oshodi Market", "Lagos")],
        "lagos_markets": [v for (n, city), v in m.items() if city == "Lagos"],
    }


@pytest.fixture()
def add_report(db):
    """Insert a submission directly (bypassing the API checks) - for building test scenarios."""
    from app import models

    def _add(commodity_id, market_id, price, person, *, days_ago=0.0, demo=False, flagged=False):
        db.add(models.PriceSubmission(
            commodity_id=commodity_id, market_id=market_id, price_ngn=price,
            submitter_hash=person, is_demo=demo, is_flagged=flagged,
            submitted_at=datetime.utcnow() - timedelta(days=days_ago),
        ))
        db.commit()
    return _add


@pytest.fixture()
def submit(client):
    """Submit through the real API as a given device (and network)."""
    def _submit(commodity_id, market_id, price, device, ip="10.0.0.1"):
        return client.post(
            "/prices/submit",
            json={"commodity_id": commodity_id, "market_id": market_id, "price_ngn": price},
            headers={"X-Device-Id": device, "X-Forwarded-For": ip},
        )
    return _submit
