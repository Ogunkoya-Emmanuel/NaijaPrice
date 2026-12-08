import { useEffect, useState } from "react";
import { useParams } from "@tanstack/react-router";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { ChevronDown, CheckCircle2, AlertTriangle, Eye, EyeOff, FlaskConical } from "lucide-react";
import { api, type Commodity, type Trend, type Forecast, type CompareRow, type Nowcast } from "@/lib/api";
import { useCity } from "@/lib/city-context";
import {
  formatNaira,
  formatMonthYear,
  pct,
  directionColor,
  adviceMeta,
  driverLabel,
  peopleLabel,
  unitLabel,
  isMostlyDemo,
} from "@/lib/utils";
import { useWatchlist } from "@/lib/watchlist";
import { Card, Badge, ErrorBox } from "@/components/ui";
import Skeleton from "@/components/Skeleton";

export default function CommodityDetail() {
  const { id } = useParams({ from: "/commodity/$id" });
  const { city } = useCity();

  const [commodity, setCommodity] = useState<Commodity | null>(null);
  const [trend, setTrend] = useState<Trend | null>(null);
  const [forecast, setForecast] = useState<Forecast | null>(null);
  const [compare, setCompare] = useState<CompareRow[] | null>(null);
  const [nowcast, setNowcast] = useState<Nowcast | null>(null);
  const watchlist = useWatchlist();
  const watching = watchlist.get(Number(id));
  const [target, setTarget] = useState("");
  const [range, setRange] = useState<"2y" | "all">("2y");
  const [showAllYears, setShowAllYears] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [showComponents, setShowComponents] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setErrors({});

    Promise.allSettled([
      api.commodity(id),
      api.trends(id),
      api.forecast(id),
      api.compare(Number(id), city),
      api.nowcast(id),
    ]).then(([c, t, f, cmp, nc]) => {
      if (cancelled) return;
      const errs: Record<string, string> = {};
      if (c.status === "fulfilled") setCommodity(c.value);
      else errs.commodity = c.reason?.message || "Failed to load commodity";
      if (t.status === "fulfilled") setTrend(t.value);
      else errs.trend = t.reason?.message || "Failed to load trend data";
      if (f.status === "fulfilled") setForecast(f.value);
      else errs.forecast = f.reason?.message || "Failed to load forecast";
      if (cmp.status === "fulfilled") setCompare(cmp.value);
      else errs.compare = cmp.reason?.message || "Failed to load market comparison";
      setNowcast(nc.status === "fulfilled" ? nc.value : null); // optional: no error shown
      setErrors(errs);
      setLoading(false);
    });

    return () => {
      cancelled = true;
    };
  }, [id, city]);

  const advice = adviceMeta(forecast?.advice);

  // Crowd price for the selected city = middle of the market prices shown below
  const crowdPrices = (compare ?? []).map((r) => r.median_price).sort((a, b) => a - b);
  const crowdMedian = crowdPrices.length ? crowdPrices[Math.floor((crowdPrices.length - 1) / 2)] : null;
  const crowdIsDemo = (compare ?? []).length > 0 && (compare ?? []).every(isMostlyDemo);
  const todayMonth = new Date().toISOString().slice(0, 7) + "-01";

  // Chart rows: official NBS line, World Bank estimate line (pre-2025), dashed
  // line from the last official price to today's estimate, and the crowd dot.
  type ChartRow = { date: string; nbs?: number; wb?: number; nowcast?: number; crowd?: number };
  const chartData: ChartRow[] = (() => {
    const pts = trend?.points ?? [];
    const rows: ChartRow[] = pts.map((p) =>
      p.source === "WB_RTFP" ? { date: p.date, wb: p.price_ngn } : { date: p.date, nbs: p.price_ngn }
    );
    // join the two lines where the estimate ends and official data begins
    const firstNbs = rows.findIndex((r) => r.nbs != null);
    if (firstNbs > 0 && rows[firstNbs - 1].wb != null) rows[firstNbs - 1].nbs = rows[firstNbs - 1].wb;
    if (rows.length && nowcast) {
      const last = rows[rows.length - 1];
      last.nowcast = last.nbs ?? last.wb;
      rows.push({ date: nowcast.as_of_date.slice(0, 7) + "-01", nowcast: nowcast.price });
    }
    if (crowdMedian != null) {
      const existing = rows.find((r) => r.date.slice(0, 7) === todayMonth.slice(0, 7));
      if (existing) existing.crowd = crowdMedian;
      else rows.push({ date: todayMonth, crowd: crowdMedian });
    }
    return rows;
  })();
  // Default view: last 2 years, so recent moves and today's estimate are readable
  const twoYearsAgo = (() => {
    const d = new Date();
    d.setFullYear(d.getFullYear() - 2);
    return d.toISOString().slice(0, 7) + "-01";
  })();
  const shownData = range === "all" ? chartData : chartData.filter((r) => r.date >= twoYearsAgo);
  const hasEstimates = shownData.some((r) => r.wb != null);
  const yoyRows = forecast?.yoy_breakdown ?? [];
  const shownYears = showAllYears ? yoyRows : yoyRows.slice(-8);

  function saveWatch(e: React.FormEvent) {
    e.preventDefault();
    const t = Number(target);
    if (!commodity || !t || t <= 0) return;
    watchlist.add({ commodity_id: commodity.id, name: commodity.name, unit: commodity.unit, target: t });
    setTarget("");
  }

  return (
    <div className="px-4 md:px-8 py-6 md:py-8 max-w-7xl mx-auto">
      <h1 className="text-2xl font-extrabold mb-1">
        {loading ? <Skeleton className="h-8 w-48" /> : commodity?.name ?? "Commodity"}
      </h1>
      {commodity?.category && (
        <p className="text-text-secondary text-sm mb-6">
          {commodity.category} {commodity.unit ? `· ${unitLabel(commodity.unit)}` : ""}
        </p>
      )}
      {!commodity?.category && <div className="mb-6" />}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* chart */}
        <Card className="p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold">Price history</h2>
            {chartData.length > 0 && (
              <div className="flex bg-bg border border-border rounded-lg p-0.5 text-xs">
                {(["2y", "all"] as const).map((r) => (
                  <button
                    key={r}
                    onClick={() => setRange(r)}
                    className={`px-2.5 py-1 rounded-md ${range === r ? "bg-amber text-bg font-semibold" : "text-text-secondary"}`}
                  >
                    {r === "2y" ? "2 years" : "All history"}
                  </button>
                ))}
              </div>
            )}
          </div>
          {loading ? (
            <Skeleton className="h-72" />
          ) : errors.trend ? (
            <ErrorBox message={errors.trend} />
          ) : !trend?.points?.length ? (
            <p className="text-text-secondary text-sm">No price history available yet.</p>
          ) : (
            <>
              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={shownData}>
                  <CartesianGrid stroke="#1F2937" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="date"
                    tickFormatter={(v) => formatMonthYear(v)}
                    stroke="#9CA3AF"
                    fontSize={12}
                    tickMargin={8}
                    minTickGap={24}
                  />
                  <YAxis stroke="#9CA3AF" fontSize={12} tickFormatter={(v) => `₦${v}`} width={60} />
                  <Tooltip
                    contentStyle={{
                      background: "#111827",
                      border: "1px solid #1F2937",
                      borderRadius: 12,
                      fontSize: 13,
                    }}
                    labelFormatter={(v) => formatMonthYear(String(v))}
                    formatter={(value: any, name: any) => {
                      const labels: Record<string, string> = {
                        nbs: "Official (NBS)",
                        wb: "Estimated history (World Bank)",
                        nowcast: "Estimated today",
                        crowd: `Crowd price, ${city}`,
                      };
                      return [formatNaira(Number(value)), labels[name] ?? name];
                    }}
                  />
                  <ReferenceLine x={todayMonth} stroke="#F59E0B" strokeDasharray="4 4" />
                  <Line type="monotone" dataKey="wb" stroke="#6B7280" strokeWidth={2} dot={false} connectNulls={false} />
                  <Line type="monotone" dataKey="nbs" stroke="#F59E0B" strokeWidth={2} dot={false} activeDot={{ r: 5 }} />
                  <Line
                    type="linear"
                    dataKey="nowcast"
                    stroke="#F59E0B"
                    strokeWidth={2}
                    strokeDasharray="5 5"
                    dot={{ r: 3 }}
                    connectNulls
                  />
                  <Line type="linear" dataKey="crowd" stroke="#10B981" strokeWidth={0} dot={{ r: 6, fill: "#10B981" }} />
                </LineChart>
              </ResponsiveContainer>
              <div className="flex flex-wrap gap-x-4 gap-y-1 mt-3 text-xs text-text-secondary">
                <span className="flex items-center gap-1.5">
                  <span className="w-4 h-0.5 bg-amber inline-block" /> Official NBS price
                </span>
                {hasEstimates && (
                  <span className="flex items-center gap-1.5">
                    <span className="w-4 h-0.5 bg-[#6B7280] inline-block" /> World Bank estimate (before 2025)
                  </span>
                )}
                {nowcast && (
                  <span className="flex items-center gap-1.5">
                    <span className="w-4 border-t-2 border-dashed border-amber inline-block" /> Estimated today
                  </span>
                )}
                {crowdMedian != null && (
                  <span className="flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-success inline-block" /> Crowd price in {city}
                    {crowdIsDemo ? " (simulated demo data)" : ""}
                  </span>
                )}
              </div>
            </>
          )}
        </Card>

        {/* forecast */}
        <Card className="p-5">
          <h2 className="font-semibold mb-4">Forecast</h2>
          {loading ? (
            <Skeleton className="h-72" />
          ) : errors.forecast ? (
            <ErrorBox message={errors.forecast} />
          ) : (
            <>
              <p className="text-text-secondary text-sm">
                Target month: <span className="text-text">{formatMonthYear(forecast?.target_month)}</span>
              </p>
              {forecast?.data_as_of && (
                <p className="text-text-secondary text-xs mt-1">
                  Based on official NBS prices up to {forecast.data_as_of} (the latest NBS has published).
                </p>
              )}
              <p className={`text-3xl font-bold mt-2 ${directionColor(forecast?.direction)}`}>
                {pct(forecast?.forecast_pct)}
              </p>

              <div className="mt-4">
                <div className="flex justify-between text-xs text-text-secondary mb-1">
                  <span>Confidence</span>
                  <span>{forecast?.confidence != null ? `${Math.round(forecast.confidence)}%` : "—"}</span>
                </div>
                <div className="h-2 rounded-full bg-border overflow-hidden">
                  <div
                    className="h-full bg-amber rounded-full"
                    style={{ width: `${forecast?.confidence ?? 0}%` }}
                  />
                </div>
              </div>

              {forecast?.explanation && (
                <blockquote className="border-l-4 border-amber pl-4 py-1 mt-4 text-sm text-text-secondary italic">
                  {forecast.explanation}
                </blockquote>
              )}

              <div className="flex flex-wrap items-center gap-2 mt-3">
                {forecast?.dominant_driver && (
                  <Badge className="bg-amber/10 text-amber border-amber/30">
                    Main driver: {driverLabel(forecast.dominant_driver)}
                  </Badge>
                )}
                {forecast?.model_used === "ml" && (
                  <Badge className="bg-stable/15 text-stable border-stable/30">
                    Trained model forecast
                  </Badge>
                )}
              </div>

              {forecast?.recent_anomaly && (
                <div className="flex items-start gap-2 bg-danger/10 border border-danger/30 text-danger text-xs rounded-xl px-3 py-2.5 mt-3">
                  <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                  <span>
                    The most recent month's price move for this commodity was statistically unusual —
                    treat this forecast with a bit more caution than normal.
                  </span>
                </div>
              )}

              <div className="flex justify-center mt-5">
                <Badge className={`${advice.className} text-sm px-4 py-2`}>{advice.label}</Badge>
              </div>

              {forecast?.components && (
                <div className="mt-5 border-t border-border pt-4">
                  <button
                    onClick={() => setShowComponents((s) => !s)}
                    className="flex items-center gap-2 text-sm text-text-secondary hover:text-text"
                  >
                    <ChevronDown
                      size={16}
                      className={`transition-transform ${showComponents ? "rotate-180" : ""}`}
                    />
                    How was this calculated?
                  </button>
                  {showComponents && (
                    <dl className="grid grid-cols-2 gap-3 mt-3 text-sm">
                      {Object.entries(forecast.components).map(([key, value]) => (
                        <div key={key} className="bg-bg rounded-lg p-3">
                          <dt className="text-text-secondary text-xs capitalize">
                            {key.replace(/_/g, " ")}
                          </dt>
                          <dd className="font-semibold mt-1">{pct(value)}</dd>
                        </div>
                      ))}
                    </dl>
                  )}
                </div>
              )}
            </>
          )}
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mt-6">
        {/* estimated price today */}
        <Card className="p-5">
          <h2 className="font-semibold mb-3">Estimated price today</h2>
          {loading ? (
            <Skeleton className="h-24" />
          ) : !nowcast ? (
            <p className="text-text-secondary text-sm">No newer data than the official price yet.</p>
          ) : (
            <>
              <div className="flex items-end gap-3 flex-wrap">
                <p className="text-3xl font-bold">≈ {formatNaira(nowcast.price)}</p>
                <p className={`text-sm font-medium mb-1 ${directionColor(nowcast.change_since_official_pct > 0 ? "up" : nowcast.change_since_official_pct < 0 ? "down" : "stable")}`}>
                  {pct(nowcast.change_since_official_pct)} since {nowcast.official_month}
                </p>
              </div>
              <p className="text-text-secondary text-xs mt-1">
                {nowcast.method === "crowd" ? `As of ${nowcast.as_of}` : `Estimate for ${nowcast.as_of}`} · official{" "}
                {nowcast.official_month} price: {formatNaira(nowcast.official_price)}
              </p>
              <p className="text-text-secondary text-sm mt-3">{nowcast.explanation}</p>
            </>
          )}
        </Card>

        {/* watchlist */}
        <Card className="p-5">
          <h2 className="font-semibold mb-3 flex items-center gap-2">
            <Eye size={16} className="text-amber" /> Watch this price
          </h2>
          {watching ? (
            <div className="flex items-center justify-between gap-3 flex-wrap">
              <p className="text-sm">
                You'll see an alert on the dashboard when {commodity?.name ?? "this item"} is at or below{" "}
                <span className="font-semibold">{formatNaira(watching.target)}</span> in your city.
              </p>
              <button
                onClick={() => watchlist.remove(watching.commodity_id)}
                className="flex items-center gap-1.5 text-sm text-text-secondary hover:text-danger"
              >
                <EyeOff size={14} /> Stop watching
              </button>
            </div>
          ) : (
            <form onSubmit={saveWatch} className="space-y-3">
              <p className="text-text-secondary text-sm">
                Set a target price. When a market in your city reports it at or below that, the
                dashboard shows an alert. Saved on this device only.
              </p>
              <div className="flex gap-2">
                <input
                  type="number"
                  min="1"
                  inputMode="decimal"
                  value={target}
                  onChange={(e) => setTarget(e.target.value)}
                  placeholder={nowcast ? `e.g. ${Math.round(nowcast.price * 0.9)}` : "Target price (₦)"}
                  className="flex-1 bg-bg border border-border rounded-xl px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-amber"
                />
                <button
                  type="submit"
                  disabled={!target || Number(target) <= 0}
                  className="bg-amber text-bg font-semibold rounded-xl px-4 py-2 text-sm disabled:opacity-50"
                >
                  Watch
                </button>
              </div>
            </form>
          )}
        </Card>
      </div>

      {/* YoY breakdown */}
      <Card className="p-5 mt-6">
        <h2 className="font-semibold mb-1">Year-over-year breakdown</h2>
        <p className="text-text-secondary text-xs mb-3">
          How the price changed in {formatMonthYear(forecast?.target_month).split(" ")[0]} in past years.
        </p>
        {loading ? (
          <Skeleton className="h-24" />
        ) : !forecast?.yoy_breakdown?.length ? (
          <p className="text-text-secondary text-sm">No year-over-year data available.</p>
        ) : (
          <>
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-text-secondary border-b border-border">
                  <th className="pb-2 font-medium">Year</th>
                  <th className="pb-2 font-medium">Month-over-month change</th>
                </tr>
              </thead>
              <tbody>
                {shownYears.map((row) => (
                  <tr key={row.year} className="border-b border-border/50 last:border-0">
                    <td className="py-2">{row.year}</td>
                    <td className={`py-2 font-medium ${(row.month_pct_change ?? 0) > 0 ? "text-danger" : (row.month_pct_change ?? 0) < 0 ? "text-success" : "text-stable"}`}>
                      {row.month_pct_change == null ? "—" : pct(row.month_pct_change)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {yoyRows.length > 8 && (
              <button
                onClick={() => setShowAllYears((v) => !v)}
                className="text-amber text-xs mt-3 hover:underline"
              >
                {showAllYears ? "Show latest 8 years" : `Show all ${yoyRows.length} years`}
              </button>
            )}
            {forecast.yoy_breakdown.length === 1 && (
              <p className="text-text-secondary text-xs mt-3">
                Only 1 year of data available — confidence is limited.
              </p>
            )}
          </>
        )}
      </Card>

      {/* cheapest markets */}
      <Card className="p-5 mt-6">
        <h2 className="font-semibold mb-1">Cheapest Markets Today · {city}</h2>
        {crowdIsDemo ? (
          <p className="text-text-secondary text-xs mb-4">
            These are simulated demo prices, shown until enough real shoppers report from these markets.
          </p>
        ) : (
          <div className="mb-3" />
        )}
        {loading ? (
          <Skeleton className="h-32" />
        ) : errors.compare ? (
          <ErrorBox message={errors.compare} />
        ) : !compare?.length ? (
          <p className="text-text-secondary text-sm">
            No market submissions yet for {city}. Be the first to submit a price.
          </p>
        ) : (
          <ol className="space-y-2">
            {compare
              .slice()
              .sort((a, b) => a.median_price - b.median_price)
              .map((row, i) => (
                <li
                  key={row.market_id}
                  className="flex items-center justify-between bg-bg rounded-lg px-4 py-3"
                >
                  <div className="flex items-center gap-3">
                    <span className="text-text-secondary font-mono text-sm w-5">{i + 1}</span>
                    <div>
                      <p className="font-medium text-sm">{row.market_name}</p>
                      <p className="text-text-secondary text-xs">{row.city}</p>
                    </div>
                    {row.is_verified && !isMostlyDemo(row) && (
                      <Badge className="bg-success/15 text-success border-success/30">
                        <CheckCircle2 size={12} /> Verified
                      </Badge>
                    )}
                    {isMostlyDemo(row) && (
                      <Badge className="bg-stable/15 text-stable border-stable/30">
                        <FlaskConical size={12} /> Demo data
                      </Badge>
                    )}
                  </div>
                  <div className="text-right">
                    <p className="font-semibold">{formatNaira(row.median_price)}</p>
                    <p className="text-text-secondary text-xs">{peopleLabel(row)}</p>
                  </div>
                </li>
              ))}
          </ol>
        )}
      </Card>
    </div>
  );
}
