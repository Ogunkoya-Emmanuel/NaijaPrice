import { useEffect, useMemo, useState } from "react";
import { Link } from "@tanstack/react-router";
import { ArrowUp, ArrowDown, Minus, TrendingUp, Gauge, Search, Eye, BellRing, X } from "lucide-react";
import { api, type Forecast } from "@/lib/api";
import { useWatchlist } from "@/lib/watchlist";
import { useCity } from "@/lib/city-context";
import { CITIES, formatNaira, pct, directionColor, adviceMeta } from "@/lib/utils";
import { Card, Badge, ErrorBox } from "@/components/ui";
import Skeleton from "@/components/Skeleton";

function DirectionIcon({ direction }: { direction?: string }) {
  const cls = directionColor(direction);
  if (direction === "up") return <ArrowUp size={16} className={cls} />;
  if (direction === "down") return <ArrowDown size={16} className={cls} />;
  return <Minus size={16} className={cls} />;
}

// Last dashboard shown on this device. On the next visit it appears instantly
// while fresh numbers load in the background, so nobody stares at a blank
// screen (e.g. while a sleeping free-tier server wakes up).
const SAVED_KEY = "naijaprice_dashboard_v1";

function loadSaved(): { data: Forecast[]; savedAt: string } | null {
  try {
    const raw = localStorage.getItem(SAVED_KEY);
    const parsed = raw ? JSON.parse(raw) : null;
    return parsed && Array.isArray(parsed.data) && parsed.data.length ? parsed : null;
  } catch {
    return null;
  }
}

function timeAgo(iso: string): string {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  return `${Math.round(hours / 24)} day(s) ago`;
}

