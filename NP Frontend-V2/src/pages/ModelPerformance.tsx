import { useEffect, useState } from "react";
import { Link } from "@tanstack/react-router";
import { ArrowLeft, Gauge } from "lucide-react";
import { api, type ModelPerformance } from "@/lib/api";
import { Card, ErrorBox } from "@/components/ui";
import Skeleton from "@/components/Skeleton";

type Bucket = ModelPerformance["deep_history_9"];

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="bg-bg rounded-lg p-3">
      <p className="text-text-secondary text-xs">{label}</p>
      <p className="font-bold text-lg mt-1">{value}</p>
      {hint && <p className="text-text-secondary text-[11px] mt-0.5">{hint}</p>}
    </div>
  );
}

const fmt = (v: number | undefined, digits = 1, suffix = "") =>
  v == null ? "—" : `${v.toFixed(digits)}${suffix}`;

function BucketCard({ title, subtitle, bucket }: { title: string; subtitle: string; bucket: Bucket }) {
  // Lower MAE = smaller average miss. Direction accuracy = how often the
  // up / down / stable call was right (what a shopper actually acts on).
  const modelWins = bucket.model_mae < bucket.baseline_mae;

  return (
    <Card className="p-5">
      <p className="font-semibold">{title}</p>
      <p className="text-text-secondary text-xs mt-0.5">{subtitle}</p>

      <p className="text-text-secondary text-xs mt-4 mb-2 uppercase tracking-wide">Called the direction right</p>
      <div className="grid grid-cols-2 gap-3">
        <Stat label="Trained model" value={fmt(bucket.model_direction_accuracy_pct, 1, "%")} />
        <Stat label="Simple baseline" value={fmt(bucket.baseline_direction_accuracy_pct, 1, "%")} />
      </div>

      <p className="text-text-secondary text-xs mt-4 mb-2 uppercase tracking-wide">Average miss (MAE)</p>
      <div className="grid grid-cols-2 gap-3">
        <Stat label="Trained model" value={fmt(bucket.model_mae, 2, " pts")} />
        <Stat label="Simple baseline" value={fmt(bucket.baseline_mae, 2, " pts")} />
      </div>

      <p className={`text-sm font-medium mt-3 ${modelWins ? "text-success" : "text-danger"}`}>
        {modelWins ? "Trained model wins here" : "Simple baseline wins here"}
      </p>
      <p className="text-text-secondary text-xs mt-1">{bucket.n_test_points.toLocaleString()} backtested months</p>
    </Card>
  );
}

export default function ModelPerformance() {
  const [perf, setPerf] = useState<ModelPerformance | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .modelPerformance()
      .then(setPerf)
      .catch((e) => setError(e.message || "Failed to load model performance data"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="px-4 md:px-8 py-6 md:py-8 max-w-4xl mx-auto">
      <Link to="/" className="inline-flex items-center gap-1.5 text-text-secondary hover:text-text text-sm mb-4">
        <ArrowLeft size={15} /> Back to Dashboard
      </Link>

      <h1 className="text-2xl font-extrabold mb-1 flex items-center gap-2">
        <Gauge size={22} className="text-amber" /> Forecast accuracy
      </h1>
      <p className="text-text-secondary text-sm mb-6">
        How the trained forecasting model compares to a simple seasonal-naive baseline, backtested
        on real historical data.
      </p>

      {error && (
        <div className="mb-6">
          <ErrorBox message={error} />
        </div>
      )}

      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-24" />
          <Skeleton className="h-40" />
          <Skeleton className="h-40" />
        </div>
      ) : perf ? (
        <>
          <Card className="p-5 mb-6 border-l-4 border-l-amber">
            <p className="text-sm leading-relaxed">{perf.summary}</p>
          </Card>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-6">
            <Card className="p-5 text-center">
              <p className="text-text-secondary text-xs uppercase tracking-wide">
                Commodities on the trained model
              </p>
              <p className="text-3xl font-bold mt-2 text-amber">{perf.ml_eligible_commodity_count}</p>
              <p className="text-text-secondary text-xs mt-1">Deep history (2007–2026)</p>
            </Card>
            <Card className="p-5 text-center">
              <p className="text-text-secondary text-xs uppercase tracking-wide">
                Commodities on the rule-based engine
              </p>
              <p className="text-3xl font-bold mt-2">{perf.rule_based_commodity_count}</p>
              <p className="text-text-secondary text-xs mt-1">~18 months of history</p>
            </Card>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
            <BucketCard
              title="Deep-history commodities"
              subtitle="9 commodities with full 2007–2026 price history — routed to the model"
              bucket={perf.deep_history_9}
            />
            <BucketCard
              title="Shallow-history commodities"
              subtitle="33 commodities with only ~18 months of history — stay on rule-based"
              bucket={perf.shallow_history_33}
            />
          </div>

          {perf.per_commodity_direction_accuracy && (
            <Card className="p-5">
              <p className="font-semibold mb-1">Per commodity (trained model)</p>
              <p className="text-text-secondary text-xs mb-3">
                How often the model's up / down / stable call was right for each item. This is
                also the confidence score shown on that item's forecast.
              </p>
              <ul className="divide-y divide-border/50 text-sm">
                {Object.entries(perf.per_commodity_direction_accuracy)
                  .sort((a, b) => b[1] - a[1])
                  .map(([name, acc]) => (
                    <li key={name} className="flex justify-between py-2">
                      <span>{name}</span>
                      <span className="font-semibold">{acc.toFixed(1)}%</span>
                    </li>
                  ))}
              </ul>
            </Card>
          )}

          <p className="text-text-secondary text-xs mt-6 leading-relaxed">
            The forecast predicts next month's % price change. "Average miss" is how far off that
            prediction was, in percentage points. "Direction" uses the same rule as the app: more
            than +3% is up, below −3% is down, otherwise stable. We don't headline MAPE (percentage
            error) because when the true change is close to 0%, dividing by it makes the error look
            huge (model {fmt(perf.deep_history_9.model_mape_pct, 0, "%")} vs baseline{" "}
            {fmt(perf.deep_history_9.baseline_mape_pct, 0, "%")} on the deep-history group) even when
            the forecast was only a point or two away. Backtested with rolling time-based validation:
            the model never saw data from after the month it was predicting.
          </p>
        </>
      ) : null}
    </div>
  );
}
