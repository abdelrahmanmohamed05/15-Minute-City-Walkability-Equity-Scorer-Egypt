"use client";

import { RefreshCw } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useAreaOverviewsComparison } from "@/hooks/useApiQueries";
import { formatMetric } from "@/lib/utils";
import type { AreaSummary } from "@/types";

export function AreaComparisonTable({
  areas,
  selectedAreaId,
  onSelectArea,
}: {
  areas: AreaSummary[];
  selectedAreaId: string | null;
  onSelectArea: (areaId: string) => void;
}) {
  const activeAreas = areas.filter((a) => a.is_active);
  const pendingAreas = areas.filter((a) => !a.is_active);
  const comparisons = useAreaOverviewsComparison(activeAreas.map((a) => a.area_id));

  const failedCount = comparisons.filter((c) => c.isError).length;
  const isPartialFailure = failedCount > 0 && failedCount < comparisons.length;

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>Cross-Area Comparison</CardTitle>
            <CardDescription>
              Independent live comparison across active Egyptian study areas (compare alongside
              administrative scope &amp; OSM completeness)
            </CardDescription>
          </div>
          {isPartialFailure && (
            <Badge variant="warning">
              Partial comparison ({comparisons.length - failedCount}/{comparisons.length} loaded)
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {failedCount > 0 && (
          <Alert variant="warning">
            <AlertTitle>Incomplete Comparison</AlertTitle>
            <AlertDescription>
              {failedCount} study area{failedCount > 1 ? "s" : ""} failed to load. Remaining areas
              are shown independently below.
            </AlertDescription>
          </Alert>
        )}

        <div className="overflow-x-auto">
          <table className="w-full min-w-[780px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-stone-200 text-stone-500">
                <th className="py-2.5 pr-3 font-medium">Study Area</th>
                <th className="py-2.5 pr-3 font-medium">Scope &amp; Caveats</th>
                <th className="py-2.5 pr-3 font-medium text-right">Mean Walkability</th>
                <th className="py-2.5 pr-3 font-medium text-right">Completeness</th>
                <th className="py-2.5 pr-3 font-medium text-right">15m Avg POIs</th>
                <th className="py-2.5 pr-3 font-medium text-right">Pop-Wtd Walkability</th>
                <th className="py-2.5 pr-3 font-medium text-right">Gini</th>
                <th className="py-2.5 pr-3 font-medium text-right">Std Theil T</th>
                <th className="py-2.5 font-medium text-right">Cond. Theil (&gt;0)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {activeAreas.map((area, idx) => {
                const res = comparisons[idx];
                const isSelected = area.area_id === selectedAreaId;

                if (res?.isLoading) {
                  return (
                    <tr key={area.area_id}>
                      <td className="py-3 pr-3 font-medium text-stone-900">{area.name}</td>
                      <td colSpan={8} className="py-3">
                        <Skeleton className="h-4 w-full" />
                      </td>
                    </tr>
                  );
                }

                if (res?.isError || !res?.data) {
                  return (
                    <tr key={area.area_id} className="bg-rose-50/40">
                      <td className="py-3 pr-3 font-medium text-stone-900">{area.name}</td>
                      <td colSpan={7} className="py-3 text-rose-800">
                        Failed to load overview: {res?.error?.message ?? "Request failed"}
                      </td>
                      <td className="py-3 text-right">
                        <button
                          type="button"
                          onClick={res?.refetch}
                          className="inline-flex items-center gap-1 rounded border border-rose-300 bg-white px-2 py-1 text-[11px] font-medium text-rose-800 hover:bg-rose-50"
                        >
                          <RefreshCw className="h-3 w-3" />
                          Retry
                        </button>
                      </td>
                    </tr>
                  );
                }

                const ov = res.data;
                const obourWarn = ov.warnings.find(
                  (w) => w.code === "OBOUR_QISM_SCOPE_AND_OSM_SPARSITY"
                );

                return (
                  <tr
                    key={area.area_id}
                    className={isSelected ? "bg-teal-50/50" : "hover:bg-stone-50"}
                  >
                    <td className="py-3 pr-3">
                      <button
                        type="button"
                        onClick={() => onSelectArea(area.area_id)}
                        className="font-semibold text-teal-800 hover:underline"
                      >
                        {area.name}
                      </button>
                      <div className="text-[11px] text-stone-500">{area.governorate}</div>
                    </td>
                    <td className="max-w-xs py-3 pr-3 text-[11px] text-stone-600">
                      <div>{area.admin_definition}</div>
                      {obourWarn && (
                        <Badge variant="danger" className="mt-1 text-[10px]">
                          EG1413 Qism · Sparse OSM
                        </Badge>
                      )}
                    </td>
                    <td className="py-3 pr-3 text-right font-medium text-stone-900">
                      {formatMetric(ov.walkability.mean_walkability_score, { decimals: 2 })}
                    </td>
                    <td className="py-3 pr-3 text-right text-stone-700">
                      {formatMetric(ov.walkability.score_completeness_pct, {
                        decimals: 1,
                        suffix: "%",
                      })}
                    </td>
                    <td className="py-3 pr-3 text-right text-stone-700">
                      {formatMetric(ov.accessibility.avg_reachable_pois_cumulative["15m"], {
                        decimals: 2,
                      })}
                    </td>
                    <td className="py-3 pr-3 text-right text-stone-700">
                      {formatMetric(ov.equity.population_weighted_walkability_score, {
                        decimals: 2,
                      })}
                    </td>
                    <td className="py-3 pr-3 text-right text-stone-700">
                      {formatMetric(ov.equity.gini_accessibility_score, { decimals: 4 })}
                    </td>
                    <td className="py-3 pr-3 text-right font-medium text-teal-900">
                      {formatMetric(ov.equity.standard_theil_t, { decimals: 4 })}
                    </td>
                    <td className="py-3 text-right text-stone-600">
                      {formatMetric(ov.equity.theil_positive_access_only, { decimals: 4 })}
                    </td>
                  </tr>
                );
              })}

              {pendingAreas.map((pending) => (
                <tr key={pending.area_id} className="bg-stone-50/70 text-stone-500">
                  <td className="py-3 pr-3 font-medium">
                    {pending.name}
                    <div className="text-[11px]">{pending.governorate}</div>
                  </td>
                  <td colSpan={8} className="py-3 text-[11px]">
                    <Badge variant="outline" className="mr-2">
                      Pending Boundary
                    </Badge>
                    {pending.admin_definition} — excluded until verified boundary &amp; Phase 2–5
                    outputs are available.
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}
