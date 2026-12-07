"use client";

import { Map, RefreshCw } from "lucide-react";
import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CumulativeAccessibilityChart } from "@/components/charts/CumulativeAccessibilityChart";
import { AreaGateAlerts } from "@/components/layout/AreaGateAlerts";
import { DataQualityBanner } from "@/components/layout/DataQualityBanner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useAccessibility, useAreaOverview } from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import { formatMetric } from "@/lib/utils";

const CATEGORY_LABELS: Record<string, string> = {
  healthcare: "Healthcare",
  education: "Education",
  grocery: "Grocery & Food",
  parks_recreation: "Parks & Recreation",
  public_transport: "Public Transport",
};

export function AccessibilityClient() {
  const { areas, validation, selectArea, retryAreas } = useSelectedArea();
  const isValid = validation.status === "valid";
  const areaId = isValid ? validation.area.area_id : null;

  const accQuery = useAccessibility(areaId, isValid);
  const overviewQuery = useAreaOverview(areaId, isValid);

  if (!isValid) {
    return (
      <AreaGateAlerts
        validation={validation}
        areas={areas}
        onSelectArea={selectArea}
        onRetry={retryAreas}
      />
    );
  }

  if (accQuery.isLoading) {
    return <Skeleton className="h-96 w-full rounded-xl" />;
  }

  if (accQuery.error || !accQuery.data) {
    return (
      <Alert variant="danger">
        <div className="flex items-center justify-between gap-4">
          <div>
            <AlertTitle>Failed to Load Accessibility Data</AlertTitle>
            <AlertDescription>
              {accQuery.error?.message ?? "Accessibility metrics are currently unavailable."}
            </AlertDescription>
          </div>
          <button
            type="button"
            onClick={() => void accQuery.refetch()}
            className="inline-flex items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      </Alert>
    );
  }

  const acc = accQuery.data;
  const categories = Object.entries(acc.by_category).map(([key, metrics]) => {
    const pct = metrics.pct_origins_with_access;
    return {
      key,
      label: CATEGORY_LABELS[key] ?? key,
      pctAccess: typeof pct === "number" && Number.isFinite(pct) ? pct : null,
      plotPct: typeof pct === "number" && Number.isFinite(pct) ? pct : 0,
      medianTime:
        typeof metrics.median_nearest_time_min === "number" &&
        Number.isFinite(metrics.median_nearest_time_min)
          ? metrics.median_nearest_time_min
          : null,
      mean15m:
        typeof metrics.mean_reachable_15m === "number" &&
        Number.isFinite(metrics.mean_reachable_15m)
          ? metrics.mean_reachable_15m
          : null,
    };
  });

  const snap = acc.poi_snapping_summary;
  const sens = acc.sensitivity_excluding_duplicate_candidates as {
    pois_included?: number;
    pois_excluded_as_candidates?: number;
    avg_reachable_pois?: Record<string, number>;
  } | null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-stone-900">
              Accessibility Analysis — {acc.name}
            </h1>
            <Badge variant="outline">{acc.walking_speed_kmh} km/h</Badge>
          </div>
          <p className="mt-1 text-sm text-stone-600">
            {validation.area.governorate} · {validation.area.admin_definition}
          </p>
        </div>
        <Link
          href={`/city-explorer?area=${encodeURIComponent(acc.area_id)}`}
          className="inline-flex items-center gap-2 rounded-lg border border-teal-700 bg-teal-700 px-3.5 py-2 text-xs font-medium text-white hover:bg-teal-800"
        >
          <Map className="h-4 w-4" />
          View Spatial Layers in City Explorer
        </Link>
      </div>

      <DataQualityBanner warnings={acc.warnings} />

      {acc.area_id === "obour_city" && (
        <Alert variant="warning">
          <AlertTitle>OSM Coverage &amp; Administrative Scope Caveat (Obour City)</AlertTitle>
          <AlertDescription>
            Analysis covers Qism EG1413 only (not the pending NUCA extent) with{" "}
            <strong>{snap.total_pois ?? "Unavailable"}</strong> mapped OSM POIs across{" "}
            <strong>
              {categories.filter((c) => (c.pctAccess ?? 0) > 0).length} of {categories.length}
            </strong>{" "}
            categories. Missing education or public transport POIs in OSM do not confirm real-world
            absence of services.
          </AlertDescription>
        </Alert>
      )}

      <section aria-label="Accessibility KPIs" className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <Card>
          <CardHeader className="pb-1.5">
            <CardTitle className="text-xs font-medium text-stone-500">5-Min Reachable POIs</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-stone-900">
              {formatMetric(acc.avg_reachable_pois_cumulative["5m"], { decimals: 2 })}
            </p>
            <p className="mt-1 text-[11px] text-stone-500">Cumulative mean per origin</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1.5">
            <CardTitle className="text-xs font-medium text-stone-500">10-Min Reachable POIs</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-stone-900">
              {formatMetric(acc.avg_reachable_pois_cumulative["10m"], { decimals: 2 })}
            </p>
            <p className="mt-1 text-[11px] text-stone-500">Includes 5-min reachable POIs</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1.5">
            <CardTitle className="text-xs font-medium text-stone-500">15-Min Reachable POIs</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-stone-900">
              {formatMetric(acc.avg_reachable_pois_cumulative["15m"], { decimals: 2 })}
            </p>
            <p className="mt-1 text-[11px] text-stone-500">Includes 5- &amp; 10-min POIs</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1.5">
            <CardTitle className="text-xs font-medium text-stone-500">Valid Origins</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-stone-900">
              {acc.valid_origins.toLocaleString("en-US")} / {acc.total_origins.toLocaleString("en-US")}
            </p>
            <p className="mt-1 text-[11px] text-stone-500">Snapped to pedestrian network</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1.5">
            <CardTitle className="text-xs font-medium text-stone-500">Zero-Access Origins (15m)</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-stone-900">
              {acc.origins_with_no_reachable_services.toLocaleString("en-US")}
            </p>
            <p className="mt-1 text-[11px] text-stone-500">0 mapped POIs within 15 min</p>
          </CardContent>
        </Card>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <CumulativeAccessibilityChart
          avgReachableCumulative={acc.avg_reachable_pois_cumulative}
          walkingSpeedKmh={acc.walking_speed_kmh}
          validOrigins={acc.valid_origins}
          originsWithNoReachableServices={acc.origins_with_no_reachable_services}
        />

        <Card>
          <CardHeader>
            <CardTitle>Category Reachability (% Valid Origins within 15 min)</CardTitle>
            <CardDescription>
              Share of valid origins reaching at least 1 mapped POI in each essential category
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={categories} layout="vertical" margin={{ top: 4, right: 24, left: 16, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" horizontal={false} />
                  <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: "#57534e" }} />
                  <YAxis type="category" dataKey="label" width={135} tick={{ fontSize: 11, fill: "#1c1917" }} />
                  <Tooltip
                    formatter={(_v, _n, item) => {
                      const p = item.payload as (typeof categories)[number];
                      return [
                        p.pctAccess === null
                          ? "Unavailable"
                          : `${formatMetric(p.pctAccess, { decimals: 2, suffix: "%" })}`,
                        "Origins with access",
                      ];
                    }}
                  />
                  <Bar dataKey="plotPct" radius={[0, 4, 4, 0]}>
                    {categories.map((c) => (
                      <Cell key={c.key} fill={c.pctAccess === null ? "#d6d3d1" : "#0369a1"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Category-Level Accessibility Breakdown</CardTitle>
          <CardDescription>
            Median nearest travel times remain <strong>Unavailable</strong> when no mapped POI in
            the category is reachable.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500">
                  <th className="py-2 pr-4 font-medium">Service Category</th>
                  <th className="py-2 pr-4 font-medium text-right">Origins with 15m Access</th>
                  <th className="py-2 pr-4 font-medium text-right">Median Nearest Time</th>
                  <th className="py-2 font-medium text-right">Mean Reachable (15m)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {categories.map((cat) => (
                  <tr key={cat.key}>
                    <td className="py-2.5 pr-4 font-medium text-stone-900">{cat.label}</td>
                    <td className="py-2.5 pr-4 text-right text-stone-700">
                      {formatMetric(cat.pctAccess, { decimals: 2, suffix: "%" })}
                    </td>
                    <td className="py-2.5 pr-4 text-right text-stone-700">
                      {formatMetric(cat.medianTime, { decimals: 2, suffix: " min" })}
                    </td>
                    <td className="py-2.5 text-right text-stone-700">
                      {formatMetric(cat.mean15m, { decimals: 2 })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>POI Network Snapping Summary</CardTitle>
            <CardDescription>
              Euclidean snapping up to configured max distance does not verify physical barriers
            </CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
            <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
              <p className="text-stone-500">Total POIs</p>
              <p className="mt-1 text-base font-semibold text-stone-900">
                {formatMetric(snap.total_pois, { decimals: 0 })}
              </p>
            </div>
            <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
              <p className="text-stone-500">Snapped POIs</p>
              <p className="mt-1 text-base font-semibold text-stone-900">
                {formatMetric(snap.snapped_pois, { decimals: 0 })}
              </p>
            </div>
            <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
              <p className="text-stone-500">Unsnapped POIs</p>
              <p className="mt-1 text-base font-semibold text-stone-900">
                {formatMetric(snap.unsnapped_pois, { decimals: 0 })}
              </p>
            </div>
            <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
              <p className="text-stone-500">Mean Snap Dist.</p>
              <p className="mt-1 text-base font-semibold text-stone-900">
                {formatMetric(snap.mean_snap_distance_m, { decimals: 2, suffix: " m" })}
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Duplicate-Candidate Sensitivity</CardTitle>
            <CardDescription>
              Recomputed cumulative POIs when conservative duplicate candidates are excluded
            </CardDescription>
          </CardHeader>
          <CardContent className="text-xs">
            {sens ? (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                  <p className="text-stone-500">POIs Included</p>
                  <p className="mt-1 text-base font-semibold text-stone-900">
                    {formatMetric(sens.pois_included, { decimals: 0 })}
                  </p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                  <p className="text-stone-500">Candidates Excl.</p>
                  <p className="mt-1 text-base font-semibold text-stone-900">
                    {formatMetric(sens.pois_excluded_as_candidates, { decimals: 0 })}
                  </p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                  <p className="text-stone-500">10m Sensitivity</p>
                  <p className="mt-1 text-base font-semibold text-stone-900">
                    {formatMetric(sens.avg_reachable_pois?.["10m"], { decimals: 2 })}
                  </p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                  <p className="text-stone-500">15m Sensitivity</p>
                  <p className="mt-1 text-base font-semibold text-stone-900">
                    {formatMetric(sens.avg_reachable_pois?.["15m"], { decimals: 2 })}
                  </p>
                </div>
              </div>
            ) : (
              <p className="text-stone-500">
                Duplicate-candidate sensitivity output is unavailable for {acc.name}.
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      {overviewQuery.data && (
        <p className="text-xs text-stone-500">
          Verified study area: {overviewQuery.data.area.admin_definition}
        </p>
      )}
    </div>
  );
}
