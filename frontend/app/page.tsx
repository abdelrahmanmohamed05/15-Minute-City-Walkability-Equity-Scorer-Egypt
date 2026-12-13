"use client";

import { ArrowRight, MapPin } from "lucide-react";
import Link from "next/link";
import { AreaGateAlerts } from "@/components/layout/AreaGateAlerts";
import { DataQualityBanner } from "@/components/layout/DataQualityBanner";
import { Skeleton } from "@/components/ui/skeleton";
import { useAreaOverviewsComparison } from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import { cityLabel, sparseCategoryGapLabel, walkabilityGrade } from "@/lib/presentation/labels";
import { site } from "@/lib/site";
import type { AreaSummary, AreaOverviewResponse } from "@/types";

function GradeChip({ score }: { score: number | null | undefined }) {
  const grade = walkabilityGrade(score);
  return (
    <span
      className="inline-flex items-center rounded-full px-2.5 py-1 text-xs font-semibold text-white"
      style={{ backgroundColor: grade.color }}
    >
      {grade.label}
    </span>
  );
}

function CityCard({
  area,
  overview,
  isLoading,
  isError,
}: {
  area: AreaSummary;
  overview: AreaOverviewResponse | undefined;
  isLoading: boolean;
  isError: boolean;
}) {
  const meanScore = overview?.walkability.mean_walkability_score ?? null;
  const grade = walkabilityGrade(meanScore);
  const sparseCategories = overview?.sparse_categories ?? [];

  return (
    <div className="flex h-full flex-col justify-between rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
      <div>
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2">
            <MapPin className="h-4 w-4 shrink-0 text-stone-400" aria-hidden="true" />
            <h3 className="text-base font-semibold text-stone-900">{cityLabel(area)}</h3>
          </div>
          {!isLoading && !isError && <GradeChip score={meanScore} />}
        </div>
        {isLoading ? (
          <Skeleton className="mt-4 h-10 w-full" />
        ) : isError ? (
          <p className="mt-4 text-sm text-stone-500">
            We couldn&apos;t load this city right now. Please try again in a moment.
          </p>
        ) : (
          <div className="mt-4 space-y-2">
            <p className="text-sm leading-relaxed text-stone-600">{grade.meaning}</p>
            {sparseCategories.length > 0 && (
              <p className="text-xs leading-relaxed text-stone-500">
                {sparseCategoryGapLabel(sparseCategories)}
              </p>
            )}
          </div>
        )}
      </div>
      <Link
        href={`/city-insights?area=${encodeURIComponent(area.area_id)}`}
        className="mt-6 inline-flex items-center gap-1.5 self-start rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800"
      >
        See city insights
        <ArrowRight className="h-4 w-4" aria-hidden="true" />
      </Link>
    </div>
  );
}

export default function HomePage() {
  const { areas, validation, selectArea, retryAreas } = useSelectedArea();

  const visibleAreas = areas.filter(
    (a) => a.is_active && a.boundary_status !== "pending_boundary"
  );
  const comparisons = useAreaOverviewsComparison(visibleAreas.map((a) => a.area_id));
  const warnings = comparisons.flatMap((res) => res.data?.warnings ?? []);

  return (
    <div className="space-y-10">
      <section className="mx-auto max-w-3xl pt-6 text-center sm:pt-12">
        <h1 className="text-3xl font-semibold tracking-tight text-stone-900 sm:text-4xl">
          How walkable is your city?
        </h1>
        <p className="mx-auto mt-4 max-w-2xl text-base leading-relaxed text-stone-600 sm:text-lg">
          {site.summary}
        </p>
      </section>

      {validation.status !== "valid" ? (
        <AreaGateAlerts
          validation={validation}
          areas={areas}
          onSelectArea={selectArea}
          onRetry={retryAreas}
        />
      ) : visibleAreas.length === 0 ? (
        <p className="text-center text-sm text-stone-500">
          No cities are available right now. Please try again in a moment.
        </p>
      ) : (
        <section aria-label="Cities" className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {visibleAreas.map((area, idx) => {
            const res = comparisons[idx];
            return (
              <CityCard
                key={area.area_id}
                area={area}
                overview={res?.data}
                isLoading={Boolean(res?.isLoading)}
                isError={Boolean(res?.isError)}
              />
            );
          })}
        </section>
      )}

      {validation.status === "valid" && <DataQualityBanner warnings={warnings} />}
    </div>
  );
}
