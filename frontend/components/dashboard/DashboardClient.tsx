"use client";

import { AlertCircle, Map, RefreshCw } from "lucide-react";
import Link from "next/link";
import { CumulativeAccessibilityChart } from "@/components/charts/CumulativeAccessibilityChart";
import { WalkabilityDimensionsChart } from "@/components/charts/WalkabilityDimensionsChart";
import { AreaComparisonTable } from "@/components/dashboard/AreaComparisonTable";
import { EquityOverviewPanel } from "@/components/dashboard/EquityOverviewPanel";
import { DataQualityBanner } from "@/components/layout/DataQualityBanner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useAccessibility,
  useAreaOverview,
  useEquity,
  useWalkability,
} from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import { formatMetric } from "@/lib/utils";
import { ApiError } from "@/services/api";

function DashboardSkeleton() {
  return (
    <div className="space-y-6" aria-label="Loading dashboard">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {Array.from({ length: 6 }).map((_, i) => (
          <Card key={i}>
            <CardHeader className="pb-2">
              <Skeleton className="h-3.5 w-28" />
            </CardHeader>
            <CardContent>
              <Skeleton className="h-7 w-20" />
              <Skeleton className="mt-2 h-3 w-32" />
            </CardContent>
          </Card>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Skeleton className="h-80 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
      <Skeleton className="h-64 w-full rounded-xl" />
    </div>
  );
}

export function DashboardClient() {
  const { areas, validation, selectedAreaId, selectArea, retryAreas } = useSelectedArea();

  const isValidArea = validation.status === "valid";
  const activeId = isValidArea ? validation.area.area_id : null;

  const overviewQuery = useAreaOverview(activeId, isValidArea);
  const walkabilityQuery = useWalkability(activeId, isValidArea);
  const accessibilityQuery = useAccessibility(activeId, isValidArea);
  const equityQuery = useEquity(activeId, isValidArea);

  if (validation.status === "loading") {
    return <DashboardSkeleton />;
  }

  if (validation.status === "error") {
    return (
      <Alert variant="danger">
        <div className="flex items-start justify-between gap-4">
          <div>
            <AlertTitle>Unable to Load Study Areas</AlertTitle>
            <AlertDescription>
              The frontend could not fetch the configured Egyptian study areas from the backend
              API.
            </AlertDescription>
          </div>
          <button
            type="button"
            onClick={retryAreas}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      </Alert>
    );
  }

  if (validation.status === "invalid") {
    const firstActive = areas.find((a) => a.is_active);
    return (
      <Alert variant="warning">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <AlertTitle>Unknown Study Area: &ldquo;{validation.requestedAreaId}&rdquo;</AlertTitle>
            <AlertDescription>
              This area ID is not configured in the backend. Select a valid active study area to
              view walkability and equity analytics.
            </AlertDescription>
          </div>
          {firstActive && (
            <button
              type="button"
              onClick={() => selectArea(firstActive.area_id)}
              className="rounded-md border border-amber-300 bg-white px-3 py-1.5 text-xs font-medium text-amber-900 hover:bg-amber-50"
            >
              Switch to {firstActive.name}
            </button>
          )}
        </div>
      </Alert>
    );
  }

  if (validation.status === "pending_boundary") {
    const firstActive = areas.find((a) => a.is_active);
    return (
      <div className="space-y-6">
        <Alert variant="warning">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <AlertTitle>
                {validation.area.name} ({validation.area.area_id}) — Pending Boundary
              </AlertTitle>
              <AlertDescription>
                {validation.area.admin_definition}. This area has no verified administrative
                boundary or Phase 2–5 processed outputs yet (`409 AREA_PENDING`). No metrics are
                fabricated.
              </AlertDescription>
            </div>
            {firstActive && (
              <button
                type="button"
                onClick={() => selectArea(firstActive.area_id)}
                className="rounded-md border border-amber-300 bg-white px-3 py-1.5 text-xs font-medium text-amber-900 hover:bg-amber-50"
              >
                View {firstActive.name}
              </button>
            )}
          </div>
        </Alert>
        <AreaComparisonTable
          areas={areas}
          selectedAreaId={selectedAreaId}
          onSelectArea={selectArea}
        />
      </div>
    );
  }

  const isLoading =
    overviewQuery.isLoading ||
    walkabilityQuery.isLoading ||
    accessibilityQuery.isLoading ||
    equityQuery.isLoading;

  if (isLoading) {
    return <DashboardSkeleton />;
  }

  const primaryError =
    overviewQuery.error ||
    walkabilityQuery.error ||
    accessibilityQuery.error ||
    equityQuery.error;

  if (primaryError) {
    const apiErr = primaryError instanceof ApiError ? primaryError : null;
    return (
      <Alert variant="danger">
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <AlertTitle>
                {apiErr ? `${apiErr.errorCode} (HTTP ${apiErr.status})` : "Failed to Load Analytics"}
              </AlertTitle>
              <AlertDescription>{primaryError.message}</AlertDescription>
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              void overviewQuery.refetch();
              void walkabilityQuery.refetch();
              void accessibilityQuery.refetch();
              void equityQuery.refetch();
            }}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      </Alert>
    );
  }

  const overview = overviewQuery.data;
  const walkability = walkabilityQuery.data;
  const accessibility = accessibilityQuery.data;
  const equity = equityQuery.data;

  if (!overview || !walkability || !accessibility || !equity) {
    return (
      <Alert variant="info">
        <AlertTitle>No Analytics Available</AlertTitle>
        <AlertDescription>
          Processed datasets for this study area are currently empty or unavailable.
        </AlertDescription>
      </Alert>
    );
  }

  const kpis = [
    {
      label: "Mean Walkability Score",
      value: formatMetric(walkability.mean_walkability_score, { decimals: 2 }),
      sub: "0–100 scale (complete origins)",
    },
    {
      label: "Median Walkability Score",
      value: formatMetric(walkability.median_walkability_score, { decimals: 2 }),
      sub: `Range ${formatMetric(walkability.min_walkability_score, { decimals: 1 })}–${formatMetric(walkability.max_walkability_score, { decimals: 1 })}`,
    },
    {
      label: "Score Completeness",
      value: formatMetric(walkability.score_completeness_pct, { decimals: 2, suffix: "%" }),
      sub: `${walkability.complete_score_origins.toLocaleString("en-US")} / ${walkability.total_origins.toLocaleString("en-US")} origins`,
    },
    {
      label: "15-Min Reachable POIs",
      value: formatMetric(accessibility.avg_reachable_pois_cumulative["15m"], { decimals: 2 }),
      sub: `Cumulative mean (${accessibility.walking_speed_kmh} km/h)`,
    },
    {
      label: "Pop-Weighted Walkability",
      value: formatMetric(equity.population_weighted_walkability_score, { decimals: 2 }),
      sub: `Unweighted: ${formatMetric(equity.unweighted_origin_walkability_score, { decimals: 2 })}`,
    },
    {
      label: "Gini Accessibility Score",
      value: formatMetric(equity.gini_accessibility_score, { decimals: 4 }),
      sub: `Std Theil T: ${formatMetric(equity.standard_theil_t, { decimals: 4 })}`,
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight text-stone-900">
              {overview.area.name}
            </h1>
            {overview.area.arabic_name && (
              <span className="text-base text-stone-500" dir="rtl">
                {overview.area.arabic_name}
              </span>
            )}
            <Badge variant="success">{overview.area.boundary_status}</Badge>
          </div>
          <p className="mt-1 text-sm text-stone-600">
            {overview.area.governorate} · {overview.area.admin_definition}
            {overview.area.area_sqkm !== null &&
              ` · ${formatMetric(overview.area.area_sqkm, { decimals: 2, suffix: " km²" })}`}
          </p>
        </div>
        <Link
          href={`/city-explorer?area=${encodeURIComponent(overview.area.area_id)}`}
          className="inline-flex items-center gap-2 rounded-lg border border-teal-700 bg-teal-700 px-3.5 py-2 text-xs font-medium text-white shadow-2xs hover:bg-teal-800"
        >
          <Map className="h-4 w-4" />
          Open City Explorer Map
        </Link>
      </div>

      <DataQualityBanner warnings={overview.warnings} />

      <section aria-label="Key performance indicators" className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {kpis.map((kpi) => (
          <Card key={kpi.label}>
            <CardHeader className="pb-1.5">
              <CardTitle className="text-xs font-medium text-stone-500">{kpi.label}</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-2xl font-bold tracking-tight text-stone-900">{kpi.value}</p>
              <p className="mt-1 text-[11px] text-stone-500">{kpi.sub}</p>
            </CardContent>
          </Card>
        ))}
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <WalkabilityDimensionsChart
          dimensionAverages={walkability.dimension_averages}
          dimensionWeights={walkability.dimension_weights}
          infrastructureExcluded={walkability.infrastructure_excluded_from_composite}
          infrastructureDiagnostic={walkability.infrastructure_diagnostic}
        />
        <CumulativeAccessibilityChart
          avgReachableCumulative={accessibility.avg_reachable_pois_cumulative}
          walkingSpeedKmh={accessibility.walking_speed_kmh}
          validOrigins={accessibility.valid_origins}
          originsWithNoReachableServices={accessibility.origins_with_no_reachable_services}
        />
      </div>

      <EquityOverviewPanel equity={equity} />

      <AreaComparisonTable
        areas={areas}
        selectedAreaId={selectedAreaId}
        onSelectArea={selectArea}
      />
    </div>
  );
}