export default function Dashboard() {
  const { city, setCity } = useCity();
  const [saved] = useState(loadSaved);
  const [data, setData] = useState<Forecast[] | null>(saved?.data ?? null);
  const [savedAt, setSavedAt] = useState<string | null>(saved?.savedAt ?? null);
  const [error, setError] = useState<string | null>(null);
  // "loading" = nothing to show yet; "refreshing" = showing saved data while fetching
  const [loading, setLoading] = useState(!saved);
  const [refreshing, setRefreshing] = useState(true);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<string>("All");
  const watchlist = useWatchlist();
  // cheapest verified market price in the selected city, per watched item
  const [watchPrices, setWatchPrices] = useState<Record<number, { price: number; market: string } | null>>({});

  useEffect(() => {
    let cancelled = false;
    setError(null);
    setRefreshing(true);
    api
      .forecastAll()
      .then((res) => {
        if (cancelled) return;
        setData(res);
        const now = new Date().toISOString();
        setSavedAt(now);
        try {
          localStorage.setItem(SAVED_KEY, JSON.stringify({ data: res, savedAt: now }));
        } catch {
          /* storage full/blocked - just won't be instant next time */
        }
      })
      .catch((e) => {
        if (cancelled) return;
        // If we're already showing saved prices, keep them and say so quietly
        setError(e.message || "Failed to load forecasts");
      })
      .finally(() => {
        if (cancelled) return;
        setLoading(false);
        setRefreshing(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Check each watched item against the cheapest market in the selected city
  const watchKey = watchlist.items.map((w) => w.commodity_id).join(",");
  useEffect(() => {
    if (!watchlist.items.length) return;
    let cancelled = false;
    Promise.all(
      watchlist.items.map((w) =>
        api
          .compare(w.commodity_id, city)
          .then((rows: { median_price: number; market_name: string }[]) => {
            const best = [...rows].sort((a, b) => a.median_price - b.median_price)[0];
            return [w.commodity_id, best ? { price: best.median_price, market: best.market_name } : null] as const;
          })
          .catch(() => [w.commodity_id, null] as const)
      )
    ).then((pairs) => {
      if (!cancelled) setWatchPrices(Object.fromEntries(pairs));
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [watchKey, city]);

  const categories = useMemo(
    () => ["All", ...Array.from(new Set((data ?? []).map((f) => f.category).filter(Boolean) as string[])).sort()],
    [data]
  );
  const visible = useMemo(
    () =>
      (data ?? []).filter(
        (f) =>
          (category === "All" || f.category === category) &&
          (!search || f.commodity_name.toLowerCase().includes(search.trim().toLowerCase()))
      ),
    [data, category, search]
  );

  const topAlerts = data
    ? [...data]
        .filter((f) => (f.forecast_pct ?? 0) > 0)
        .sort((a, b) => (b.forecast_pct ?? 0) - (a.forecast_pct ?? 0))
        .slice(0, 5)
    : [];

  return (
    <div className="px-4 md:px-8 py-6 md:py-8 max-w-7xl mx-auto">
      <header className="flex flex-wrap items-start justify-between gap-4 mb-8">
        <div>
          <h1 className="text-2xl md:text-3xl font-extrabold text-amber tracking-tight">
            NaijaPrice
          </h1>
          <p className="text-text-secondary text-sm mt-1">
            Real-time market intelligence, AI-powered forecasts
          </p>
          {data?.[0]?.data_as_of && (
            <p className="text-text-secondary text-xs mt-1">
              Forecasts use official NBS food prices up to {data[0].data_as_of}.
            </p>
          )}
          {refreshing && data && (
            <p className="text-amber text-xs mt-1 flex items-center gap-1.5">
              <span className="inline-block w-2 h-2 rounded-full bg-amber animate-pulse" />
              Updating prices… (showing your last saved copy{savedAt ? ` from ${timeAgo(savedAt)}` : ""})
            </p>
          )}
        </div>
        <select
          value={city}
          onChange={(e) => setCity(e.target.value)}
          className="bg-surface border border-border rounded-xl px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-amber"
        >
          {CITIES.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </header>

      {error && !data && (
        <div className="mb-6">
          <ErrorBox message={error} />
        </div>
      )}
      {error && data && (
        <p className="text-text-secondary text-xs mb-6">
          Couldn't refresh right now, so these are the prices saved {savedAt ? timeAgo(savedAt) : "earlier"}.
        </p>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-8">
        <Card className="p-5">
          <p className="text-text-secondary text-xs uppercase tracking-wide">
            Commodities Tracked
          </p>
          <p className="text-3xl font-bold mt-2">42</p>
        </Card>
        <Card className="p-5">
          <p className="text-text-secondary text-xs uppercase tracking-wide">Markets Covered</p>
          <p className="text-3xl font-bold mt-2">25</p>
        </Card>
        <Link to="/model-performance">
          <Card className="p-5 h-full hover:bg-white/[0.02] transition-colors">
            <p className="text-text-secondary text-xs uppercase tracking-wide flex items-center gap-1.5">
              <Gauge size={13} /> Forecast Accuracy
            </p>
            <p className="text-xl font-bold mt-2 text-amber">See the numbers →</p>
          </Card>
        </Link>
      </div>

      {watchlist.items.length > 0 && (
        <section className="mb-8">
          <h2 className="text-lg font-bold mb-3 flex items-center gap-2">
            <Eye size={18} className="text-amber" />
            Your watchlist · {city}
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {watchlist.items.map((w) => {
              const live = watchPrices[w.commodity_id];
              const fallback = data?.find((f) => f.commodity_id === w.commodity_id)?.nowcast_price ?? null;
              const price = live?.price ?? fallback;
              const hit = price != null && price <= w.target;
              return (
                <Card
                  key={w.commodity_id}
                  className={`p-4 ${hit ? "border-success/60 bg-success/5" : ""}`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <Link to="/commodity/$id" params={{ id: String(w.commodity_id) }} className="font-semibold hover:underline">
                      {w.name}
                    </Link>
                    <button
                      onClick={() => watchlist.remove(w.commodity_id)}
                      aria-label={`Stop watching ${w.name}`}
                      className="text-text-secondary hover:text-danger"
                    >
                      <X size={15} />
                    </button>
                  </div>
                  <p className="text-text-secondary text-xs mt-1">Target: at or below {formatNaira(w.target)}</p>
                  {price == null ? (
                    <p className="text-text-secondary text-sm mt-2">No price available yet.</p>
                  ) : hit ? (
                    <p className="text-success text-sm font-semibold mt-2 flex items-center gap-1.5">
                      <BellRing size={14} /> {formatNaira(price)}
                      {live ? ` at ${live.market}` : " (estimate)"} — below your target!
                    </p>
                  ) : (
                    <p className="text-sm mt-2">
                      Now {formatNaira(price)}
                      {live ? ` at ${live.market}` : " (estimate)"} ·{" "}
                      <span className="text-text-secondary">{formatNaira(price - w.target)} above target</span>
                    </p>
                  )}
                </Card>
              );
            })}
          </div>
        </section>
      )}

      <section className="mb-8">
        <h2 className="text-lg font-bold mb-3 flex items-center gap-2">
          <TrendingUp size={18} className="text-amber" />
          Rising prices
        </h2>
        {loading ? (
          <div className="flex gap-4 overflow-x-auto pb-2">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-24 w-64 shrink-0" />
            ))}
          </div>
        ) : topAlerts.length === 0 ? (
          <p className="text-text-secondary text-sm">No commodities are trending upward right now.</p>
        ) : (
          <div className="flex gap-4 overflow-x-auto pb-2">
            {topAlerts.map((f) => (
              <Link
                key={f.commodity_id}
                to="/commodity/$id"
                params={{ id: String(f.commodity_id) }}
                className="shrink-0 w-64"
              >
                <Card className="border-l-4 border-l-amber p-4 h-full hover:bg-white/[0.02] transition-colors">
                  <p className="font-semibold">{f.commodity_name}</p>
                  <p className="text-amber font-bold mt-1">{pct(f.forecast_pct)}</p>
                  <p className="text-text-secondary text-xs mt-1">
                    Price rising — consider buying early
                  </p>
                </Card>
              </Link>
            ))}
          </div>
        )}
      </section>

      <section>
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <h2 className="text-lg font-bold">
            All Commodities{" "}
            {data && <span className="text-text-secondary text-sm font-normal">({visible.length} of {data.length})</span>}
          </h2>
          <label className="relative w-full sm:w-72">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-text-secondary" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search e.g. rice, beans, tomatoes"
              className="w-full bg-surface border border-border rounded-xl pl-9 pr-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-amber"
            />
          </label>
        </div>
        <div className="flex gap-2 overflow-x-auto pb-2 mb-4">
          {categories.map((c) => (
            <button
              key={c}
              onClick={() => setCategory(c)}
              className={`shrink-0 px-3 py-1.5 rounded-full text-xs font-medium border transition-colors ${
                category === c
                  ? "bg-amber text-bg border-amber"
                  : "bg-surface text-text-secondary border-border hover:text-text"
              }`}
            >
              {c}
            </button>
          ))}
        </div>
        {!loading && data && visible.length === 0 && (
          <p className="text-text-secondary text-sm">No items match "{search}".</p>
        )}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {loading
            ? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-36" />)
            : visible.map((f) => {
                const advice = adviceMeta(f.advice);
                return (
                  <Link key={f.commodity_id} to="/commodity/$id" params={{ id: String(f.commodity_id) }}>
                    <Card className="p-5 h-full hover:bg-white/[0.02] transition-colors">
                      <div className="flex items-start justify-between">
                        <p className="font-semibold">{f.commodity_name}</p>
                        <DirectionIcon direction={f.direction} />
                      </div>
                      <p className="text-2xl font-bold mt-2">{formatNaira(f.current_price)}</p>
                      <p className="text-text-secondary text-xs mt-0.5">
                        Official, {f.data_as_of ?? "latest NBS"}
                        {f.nowcast_price != null && (
                          <>
                            {" · "}
                            <span className="text-text">≈ {formatNaira(f.nowcast_price)}</span> est.{" "}
                            {f.nowcast_method === "crowd" ? "today" : f.nowcast_as_of}
                          </>
                        )}
                      </p>
                      <div className="flex items-center justify-between mt-3">
                        <span className={`text-sm font-medium ${directionColor(f.direction)}`}>
                          {pct(f.forecast_pct)}
                        </span>
                        <Badge className={advice.className}>{advice.label}</Badge>
                      </div>
                    </Card>
                  </Link>
                );
              })}
        </div>
      </section>
    </div>
  );
}
