"use client";

import { Map } from "lucide-react";
import Link from "next/link";
import { AreaGateAlerts } from "@/components/layout/AreaGateAlerts";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useMlAvailability, useMlClusters, useMlExplainability, useAreaOverview } from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import {
  cityLabel,
  formatPercent,
  NOT_AVAILABLE,
  sparseFactorsNote,
} from "@/lib/presentation/labels";
import {
  neighborhoodTypesFromTables,
  walkabilityFactorBars,
} from "@/lib/presentation/neighborhoodTypes";
import type { NeighborhoodTypeSet } from "@/lib/presentation/neighborhoodTypes";
import type { MlProfile } from "@/types";

const PROFILE: MlProfile = "dimension_level";

export function NeighborhoodTypesClient() {
  const { areas, validation, selectArea, retryAreas } = useSelectedArea();
  const isValid = validation.status === "valid";
  const areaId = isValid ? validation.area.area_id : null;

  const availabilityQuery = useMlAvailability(areaId, isValid);
  const profileAvailable = Boolean(availabilityQuery.data?.available_profiles.includes(PROFILE));

  const overviewQuery = useAreaOverview(areaId, isValid);
  const sparseCategories = overviewQuery.data?.sparse_categories ?? [];

  const clustersQuery = useMlClusters(areaId, PROFILE, isValid && profileAvailable);
  const explainQuery = useMlExplainability(areaId, PROFILE, isValid && profileAvailable);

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

  const clusters = clustersQuery.data;
  const explainability = explainQuery.data;

  const typeSet: NeighborhoodTypeSet = clusters
    ? neighborhoodTypesFromTables(
        clusters.cluster_size_summary ?? [],
        explainability?.cluster_feature_profiles,
        validation.area.name
      )
    : { types: [], similar: false, similarNote: null };
  const { types, similar, similarNote } = typeSet;

  const rankingTable = explainability?.feature_distinction_ranking;
  const metricsTable = explainability?.feature_distinction_metrics;
  const factors =
    rankingTable && rankingTable.rows.length > 0
      ? walkabilityFactorBars(rankingTable, "normalized_separation_score")
      : metricsTable && metricsTable.rows.length > 0
        ? walkabilityFactorBars(metricsTable, "standardized_mean_difference")
        : [];

  const isLoading = availabilityQuery.isLoading || (profileAvailable && clustersQuery.isLoading);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-stone-900">Neighborhood types</h1>
          <p className="mt-1 text-sm text-stone-600">
            {isValid ? cityLabel(validation.area) : ""}
          </p>
        </div>
        {isValid && (
          <Link
            href={`/city-explorer?area=${encodeURIComponent(validation.area.area_id)}`}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-teal-800"
          >
            <Map className="h-4 w-4" aria-hidden="true" />
            See these on the map
          </Link>
        )}
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-40 w-full rounded-2xl" />
          <Skeleton className="h-40 w-full rounded-2xl" />
          <Skeleton className="h-40 w-full rounded-2xl" />
        </div>
      ) : types.length === 0 ? (
        <p className="text-sm text-stone-500">
          We don&apos;t have neighborhood types for this city yet. Try another city from the menu
          above.
        </p>
      ) : (
        <>
          {similar && similarNote && (
            <div className="rounded-xl border border-stone-200 bg-stone-50 px-4 py-3">
              <p className="text-sm font-medium text-stone-700">{similarNote}</p>
              <p className="mt-1 text-xs leading-relaxed text-stone-500">
                The groups below are only slightly different from each other. They describe how
                areas within the city compare, not official districts.
              </p>
            </div>
          )}
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {types.map((type) => (
              <div
                key={type.clusterLabel}
                className="flex h-full flex-col rounded-2xl border border-stone-200 bg-white p-5"
              >
                <div className="flex items-start gap-3">
                  <span
                    className="mt-0.5 h-8 w-8 shrink-0 rounded-lg"
                    style={{ backgroundColor: type.color }}
                    aria-hidden="true"
                  />
                  <h2 className="text-base font-semibold text-stone-900">{type.name}</h2>
                </div>
                <p className="mt-3 flex-1 text-sm leading-relaxed text-stone-600">{type.description}</p>
                {type.differences.length > 0 && (
                  <div className="mt-4 rounded-lg bg-stone-50 px-3 py-2">
                    <p className="text-xs font-semibold text-stone-600">How they differ</p>
                    <ul className="mt-1 space-y-0.5">
                      {type.differences.map((line) => (
                        <li key={line} className="text-xs text-stone-500">
                          {line}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                <p className="mt-4 text-xs font-medium text-stone-500">
                  {type.sharePct === null
                    ? NOT_AVAILABLE
                    : `${formatPercent(type.sharePct)} of the locations analysed`}
                </p>
              </div>
            ))}
          </div>
        </>
      )}

      {factors.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>What shapes walkability here</CardTitle>
            <CardDescription>
              The main things that make the biggest difference to how walkable this city is.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {factors.map((factor) => (
              <div key={factor.key}>
                <p className="text-sm font-medium text-stone-700">{factor.label}</p>
                <div className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-stone-100">
                  <div
                    className="h-full rounded-full bg-teal-700"
                    style={{ width: `${factor.widthPct}%` }}
                    aria-hidden="true"
                  />
                </div>
              </div>
            ))}
            {sparseCategories.length > 0 && (
              <p className="border-t border-stone-100 pt-3 text-xs leading-relaxed text-stone-500">
                {sparseFactorsNote(sparseCategories)}
              </p>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
