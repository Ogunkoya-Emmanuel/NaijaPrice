"""
Replace the simulated demo price submissions with freshly dated ones.

Why: the site only counts submissions from the last 30 days, and the demo
rows are dated within 14 days of when they were seeded. About a month after
seeding, the market comparison, map prices and budget planner go empty.
Run this before any demo or presentation:

    python -m seed.refresh_demo

Only rows with is_demo = TRUE are deleted; real user submissions are kept.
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
