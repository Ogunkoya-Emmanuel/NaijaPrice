# NaijaPrice

AI-powered food price intelligence for Nigerian markets — crowd-sourced, market-level
prices cross-checked against official NBS data, with month-ahead forecasts explained
in plain language.

Built for Nigeria's Next AI Talent Competition (Tobams Group × Access Bank).

---

## What it does

NaijaPrice closes the gap between two things that exist separately but never
together: real prices at real markets (which nobody publishes), and historical price
patterns (which NBS publishes, but only monthly and only nationally). It combines
both, plus AI, to answer two questions shoppers actually have — *"what does this
actually cost near me right now?"* and *"should I buy now or wait?"*

**Live scope:** 42 commodities · 25 markets · 8 cities (Lagos, Abuja, Ibadan, Kano,
Port Harcourt, Enugu, Benin City, Kaduna)

**Data freshness (8 Dec 2026):** NBS food prices to May 2026 (the latest NBS has
published), NBS petrol prices to May 2026, CBN exchange rates to 7 Dec 2026.
See `NP Backend-V2/data/DATA_SOURCES.md` for every source and how to update it.

### Features

- **Price submission & fake-price protection** — anonymous submissions, verified only
  once **3 different people** report a market/commodity in 30 days (each device gets one
  vote; its latest report counts). Prices far from the city's normal price are set
  aside, outliers are removed with the median absolute deviation (MAD), and there are
  per-device / per-network speed limits. `tools/attack_test.py` demonstrates each attack
  being blocked.
- **Market Explorer** — list and interactive map views (Leaflet, keyless Esri dark
  tiles) of all markets, with an optional live price overlay per commodity.
- **Price forecasting** — a trained LightGBM model for 9 commodities with deep
  (2007–2026) history, a transparent rule-based engine for the other 33. Every
  forecast names its dominant driver (seasonal demand, harvest/lean season, fuel
  cost, or exchange rate) and comes with a plain-language AI explanation.
- **Anomaly detection** — statistical (z-score) flagging of unusual month-over-month
  price swings, surfaced on the Trends page and as a caution flag on forecasts.
- **Budget Planner** — give it a budget and a shopping list, get back the cheapest
  way to buy it all, market by market.
- **Estimated price today (nowcast)** — NBS item prices lag months behind, so the
  last official price is adjusted by NBS's monthly food inflation (or replaced by real
  crowd reports once 5+ people have reported). Always labelled as an estimate.
- **Contributor trust scores** — new devices count 0.6, rising to 1.0 with a clean
  history; a market needs 3 different people *and* enough total trust to be verified.
- **Price watchlist** — set a target price on any item; the dashboard shows when a
  market in your city hits it. Saved on the device, no account needed.
- **Cheapest market near me** — ranks markets within 30 km by price using the phone's
  location (which never leaves the device).
- **Dashboard search and category filters**, a **saved shopping list**, **demo-data
  labels**, and charts that separate official prices, World Bank estimates, today's
  estimate and the crowd price.
- **Installable app (PWA) with offline mode** — add to home screen; the last prices you
  viewed still show without a connection. API responses are gzip-compressed to save data.
- **Model performance page** — public, honest backtest numbers: how often the forecast
  called the direction (up / down / stable) right, and its average miss, vs. a simple
  baseline. On the 9 deep-history items the model is right 56% of the time vs 49%.

---

## Tech stack

| Layer | Stack |
|---|---|
| Backend | FastAPI, SQLAlchemy, PostgreSQL, Alembic |
| Forecasting | LightGBM / scikit-learn (trained model) + rule-based engine |
| AI explanations | Claude (Anthropic API), with template fallback |
| Frontend | React, TypeScript, Vite, TanStack Router, Tailwind v4 |
| Charts / Map | Recharts, react-leaflet (Esri Dark Gray Canvas tiles — no API key) |
| Database hosting | Neon (Postgres) |
| Backend hosting | Render |

---

## Project structure

```
NP Backend-V2/
├── app/
│   ├── main.py              # FastAPI app, router registration, CORS
│   ├── config.py            # Settings (reads .env)
│   ├── database.py          # Engine, session, declarative Base
│   ├── models.py            # All SQLAlchemy models
│   ├── schemas.py           # Pydantic request/response schemas
│   ├── routers/              # commodities, markets, prices, forecast, budget, map
│   ├── services/             # trust_score, spam_detection, anomaly_detection,
│   │                         #   ai_explainer, budget_optimizer, map_data,
│   │                         #   forecast_engine, ml_forecast_engine, forecast_common,
│   │                         #   forecast_cache
│   └── ml/                   # forecast_model.joblib, model_performance.json
├── alembic/                  # Migration environment and versions/
├── seed/
│   ├── seeder.py             # Runs migrations, loads/updates all data, demo submissions
│   ├── refresh_demo.py       # Re-dates the simulated demo submissions
│   └── fetch_cbn_rates.py    # Downloads latest CBN exchange rates into data/
├── data/                     # Source CSVs + DATA_SOURCES.md
├── requirements.txt
├── alembic.ini
└── .env.example

NP Frontend-V2/
├── src/
│   ├── main.tsx / router.tsx
│   ├── lib/                  # api.ts (backend client), utils.ts, city-context.tsx
│   ├── components/           # Layout, ui, Skeleton, MarketMap
│   └── pages/                 # Dashboard, CommodityDetail, Markets, Trends,
│                               #   SubmitPrice, BudgetPlanner, ModelPerformance
├── public/                   # favicon/logo
├── package.json
└── .env.example
```

