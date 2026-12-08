import { useEffect, useState } from "react";
import { LocateFixed, CheckCircle2, FlaskConical } from "lucide-react";
import { api, type Commodity, type MapMarket } from "@/lib/api";
import { distanceKm, getPosition } from "@/lib/geo";
import { formatNaira, isMostlyDemo } from "@/lib/utils";
import { Card, Badge, ErrorBox } from "@/components/ui";

const NEARBY_KM = 30; // markets within this distance count as "near you"

type Ranked = MapMarket & { km: number };

/**
 * "Cheapest market near me": asks the browser for the user's location (the
 * browser shows its own permission prompt), then ranks the tracked markets
 * within NEARBY_KM by price for the chosen item. The location never leaves
 * the phone - distances are worked out here, not on the server.
 */
export default function NearMe() {
  const [commodities, setCommodities] = useState<Commodity[]>([]);
  const [commodityId, setCommodityId] = useState<number | "">("");
  const [pos, setPos] = useState<{ lat: number; lon: number } | null>(null);
  const [ranked, setRanked] = useState<Ranked[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.commodities().then(setCommodities).catch(() => {});
  }, []);

  useEffect(() => {
    if (!pos || !commodityId) return;
    let cancelled = false;
    setBusy(true);
    api
      .mapMarkets(Number(commodityId))
      .then((res) => {
        if (cancelled) return;
        const withDist = res.markets
          .filter((m) => m.latitude != null && m.longitude != null)
          .map((m) => ({ ...m, km: distanceKm(pos.lat, pos.lon, m.latitude!, m.longitude!) }))
          .sort((a, b) => a.km - b.km);
        setRanked(withDist);
      })
      .catch((e) => !cancelled && setError(e.message || "Couldn't load market prices"))
      .finally(() => !cancelled && setBusy(false));
    return () => {
      cancelled = true;
    };
  }, [pos, commodityId]);

  async function locate() {
    setError(null);
    setBusy(true);
    try {
      setPos(await getPosition());
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const nearby = (ranked ?? []).filter((m) => m.km <= NEARBY_KM);
  const priced = nearby.filter((m) => m.median_price != null).sort((a, b) => a.median_price! - b.median_price!);
  const closest = ranked?.[0];

  return (
    <Card className="p-5 mb-6">
      <h2 className="font-semibold flex items-center gap-2">
        <LocateFixed size={17} className="text-amber" /> Cheapest market near me
      </h2>
      <p className="text-text-secondary text-xs mt-1 mb-4">
        Uses your phone's location to rank markets within {NEARBY_KM} km by price. Your location stays
        on your device.
      </p>

      <div className="flex flex-col sm:flex-row gap-2">
        <select
          value={commodityId}
          onChange={(e) => setCommodityId(e.target.value ? Number(e.target.value) : "")}
          className="flex-1 bg-bg border border-border rounded-xl px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-amber"
        >
          <option value="">Choose an item…</option>
          {commodities.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <button
          onClick={locate}
          disabled={busy || !commodityId}
          className="bg-amber text-bg font-semibold rounded-xl px-4 py-2 text-sm disabled:opacity-50"
        >
          {busy ? "Finding…" : pos ? "Update my location" : "Use my location"}
        </button>
      </div>

      {error && (
        <div className="mt-4">
          <ErrorBox message={error} />
        </div>
      )}

      {pos && ranked && commodityId && !busy && (
        <div className="mt-4">
          {nearby.length === 0 ? (
            <p className="text-sm text-text-secondary">
              No tracked markets within {NEARBY_KM} km of you.
              {closest && ` The closest is ${closest.name}, ${closest.city} (${Math.round(closest.km)} km away).`}
            </p>
          ) : priced.length === 0 ? (
            <p className="text-sm text-text-secondary">
              {nearby.length} market{nearby.length === 1 ? "" : "s"} near you, but none has a verified price for
              this item yet. Be the first to submit one!
            </p>
          ) : (
            <ol className="space-y-2">
              {priced.slice(0, 5).map((m, i) => (
                <li key={m.market_id} className="flex items-center justify-between bg-bg rounded-lg px-4 py-3">
                  <div className="flex items-center gap-3">
                    <span className="text-text-secondary font-mono text-sm w-4">{i + 1}</span>
                    <div>
                      <p className="font-medium text-sm">{m.name}</p>
                      <p className="text-text-secondary text-xs">
                        {m.km < 1 ? "under 1" : m.km.toFixed(1)} km away · {m.city}
                      </p>
                    </div>
                    {isMostlyDemo(m) ? (
                      <Badge className="bg-stable/15 text-stable border-stable/30">
                        <FlaskConical size={12} /> Demo data
                      </Badge>
                    ) : (
                      m.is_verified && <CheckCircle2 size={14} className="text-success" />
                    )}
                  </div>
                  <p className="font-semibold">{formatNaira(m.median_price!)}</p>
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </Card>
  );
}
