"use client";

import { Printer } from "lucide-react";
import { AreaGateAlerts } from "@/components/layout/AreaGateAlerts";
import { DataQualityBanner } from "@/components/layout/DataQualityBanner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useAccessibility, useAreaOverview, useEquity, useWalkability } from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import {
  cityLabel,
  fairnessOfAccess,
  formatCount,
  formatPercent,
  formatScore,
  NOT_AVAILABLE,
  NOT_ENOUGH_DATA,
  serviceCategoryLabel,
  SPARSE_SCORE_NOTE,
  walkabilityGrade,
} from "@/lib/presentation/labels";

function SummaryRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-stone-100 py-2 last:border-b-0">
      <dt className="text-sm text-stone-500">{label}</dt>
      <dd className="text-sm font-semibold text-stone-900">{value}</dd>
    </div>
  );
}

export function ReportsClient() {
  const { areas, validation, selectArea, retryAreas } = useSelectedArea();
  const isValid = validation.status === "valid";
  const areaId = isValid ? validation.area.area_id : null;

  const overviewQuery = useAreaOverview(areaId, isValid);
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

  if (wkQuery.isLoading || accQuery.isLoading || eqQuery.isLoading) {
    return <Skeleton className="h-96 w-full rounded-2xl" />;
  }

  if (wkQuery.error || accQuery.error || eqQuery.error || !wkQuery.data || !accQuery.data || !eqQuery.data) {
    return (
      <Alert variant="info">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <AlertTitle>We can&apos;t load this city right now</AlertTitle>
            <AlertDescription>Please try again in a moment.</AlertDescription>
          </div>
          <button
            type="button"
            onClick={() => {
              void wkQuery.refetch();
              void accQuery.refetch();
              void eqQuery.refetch();
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-medium text-stone-800 hover:bg-stone-50"
          >
            Try again
          </button>
        </div>
      </Alert>
    );
  }

  const wk = wkQuery.data;
  const acc = accQuery.data;
  const eq = eqQuery.data;
  const area = overviewQuery.data?.area ?? validation.area;
  const grade = walkabilityGrade(wk.mean_walkability_score);
  const fairness = fairnessOfAccess(eq.gini_accessibility_score);
  const reportDate = new Date().toISOString().slice(0, 10);
  const sparseCategories = overviewQuery.data?.sparse_categories ?? [];
  const sparseKeySet = new Set(sparseCategories);

  const categoryRows = Object.entries(acc.by_category).map(([key, metrics]) => ({
    key,
    label: serviceCategoryLabel(key),
    sparse: sparseKeySet.has(key),
    pct: typeof metrics.pct_origins_with_access === "number" ? metrics.pct_origins_with_access : null,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-stone-900">
            Download city summary
          </h1>
          <p className="mt-1 text-sm text-stone-600">
            A one-page summary for {cityLabel(area)} you can print or save as a PDF.
          </p>
        </div>
        <button
          type="button"
          onClick={() => window.print()}
          className="print:hidden inline-flex items-center gap-2 rounded-lg bg-teal-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-teal-800"
        >
          <Printer className="h-4 w-4" aria-hidden="true" />
          Print or save as PDF
        </button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>{cityLabel(area)}</CardTitle>
          <CardDescription>Summary prepared {reportDate}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="flex items-center gap-5">
            <div
              className="flex h-20 w-20 shrink-0 flex-col items-center justify-center rounded-2xl text-white"
              style={{ backgroundColor: grade.color }}
            >
              <span className="text-2xl font-bold leading-none">
                {formatScore(wk.mean_walkability_score)}
              </span>
              <span className="mt-0.5 text-[10px] font-medium opacity-90">out of 100</span>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-stone-500">Walkability</p>
              <p className="mt-1 text-xl font-semibold text-stone-900">{grade.label}</p>
              <p className="mt-1 max-w-md text-sm text-stone-600">{grade.meaning}</p>
              {sparseCategories.length > 0 && (
                <p className="mt-2 max-w-md text-xs leading-relaxed text-stone-500">
                  {SPARSE_SCORE_NOTE}
                </p>
              )}
            </div>
          </div>

          <div>
            <h3 className="text-sm font-semibold text-stone-900">Getting around</h3>
            <dl className="mt-2">
              <SummaryRow
                label="Average services reachable in 5 minutes"
                value={formatCount(acc.avg_reachable_pois_cumulative["5m"])}
              />
              <SummaryRow
                label="Average services reachable in 10 minutes"
                value={formatCount(acc.avg_reachable_pois_cumulative["10m"])}
              />
              <SummaryRow
                label="Average services reachable in 15 minutes"
                value={formatCount(acc.avg_reachable_pois_cumulative["15m"])}
              />
            </dl>
          </div>

          <div>
            <h3 className="text-sm font-semibold text-stone-900">Who has access</h3>
            <dl className="mt-2">
              <SummaryRow
                label="Residents with no services within a 15-minute walk"
                value={`${formatPercent(eq.zero_access_population_pct)} (${formatCount(eq.zero_access_population)} residents)`}
              />
              <SummaryRow
                label="Residents with limited access"
                value={`${formatPercent(eq.low_accessibility_population_pct)} (${formatCount(eq.low_accessibility_population)} residents)`}
              />
              <SummaryRow label="Fairness of access" value={fairness.label} />
              <SummaryRow
                label="Residents counted"
                value={formatCount(eq.valid_allocated_population)}
              />
            </dl>
            <p className="mt-2 text-sm text-stone-600">{fairness.sentence}</p>
          </div>

          <div>
            <h3 className="text-sm font-semibold text-stone-900">Everyday places in 15 minutes</h3>
            <dl className="mt-2">
              {categoryRows.map((row) => (
                <SummaryRow
                  key={row.key}
                  label={row.label}
                  value={
                    row.sparse
                      ? NOT_ENOUGH_DATA
                      : row.pct === null
                        ? NOT_AVAILABLE
                        : formatPercent(row.pct)
                  }
                />
              ))}
            </dl>
          </div>
        </CardContent>
      </Card>

      <section className="rounded-2xl border border-stone-200 bg-white p-6">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Data credits</h2>
        <p className="mt-3 text-sm text-stone-700">
          Map data © OpenStreetMap contributors (ODbL). Population estimates: WorldPop (CC BY 4.0).
          City boundaries: geoBoundaries (CC BY 4.0).
        </p>
      </section>

      <DataQualityBanner warnings={[...wk.warnings, ...acc.warnings, ...eq.warnings]} />
    </div>
  );
}
