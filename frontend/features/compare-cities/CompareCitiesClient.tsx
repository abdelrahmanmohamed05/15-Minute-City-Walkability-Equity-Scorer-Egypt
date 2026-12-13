"use client";

import Link from "next/link";
import { AreaGateAlerts } from "@/components/layout/AreaGateAlerts";
import { DataQualityBanner } from "@/components/layout/DataQualityBanner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useAreaOverviewsComparison } from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import {
  cityLabel,
  formatCount,
  formatPercent,
  formatScore,
  NOT_AVAILABLE,
  NOT_ENOUGH_DATA,
  serviceCategoryLabel,
  walkabilityGrade,
} from "@/lib/presentation/labels";

function GradeCell({ score }: { score: number | null | undefined }) {
  const grade = walkabilityGrade(score);
  return (
    <div className="flex items-center gap-2">
      <span
        className="h-2.5 w-2.5 shrink-0 rounded-full"
        style={{ backgroundColor: grade.color }}
        aria-hidden="true"
      />
      <span className="font-medium text-stone-900">{formatScore(score)}</span>
      <span className="text-xs text-stone-500">{grade.label}</span>
    </div>
  );
}

export function CompareCitiesClient() {
  const { areas, validation, selectArea, retryAreas } = useSelectedArea();

  const visibleAreas = areas.filter(
    (a) => a.is_active && a.boundary_status !== "pending_boundary"
  );
  const comparisons = useAreaOverviewsComparison(visibleAreas.map((a) => a.area_id));

  if (validation.status !== "valid") {
    return (
      <AreaGateAlerts
        validation={validation}
        areas={areas}
        onSelectArea={selectArea}
        onRetry={retryAreas}
      />
    );
  }

  const anyError = comparisons.some((c) => c.isError);
  const anyLoading = comparisons.some((c) => c.isLoading);
  const warnings = comparisons.flatMap((c) => c.data?.warnings ?? []);
  // Only surfaced when at least one city has a category with no mapped places.
  const hasSparseCategories = comparisons.some((c) => (c.data?.sparse_categories ?? []).length > 0);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-stone-900">Compare cities</h1>
        <p className="mt-1 text-sm text-stone-600">
          See how walkability and access to everyday places compare between cities.
        </p>
      </div>

      {anyLoading ? (
        <Skeleton className="h-64 w-full rounded-2xl" />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Side by side</CardTitle>
            <CardDescription>
              {anyError
                ? "One city could not be loaded, so its row is shown as not available."
                : "Higher walkability and access mean more everyday places within a short walk."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-stone-200 text-xs text-stone-500">
                    <th className="py-2 pr-4 font-medium">City</th>
                    <th className="py-2 pr-4 font-medium">Walkability</th>
                    <th className="py-2 pr-4 font-medium text-right">Access to daily needs</th>
                    <th className="py-2 pr-4 font-medium text-right">
                      Average services reachable in 15 minutes
                    </th>
                    <th className="py-2 font-medium text-right">
                      Residents with no services within a 15-minute walk
                    </th>
                    {hasSparseCategories && (
                      <th className="py-2 pl-4 font-medium">{NOT_ENOUGH_DATA}</th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {visibleAreas.map((area, idx) => {
                    const res = comparisons[idx];
                    const ov = res?.data;
                    return (
                      <tr key={area.area_id}>
                        <td className="py-3 pr-4">
                          <div className="font-semibold text-stone-900">{cityLabel(area)}</div>
                          <Link
                            href={`/city-insights?area=${encodeURIComponent(area.area_id)}`}
                            className="text-xs text-teal-700 hover:underline"
                          >
                            View insights
                          </Link>
                        </td>
                        <td className="py-3 pr-4">
                          {ov ? <GradeCell score={ov.walkability.mean_walkability_score} /> : NOT_AVAILABLE}
                        </td>
                        <td className="py-3 pr-4 text-right text-stone-700">
                          {formatScore(ov?.equity.population_weighted_accessibility_score)}
                        </td>
                        <td className="py-3 pr-4 text-right text-stone-700">
                          {ov ? formatCount(ov.accessibility.avg_reachable_pois_cumulative["15m"]) : NOT_AVAILABLE}
                        </td>
                        <td className="py-3 text-right text-stone-700">
                          {formatPercent(ov?.equity.zero_access_population_pct)}
                        </td>
                        {hasSparseCategories && (
                          <td className="py-3 pl-4">
                            {ov && ov.sparse_categories.length > 0 ? (
                              <>
                                <span className="block text-xs font-medium text-stone-500">
                                  {NOT_ENOUGH_DATA}
                                </span>
                                <span className="block text-xs text-stone-400">
                                  {ov.sparse_categories.map(serviceCategoryLabel).join(", ")}
                                </span>
                              </>
                            ) : (
                              <span className="text-xs text-stone-400">—</span>
                            )}
                          </td>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      <DataQualityBanner warnings={warnings} />
    </div>
  );
}
