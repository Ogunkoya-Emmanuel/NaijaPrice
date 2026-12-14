# Data sources

Where every file in this folder comes from, how far it goes, and how to update it.
Last updated: **8 December 2026**.

| File | What it is | Source | Covers | Used by |
|---|---|---|---|---|
| `nbs_food_prices_cleaned.csv` | National average retail price of 42 food items, monthly, with highest/lowest state | NBS **Selected Food Price Watch** — https://microdata.nigerianstat.gov.ng/index.php/catalog/162 | Jan 2025 – **May 2026** | Seeder → trends, forecasts, budget fallback, demo prices, ML training |
| `wb_rtfp_backfill_pre2025.csv` | Long price history (monthly) for the 9 items that match NBS products | World Bank **Real Time Food Prices (RTFP)**, Nigeria — https://microdata.worldbank.org/index.php/catalog/4503 (built from WFP/FAO market prices + ML gap-filling, so some months are estimates) | Jan 2007 – Dec 2024 | Seeder (history) and ML training |
| `pms_fuel_national_monthly_cleaned.csv` | National average petrol (PMS) pump price, monthly | NBS **Premium Motor Spirit Price Watch** — https://microdata.nigerianstat.gov.ng/index.php/catalog/157 | Nov 2024 – **May 2026** | Forecast "fuel cost" signal, ML training |
| `pms_fuel_state_level_cleaned.csv` | Same, per state | Same NBS report | Nov 2024 – Apr 2026 | **Not used by the app** (kept for future state-level features) |
| `nfem_exchange_rates_daily_cleaned.csv` | Official USD/NGN rate (NFEM), every trading day | **Central Bank of Nigeria** — https://www.cbn.gov.ng/rates/ExchRateByCurrency.html (JSON feed: `/api/GetAllNFEM_Rates`) | 2 Dec 2024 – **7 Dec 2026** | Source for the monthly file (not loaded directly) |
| `nfem_exchange_rates_monthly_cleaned.csv` | Monthly averages built from the daily file | Calculated from the CBN daily data | Dec 2024 – **Dec 2026** (December has 5 trading days so far) | Forecast "exchange rate" signal for imported items, ML training |
| `nbs_food_inflation_monthly.csv` | Month-on-month (and year-on-year) **food inflation** | NBS monthly **CPI report**, as reported in NBS releases (e.g. June 2026: +3.75%, July: +5.56%, Aug: +1.02%, Sep: −1.55%, Oct: −0.75%) | May – **Oct 2026** | Estimating today's prices (nowcast) and adjusting demo prices |
| `harvest_season_calendar.csv` | Harvest and lean months for each item | Compiled for this project (agronomic calendars); blank harvest months = imported item | All 12 months | Forecast harvest/lean adjustment, imported vs local |

## What changed on 8 Dec 2026

- **Exchange rates:** added 6 Jul – 7 Dec 2026 from CBN (every row checked against CBN's own totals). July 2026 was only 3 days in the old file and is now the full month. The old daily file had 6 days listed twice (CBN's feed repeats some days), which slightly skewed Feb, May and Jun 2025 monthly averages; duplicates removed and those months recalculated.
- **Fuel:** added May 2026 national average = ₦1,596.25 (NBS PMS Price Watch, May 2026, released 24 Jun 2026). State-level May figures were not added (that file isn't used).
- **Food prices:** no change. **May 2026 is the latest Selected Food Price Watch NBS has published**, and it's already here.

## What changed later on 8 Dec 2026

- **Food inflation (new file):** NBS's CPI report comes out much sooner than the item-level Food Price Watch, so it's used to estimate today's price: last official price × each month's food-inflation change since then. May→Oct 2026 adds up to about +8.1%.

## How to update

1. **Food prices / fuel (NBS):** download the latest month's ZIP from the two NBS links above. Each ZIP has an Excel table. Add the new month as new rows in the matching CSV (same columns), then run `python -m seed.seeder`.
2. **Exchange rates (CBN):** run `python -m seed.fetch_cbn_rates` from your own computer. It downloads the whole CBN feed and rebuilds both exchange-rate CSVs. Then run `python -m seed.seeder`.
3. **Food inflation (NBS CPI):** each month NBS publishes its CPI report (around the 15th). Add one row to `nbs_food_inflation_monthly.csv` with the month-on-month food inflation figure.
4. The seeder is safe to re-run: it adds new months and updates existing ones.
5. If new food months were added, retrain the model: `python -m app.ml.build_features` then `python -m app.ml.train_model`.

## Important caveats

- **Demo crowd prices are simulated.** The seeder creates fake "submissions" (the NBS national average ±15%) so the market comparison, map and budget planner have something to show. They're flagged `is_demo = TRUE` in the database. Run `python -m seed.refresh_demo` before a presentation, because the app only counts the last 30 days.
- NBS food prices are **national averages**, not prices at a specific market.
- World Bank RTFP values before 2025 are partly **model estimates**, not direct survey prices.
