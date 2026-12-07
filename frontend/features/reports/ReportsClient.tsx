"use client";

import { Printer, RefreshCw } from "lucide-react";
import { AreaGateAlerts } from "@/components/layout/AreaGateAlerts";
import { DataQualityBanner } from "@/components/layout/DataQualityBanner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useAccessibility,
  useAreaOverviewsComparison,
  useEquity,
  useWalkability,
} from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import { formatMetric, formatPopulation } from "@/lib/utils";

export function ReportsClient() {
  const { areas, validation, selectedAreaId, selectArea, retryAreas } = useSelectedArea();
  const isValid = validation.status === "valid";
  const areaId = isValid ? validation.area.area_id : null;

  const activeAreas = areas.filter((a) => a.is_active);
  const pendingAreas = areas.filter((a) => !a.is_active);
  const comparisons = useAreaOverviewsComparison(activeAreas.map((a) => a.area_id));

  const wkQuery = useWalkability(areaId, isValid);
  const accQuery = useAccessibility(areaId, isValid);
  const eqQuery = useEquity(areaId, isValid);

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

  const failedCount = comparisons.filter((c) => c.isError).length;
  const reportDate = new Date().toISOString().slice(0, 10);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-stone-900">
              Analytical Reports &amp; Cross-Area Comparison
            </h1>
            <Badge variant="outline">Generated {reportDate}</Badge>
          </div>
          <p className="mt-1 text-sm text-stone-600">
            Selected area: <strong>{validation.area.name}</strong> ({validation.area.governorate})
          </p>
        </div>

        <button
          type="button"
          onClick={() => window.print()}
          className="print:hidden inline-flex items-center gap-2 rounded-lg border border-teal-700 bg-teal-700 px-3.5 py-2 text-xs font-medium text-white hover:bg-teal-800"
        >
          <Printer className="h-4 w-4" />
          Print / Save PDF
        </button>
      </div>

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Three-Area Verified Comparison</CardTitle>
              <CardDescription>
                Compare alongside administrative scope and OSM completeness; do not rank areas on
                incomplete metrics.
              </CardDescription>
            </div>
            {failedCount > 0 && (
              <Badge variant="warning">
                Partial ({comparisons.length - failedCount}/{comparisons.length} loaded)
              </Badge>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          {failedCount > 0 && (
            <Alert variant="warning">
              <AlertTitle>Incomplete Comparison</AlertTitle>
              <AlertDescription>
                {failedCount} study area{failedCount > 1 ? "s" : ""} failed to load. Successful
                areas remain visible below.
              </AlertDescription>
            </Alert>
          )}

          <div className="overflow-x-auto print:overflow-visible">
            <table className="report-comparison-table w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500">
                  <th className="py-2 pr-3 font-medium">Study Area</th>
                  <th className="py-2 pr-3 font-medium text-right">Walkability (0–100)</th>
                  <th className="py-2 pr-3 font-medium text-right">Network Density (0–100)</th>
                  <th className="py-2 pr-3 font-medium text-right">15m POIs (mean)</th>
                  <th className="py-2 pr-3 font-medium text-right">Pop-Wtd Acc. (0–100)</th>
                  <th className="py-2 pr-3 font-medium text-right">Zero-Access (%)</th>
                  <th className="py-2 pr-3 font-medium text-right">Gini</th>
                  <th className="py-2 pr-3 font-medium text-right">Std Theil T</th>
                  <th className="py-2 font-medium text-right">Cond. Theil (&gt;0)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {activeAreas.map((area, idx) => {
                  const res = comparisons[idx];
                  if (res?.isLoading) {
                    return (
                      <tr key={area.area_id}>
                        <td className="py-3 pr-3 font-medium">{area.name}</td>
                        <td colSpan={8} className="py-3">
                          <Skeleton className="h-4 w-full" />
                        </td>
                      </tr>
                    );
                  }
                  if (res?.isError || !res?.data) {
                    return (
                      <tr key={area.area_id} className="bg-rose-50/40">
                        <td className="py-3 pr-3 font-medium">{area.name}</td>
                        <td colSpan={7} className="py-3 text-rose-800">
                          Failed to load: {res?.error?.message ?? "Request failed"}
                        </td>
                        <td className="py-3 text-right">
                          <button
                            type="button"
                            onClick={res?.refetch}
                            className="print:hidden inline-flex items-center gap-1 rounded border border-rose-300 bg-white px-2 py-1 text-[11px] font-medium text-rose-800"
                          >
                            <RefreshCw className="h-3 w-3" />
                            Retry
                          </button>
                        </td>
                      </tr>
                    );
                  }
                  const ov = res.data;
                  return (
                    <tr
                      key={area.area_id}
                      className={area.area_id === selectedAreaId ? "bg-teal-50/50" : undefined}
                    >
                      <td className="py-2.5 pr-3">
                        <div className="font-semibold text-stone-900">{area.name}</div>
                        <div className="text-[11px] text-stone-500">{area.admin_definition}</div>
                      </td>
                      <td className="py-2.5 pr-3 text-right font-medium text-stone-900">
                        {formatMetric(ov.walkability.mean_walkability_score, { decimals: 2 })}
                      </td>
                      <td className="py-2.5 pr-3 text-right text-stone-700">
                        {formatMetric(ov.walkability.dimension_averages.network_density, { decimals: 2 })}
                      </td>
                      <td className="py-2.5 pr-3 text-right text-stone-700">
                        {formatMetric(ov.accessibility.avg_reachable_pois_cumulative["15m"], { decimals: 2 })}
                      </td>
                      <td className="py-2.5 pr-3 text-right text-stone-700">
                        {formatMetric(ov.equity.population_weighted_accessibility_score, { decimals: 2 })}
                      </td>
                      <td className="py-2.5 pr-3 text-right text-stone-700">
                        {formatMetric(ov.equity.zero_access_population_pct, { decimals: 2, suffix: "%" })}
                      </td>
                      <td className="py-2.5 pr-3 text-right text-stone-700">
                        {formatMetric(ov.equity.gini_accessibility_score, { decimals: 4 })}
                      </td>
                      <td className="py-2.5 pr-3 text-right font-medium text-teal-900">
                        {formatMetric(ov.equity.standard_theil_t, { decimals: 4 })}
                      </td>
                      <td className="py-2.5 text-right text-stone-600">
                        {formatMetric(ov.equity.theil_positive_access_only, { decimals: 4 })}
                      </td>
                    </tr>
                  );
                })}
                {pendingAreas.map((p) => (
                  <tr key={p.area_id} className="bg-stone-50/70 text-stone-500">
                    <td className="py-2.5 pr-3 font-medium">{p.name}</td>
                    <td colSpan={8} className="py-2.5 text-[11px]">
                      Pending Boundary — {p.admin_definition}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {wkQuery.isLoading || accQuery.isLoading || eqQuery.isLoading ? (
        <Skeleton className="h-64 w-full rounded-xl" />
      ) : wkQuery.error || accQuery.error || eqQuery.error ? (
        <Alert variant="danger">
          <AlertTitle>Selected-Area Detailed Report Unavailable</AlertTitle>
          <AlertDescription>
            {(wkQuery.error || accQuery.error || eqQuery.error)?.message}
          </AlertDescription>
        </Alert>
      ) : wkQuery.data && accQuery.data && eqQuery.data ? (
        <div className="space-y-6">
          <DataQualityBanner warnings={eqQuery.data.warnings} />

          <Card>
            <CardHeader>
              <CardTitle>Detailed Area Report — {validation.area.name}</CardTitle>
              <CardDescription>
                {validation.area.admin_definition} · Verified area:{" "}
                {formatMetric(validation.area.area_sqkm, { decimals: 2, suffix: " km²" })}
              </CardDescription>
            </CardHeader>
            <CardContent className="grid grid-cols-1 gap-4 text-xs md:grid-cols-3">
              <div className="rounded-lg border border-stone-200 p-4">
                <h4 className="font-semibold text-stone-900">Phase 4 Walkability</h4>
                <dl className="mt-2 space-y-1.5">
                  <div className="flex justify-between">
                    <dt className="text-stone-500">Mean Score</dt>
                    <dd className="font-medium">
                      {formatMetric(wkQuery.data.mean_walkability_score, { decimals: 2 })}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-stone-500">Median Score</dt>
                    <dd className="font-medium">
                      {formatMetric(wkQuery.data.median_walkability_score, { decimals: 2 })}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-stone-500">Completeness</dt>
                    <dd className="font-medium">
                      {formatMetric(wkQuery.data.score_completeness_pct, { decimals: 2, suffix: "%" })}
                    </dd>
                  </div>
                </dl>
              </div>

              <div className="rounded-lg border border-stone-200 p-4">
                <h4 className="font-semibold text-stone-900">Phase 3 Accessibility</h4>
                <dl className="mt-2 space-y-1.5">
                  <div className="flex justify-between">
                    <dt className="text-stone-500">5-Min Cumulative POIs</dt>
                    <dd className="font-medium">
                      {formatMetric(accQuery.data.avg_reachable_pois_cumulative["5m"], { decimals: 2 })}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-stone-500">10-Min Cumulative POIs</dt>
                    <dd className="font-medium">
                      {formatMetric(accQuery.data.avg_reachable_pois_cumulative["10m"], { decimals: 2 })}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-stone-500">15-Min Cumulative POIs</dt>
                    <dd className="font-medium">
                      {formatMetric(accQuery.data.avg_reachable_pois_cumulative["15m"], { decimals: 2 })}
                    </dd>
                  </div>
                </dl>
              </div>

              <div className="rounded-lg border border-stone-200 p-4">
                <h4 className="font-semibold text-stone-900">Phase 5 Spatial Equity</h4>
                <dl className="mt-2 space-y-1.5">
                  <div className="flex justify-between">
                    <dt className="text-stone-500">Valid Allocated Pop.</dt>
                    <dd className="font-medium">
                      {formatPopulation(eqQuery.data.valid_allocated_population)}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-stone-500">Gini (Accessibility)</dt>
                    <dd className="font-medium">
                      {formatMetric(eqQuery.data.gini_accessibility_score, { decimals: 4 })}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-stone-500">Standard Theil T</dt>
                    <dd className="font-medium">
                      {formatMetric(eqQuery.data.standard_theil_t, { decimals: 4 })}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-stone-500">Cond. Theil (v_i &gt; 0)</dt>
                    <dd className="font-medium">
                      {formatMetric(eqQuery.data.theil_positive_access_only, { decimals: 4 })}
                    </dd>
                  </div>
                </dl>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Data Sources, Methodology &amp; Limitations</CardTitle>
            </CardHeader>
            <CardContent className="space-y-1.5 text-xs text-stone-600">
              <p>
                • <strong>Street Network &amp; POIs:</strong> OpenStreetMap (ODbL 1.0), filtered for
                pedestrian-eligible edges at 4.8 km/h; Euclidean POI snapping up to 100 m.
              </p>
              <p>
                • <strong>Boundaries:</strong> geoBoundaries EGY ADM2 (CC BY 4.0) cross-referenced
                with HDX/OCHA COD-AB.
              </p>
              <p>
                • <strong>Population:</strong> {eqQuery.data.population_source} (
                {eqQuery.data.population_reference_year}, CC BY 4.0) allocated via area-weighted
                Voronoi catchments; unassigned population is excluded from the valid denominator.
              </p>
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