---

## Getting started — Backend

```bash
cd "NP Backend-V2"
python -m venv venv
# Windows: venv\Scripts\Activate.ps1   |   macOS/Linux: source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# edit .env — see Environment Variables below

python -m seed.seeder       # applies migrations, then loads commodities, markets, history and demo data

uvicorn app.main:app --reload
```

API docs available at `http://localhost:8000/docs` once running.

## Getting started — Frontend

```bash
cd "NP Frontend-V2"
npm install

cp .env.example .env
# set VITE_API_URL=http://localhost:8000

npm run dev
```

---

## Environment variables

**Backend (`.env`)**

| Variable | Required | Notes |
|---|---|---|
| `DATABASE_URL` | yes | Postgres connection string (Neon in production) |
| `ANTHROPIC_API_KEY` | no | Claude API key — powers AI-written forecast explanations (cached once per item per day); falls back to template explanations if unset or the call fails |
| `CLAUDE_MODEL` | no | Claude model for explanations. Default `claude-haiku-5-5` (fastest, cheapest) |
| `APP_ENV` | no | `development` or `production` |
| `SUBMITTER_SALT` | **yes in production** | Secret for hashing anonymous device IDs/IPs. Long random string; never change it once live (it would reset everyone's identity) |
| `TRUSTED_PROXY_COUNT` | no | Reverse proxies in front of the API (Render = 1, local = 0 or 1). Used to read the real client IP |
| `CITY_PRICE_BAND_PCT` / `NATIONAL_PRICE_BAND_PCT` | no | How far (%) a price may be from the city's normal price (default 40) or the national average (default 60) before it's set aside |
| `MAX_SUBMISSIONS_PER_DEVICE_HOUR` / `MAX_SUBMISSIONS_PER_IP_HOUR` | no | Speed limits (defaults 20 and 60) |
| `DATA_DIR` | no | Defaults to `./data` — where seeder CSVs live |

**Frontend (`.env`)**

| Variable | Required | Notes |
|---|---|---|
| `VITE_API_URL` | yes | Backend base URL — `http://localhost:8000` locally, your Render URL in production |

---

## Running the tests

The tests use a **separate, empty Postgres database** (they wipe it), and refuse to run
unless its name contains `test`, so they can't touch your real data.

```bash
pip install -r requirements-dev.txt
createdb naijaprice_test            # or create it in pgAdmin
# PowerShell:  $env:TEST_DATABASE_URL="postgresql://user:pass@localhost:5432/naijaprice_test"
# macOS/Linux: export TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/naijaprice_test
pytest -q
```

They cover the price statistics (MAD, trust-weighted median), every fake-price
attack, forecasts for all 42 items, the nowcast maths, and that the migrations match
the models.

---

## Database & migrations

Schema changes go through Alembic — `Base.metadata.create_all()` is **not** used at
runtime, so a model change with no migration will not reach the database.

```bash
# after changing app/models.py
alembic revision --autogenerate -m "describe the change"
# review the generated file in alembic/versions/ before applying
alembic upgrade head
```

Commit the generated migration file alongside the model change. Migrations are
applied automatically on deploy (see below) — never by hand against production.

---

## API overview

| Router | Prefix | Covers |
|---|---|---|
| Commodities | `/commodities` | List/get commodities |
| Markets | `/markets` | List markets, optionally by city |
| Prices | `/prices` | Submit, compare, trends, latest, anomalies |
| Forecast | `/forecast` | Per-commodity and batch forecasts, model performance |
| Budget | `/budget` | Budget shopping optimizer |
| Map | `/map` | Market pins, optionally with a commodity price overlay |

Full interactive schema at `/docs` (Swagger) or `/redoc`.

---

## Keeping data fresh

```bash
python -m seed.fetch_cbn_rates   # latest exchange rates from CBN (run on your own computer)
# add new NBS food / petrol months to the CSVs (see data/DATA_SOURCES.md)
python -m seed.seeder            # loads new months and updates changed ones
python -m seed.refresh_demo      # before any demo: re-dates the simulated crowd prices
```

**About the demo prices:** the crowd-sourced prices seeded for the market comparison,
map and budget planner are **simulated** (NBS national average ±15%, flagged
`is_demo` in the database), so the app has something to show before real users
submit prices. The app only counts the last 30 days of submissions, so refresh them
before presenting.

---

## Deployment

- **Database:** Neon (Postgres).
- **Backend:** Render. The `Procfile` start command runs migrations before the server boots:
  ```
  alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT
  ```
- **Frontend:** built as a static bundle (`npm run build`) and can be hosted
  anywhere that serves static files, pointed at the Render backend URL via
  `VITE_API_URL`.

---



