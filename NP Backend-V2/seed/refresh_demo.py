"""Replaces the simulated demo submissions with freshly dated ones.

Only the last 30 days of submissions are counted, so demo data needs
refreshing before a demo:

    python -m seed.refresh_demo

Only rows with is_demo = TRUE are deleted.
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import SessionLocal
from app import models
from seed.seeder import seed_demo_submissions


def main():
    db = SessionLocal()
    try:
        name_to_id = {c.name: c.id for c in db.query(models.Commodity).all()}
        market_map = {(m.name, m.city): m.id for m in db.query(models.Market).all()}
        if not name_to_id or not market_map:
            print("No commodities/markets found - run `python -m seed.seeder` first.")
            return
        seed_demo_submissions(db, name_to_id, market_map)
    finally:
        db.close()


if __name__ == "__main__":
    main()
