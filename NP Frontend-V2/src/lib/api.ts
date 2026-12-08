import { getDeviceId } from "./device";

export const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) {
        msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {}
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export interface Commodity {
  id: number;
  name: string;
  category?: string;
  unit?: string;
}

export interface Market {
  id: number;
  name: string;
  city: string;
  state?: string;
  zone?: string;
}

export interface ForecastComponents {
  seasonal_signal?: number;
  harvest_adjustment?: number;
  fuel_adjustment?: number;
  fx_adjustment?: number;
}

export interface Forecast {
  commodity_id: number;
  commodity_name: string;
  current_price?: number;
  forecast_pct?: number;
  direction?: "up" | "down" | "stable";
  confidence?: number;
  advice?: "buy_now" | "wait" | "stable";
  explanation?: string;
  target_month?: string;
  /** Month of the latest official NBS food price the forecast is built on, e.g. "May 2026" */
  data_as_of?: string;
  components?: ForecastComponents;
  yoy_breakdown?: Array<{ year: number; month_pct_change: number | null }>;
  last_updated?: string;
  dominant_driver?: string;
  recent_anomaly?: boolean;
  model_used?: string;
  /** Dashboard batch only */
  category?: string;
  unit?: string;
  nowcast_price?: number | null;
  nowcast_as_of?: string | null;
  nowcast_method?: "crowd" | "food_inflation" | null;
}

/** Estimate of today's price (official price adjusted by food inflation, or crowd median) */
export interface Nowcast {
  commodity: string;
  price: number;
  as_of: string;
  as_of_date: string;
  method: "crowd" | "food_inflation";
  people: number;
  official_price: number;
  official_month: string;
  change_since_official_pct: number;
  explanation: string;
}

export interface TrendPoint {
  date: string;
  price_ngn: number;
  mom_pct?: number;
  /** "NBS" = official survey, "WB_RTFP" = World Bank estimate (pre-2025) */
  source?: string;
}

export interface Trend {
  commodity_id: number;
  points: TrendPoint[];
  price_change_3m?: number;
  price_change_12m?: number;
}

export interface CompareRow {
  market_id: number;
  market_name: string;
  city: string;
  median_price: number;
  submission_count: number;
  /** Different people counted after removing outliers (one vote per person) */
  contributor_count?: number;
  outliers_removed?: number;
  trust_total?: number;
  /** 0-1: share of the counted reports that are simulated demo data */
  demo_share?: number;
  is_verified: boolean;
}

// ── Anomaly detection ──────────────────────────────────────────────────────
export interface AnomalyPoint {
  date: string;
  mom_pct: number;
  z_score: number;
  direction: "spike" | "drop";
}

export interface AnomalyResponse {
  commodity: string;
  mean_mom_pct: number;
  std_mom_pct: number;
  threshold_z: number;
  anomalies: AnomalyPoint[];
  latest_month_is_anomaly: boolean;
}

// ── Map view ───────────────────────────────────────────────────────────────
export interface MapMarket {
  market_id: number;
  name: string;
  city: string;
  state: string;
  zone?: string;
  latitude?: number;
  longitude?: number;
  median_price?: number | null;
  submission_count: number;
  contributor_count?: number;
  demo_share?: number;
  is_verified: boolean;
}

export interface MapResponse {
  commodity?: string | null;
  markets: MapMarket[];
}

// ── Budget shopping assistant ────────────────────────────────────────────────
export interface BudgetItemInput {
  commodity_id: number;
  quantity: number;
}

export interface BudgetItemResult {
  commodity_id: number;
  commodity: string;
  quantity: number;
  recommended_market: string;
  market_id: number | null;
  unit_price: number;
  subtotal: number;
  price_source: string;
}

export interface BudgetResult {
  budget_ngn: number;
  city: string;
  items: BudgetItemResult[];
  estimated_total: number;
  within_budget: boolean;
  amount_over_or_under: number;
  single_market_alternative?: string | null;
  single_market_total?: number | null;
  savings_tip?: string | null;
  unavailable_items: string[];
}

// ── Model performance ──────────────────────────────────────────────────────
export interface ModelPerformanceBucket {
  n_test_points: number;
  model_mae: number;
  model_mape_pct: number;
  baseline_mae: number;
  baseline_mape_pct: number;
  model_direction_accuracy_pct?: number;
  baseline_direction_accuracy_pct?: number;
  improvement_vs_baseline_pct?: number;
}

export interface ModelPerformance {
  overall: ModelPerformanceBucket;
  deep_history_9: ModelPerformanceBucket;
  shallow_history_33: ModelPerformanceBucket;
  summary: string;
  per_commodity_direction_accuracy?: Record<string, number>;
  ml_eligible_commodity_count: number;
  rule_based_commodity_count: number;
}

export interface PriceSubmissionResult {
  id: number;
  commodity_id: number;
  market_id: number;
  price_ngn: number;
  quantity_unit?: string;
  submitted_at: string;
  is_flagged: boolean;
  flag_reason?: string | null;
  /** The "normal" price the submission was compared with */
  reference_price?: number | null;
  /** True if this replaced the same person's earlier report for this item and market */
  replaced_previous?: boolean;
}

// ── Request cache ───────────────────────────────────────────────────────────
// In-memory for the session, optionally persisted to localStorage.
// Concurrent requests for the same key share one fetch.
type Entry = { at: number; promise: Promise<any> };
const memory = new Map<string, Entry>();
const STORE_PREFIX = "naijaprice_cache_";

function remembered<T>(key: string, maxAgeMs: number, load: () => Promise<T>, keepOnDevice = false): Promise<T> {
  const hit = memory.get(key);
  if (hit && Date.now() - hit.at < maxAgeMs) return hit.promise;
  const promise = load().then((value) => {
    if (keepOnDevice) {
      try {
        localStorage.setItem(STORE_PREFIX + key, JSON.stringify(value));
      } catch {
        /* storage full/blocked */
      }
    }
    return value;
  });
  promise.catch(() => memory.delete(key)); // never remember failures
  memory.set(key, { at: Date.now(), promise });
  return promise;
}

/** The copy saved on this device from an earlier visit (may be out of date), or null. */
export function savedCopy<T>(key: string): T | null {
  try {
    const raw = localStorage.getItem(STORE_PREFIX + key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

/** Forget remembered crowd prices (call after submitting a price). */
export function forgetCrowdPrices() {
  for (const key of memory.keys()) if (key.startsWith("map:") || key.startsWith("compare:")) memory.delete(key);
}

function toTrend(data: any): Trend {
  return {
    ...data,
    points: (data.data_points ?? []).map((p: any) => ({
      date: p.date,
      price_ngn: p.avg_price_ngn,
      mom_pct: p.mom_pct,
      source: p.source,
    })),
  };
}

/** Price history saved on this device from an earlier visit, shown while the fresh copy loads. */
export function savedTrend(id: string | number): Trend | null {
  const raw = savedCopy<any>(`trends:${id}`);
  return raw ? toTrend(raw) : null;
}

const HOUR = 60 * 60 * 1000;
const MINUTE = 60 * 1000;

export const api = {
  commodities: () => remembered("commodities", HOUR, () => req<Commodity[]>("/commodities/"), true),
  commodity: (id: string | number) => req<Commodity>(`/commodities/${id}`),
  markets: (city?: string) =>
    remembered(
      `markets:${city ?? "all"}`,
      HOUR,
      () => req<Market[]>(`/markets/${city ? `?city=${encodeURIComponent(city)}` : ""}`),
      true
    ),
  submitPrice: (body: {
    commodity_id: number;
    market_id: number;
    price_ngn: number;
    quantity_unit?: string;
  }) =>
    req<PriceSubmissionResult>("/prices/submit", {
      method: "POST",
      body: JSON.stringify(body),
      headers: { "X-Device-Id": getDeviceId() },
    }).then((res) => {
      forgetCrowdPrices(); // so the new report shows up straight away
      return res;
    }),
  compare: (commodityId: number, city: string) =>
    req<any>(
      `/prices/compare?commodity_id=${commodityId}&city=${encodeURIComponent(city)}`
    ).then((data) => data.markets ?? []),
  trends: (id: string | number) =>
    remembered(`trends:${id}`, 10 * MINUTE, () => req<any>(`/prices/trends/${id}`), true).then(toTrend),
  latest: (id: string | number) => req(`/prices/latest/${id}`),
  nowcast: (id: string | number) => req<Nowcast>(`/prices/nowcast/${id}`),
  anomalies: (id: string | number) =>
    remembered(`anomalies:${id}`, 10 * MINUTE, () => req<AnomalyResponse>(`/prices/anomalies/${id}`)),
  forecast: (id: string | number) =>
    req<any>(`/forecast/${id}`).then((item) => ({
      ...item,
      commodity_name: item.commodity,
      advice: item.buying_advice,
      explanation: item.ai_explanation,
    })),
  forecastAll: () =>
    req<any[]>("/forecast/batch/all").then((data) =>
      data.map((item) => ({
        ...item,
        commodity_name: item.commodity,
        advice: item.buying_advice,
        explanation: item.ai_explanation,
      }))
    ),
  modelPerformance: () => req<ModelPerformance>("/forecast/meta/model-performance"),
  mapMarkets: (commodityId?: number) =>
    remembered(`map:${commodityId ?? "all"}`, MINUTE, () =>
      req<MapResponse>(`/map/markets${commodityId ? `?commodity_id=${commodityId}` : ""}`)
    ),
  optimizeBudget: (payload: { budget_ngn: number; city: string; items: BudgetItemInput[] }) =>
    req<BudgetResult>("/budget/optimize", { method: "POST", body: JSON.stringify(payload) }),
};
