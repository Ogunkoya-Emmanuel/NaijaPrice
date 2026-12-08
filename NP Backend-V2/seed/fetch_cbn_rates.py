"""
Download the official NFEM (USD/NGN) exchange rates from the Central Bank of
Nigeria and rebuild both exchange-rate CSVs in ./data/.

    python -m seed.fetch_cbn_rates          # rewrite the CSVs
    python -m seed.seeder                   # then load them into the database

Source: the JSON feed behind https://www.cbn.gov.ng/rates/ExchRateByCurrency.html
(https://www.cbn.gov.ng/api/GetAllNFEM_Rates). It returns every trading day
since 2 Dec 2024. CBN's feed sometimes lists the same day twice; duplicates
are dropped so they don't skew the monthly averages.

Run this from your own computer - some cloud/server networks can't reach cbn.gov.ng.
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx
import pandas as pd
from app.config import get_settings

CBN_URL = "https://www.cbn.gov.ng/api/GetAllNFEM_Rates"
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def fetch_raw() -> list[dict]:
    headers = {"User-Agent": "Mozilla/5.0 (NaijaPrice data refresh)", "Accept": "application/json"}
    r = httpx.get(CBN_URL, headers=headers, timeout=60, follow_redirects=True)
    r.raise_for_status()
    data = r.json()
    return data if isinstance(data, list) else data.get("data", [])


def build_daily(raw: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(raw)
    df["date"] = pd.to_datetime(df["ratedate"], format="%B-%d-%Y")
    num = lambda col: pd.to_numeric(df[col], errors="coerce")
    daily = pd.DataFrame({
        "date": df["date"].dt.strftime("%Y-%m-%d"),
        "year": df["date"].dt.year,
        "month": df["date"].dt.month,
        "month_name": df["date"].dt.month.map(lambda m: MONTHS[m - 1]),
        "closing_rate": num("closingrate"),
        "highest_rate": num("highestrate"),
        "lowest_rate": num("lowestrate"),
        "weighted_avg_rate": num("weightedAvgRate"),
        "simple_avg_rate": num("simpleAvgRate"),
        "total_deals": num("noOfDeals").fillna(0).astype(int),
    })
    daily = daily.drop_duplicates(subset="date", keep="first").sort_values("date").reset_index(drop=True)
    return daily


def build_monthly(daily: pd.DataFrame) -> pd.DataFrame:
    d = daily.copy()
    d["ym"] = d["date"].str[:7]
    rows = []
    for ym, g in d.groupby("ym"):
        g = g.sort_values("date")
        y, m = map(int, ym.split("-"))
        rows.append({
            "date": f"{ym}-01", "year": y, "month": m, "month_name": MONTHS[m - 1],
            "avg_closing_rate": round(g["closing_rate"].mean(), 2),
            "avg_weighted_rate": round(g["weighted_avg_rate"].mean(), 4),
            "month_end_close": g["closing_rate"].iloc[-1],
            "month_open_close": g["closing_rate"].iloc[0],
            "rate_high": g["highest_rate"].max(),
            "rate_low": g["lowest_rate"].min(),
            "trading_days": len(g),
        })
    return pd.DataFrame(rows)


def main():
    data_dir = get_settings().data_dir
    raw = fetch_raw()
    daily = build_daily(raw)
    monthly = build_monthly(daily)
    daily.to_csv(os.path.join(data_dir, "nfem_exchange_rates_daily_cleaned.csv"), index=False)
    monthly.to_csv(os.path.join(data_dir, "nfem_exchange_rates_monthly_cleaned.csv"), index=False)
    last = monthly.iloc[-1]
    print(f"Saved {len(daily)} trading days ({daily['date'].min()} to {daily['date'].max()}), "
          f"{len(monthly)} months. Latest month {last['date'][:7]} has {last['trading_days']} trading days"
          f"{' (month not finished yet)' if last['trading_days'] < 18 else ''}.")


if __name__ == "__main__":
    main()
