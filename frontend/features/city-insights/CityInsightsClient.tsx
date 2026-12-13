"use client";

import { Bus, GraduationCap, HeartPulse, Info, Map, ShoppingBasket, Trees } from "lucide-react";
import Link from "next/link";
import type { ComponentType } from "react";
import { CumulativeAccessibilityChart } from "@/components/charts/CumulativeAccessibilityChart";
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
  NOT_ENOUGH_MAP_DATA,
  serviceCategoryColor,
  serviceCategoryLabel,
  SERVICE_CATEGORY_META,
  SPARSE_SCORE_NOTE,
  sparseCategoryNote,
  walkabilityGrade,
} from "@/lib/presentation/labels";

const CATEGORY_ICONS: Record<string, ComponentType<{ className?: string }>> = {
  healthcare: HeartPulse,
  education: GraduationCap,
  grocery: ShoppingBasket,
  parks: Trees,
  transport: Bus,
};

function inTenPhrase(pct: number | null | undefined): string | null {
  if (typeof pct !== "number" || !Number.isFinite(pct)) return null;
  const n = Math.round(pct / 10);
  if (n >= 1 && n <= 9) return `${n} in 10`;
  return null;
}

function buildSentences(params: {
  score: number | null | undefined;
  meanReachable15m: number | null | undefined;
  lowAccessPct: number | null | undefined;
  zeroAccessPct: number | null | undefined;
}): string[] {
  const sentences: string[] = [];
  const { score, meanReachable15m, lowAccessPct, zeroAccessPct } = params;

  if (typeof score === "number" && Number.isFinite(score)) {
    const grade = walkabilityGrade(score);
    sentences.push(`Overall walkability here is ${grade.label.toLowerCase()} (${formatScore(score)} out of 100).`);
  }
  if (typeof meanReachable15m === "number" && Number.isFinite(meanReachable15m)) {
    sentences.push(
      `On a typical 15-minute walk, residents can reach about ${formatCount(meanReachable15m)} everyday places.`
    );
  }
  const limitedTen = inTenPhrase(lowAccessPct);
  if (limitedTen) {
    sentences.push(`About ${limitedTen} residents have limited walking access to everyday services.`);
  } else if (typeof lowAccessPct === "number" && Number.isFinite(lowAccessPct)) {
    sentences.push(
      `About ${formatPercent(lowAccessPct)} of residents have limited walking access to everyday services.`
    );
  }
  const zeroTen = inTenPhrase(zeroAccessPct);
  if (zeroTen) {
    sentences.push(`About ${zeroTen} residents cannot reach any service within a 15-minute walk.`);
  } else if (typeof zeroAccessPct === "number" && Number.isFinite(zeroAccessPct)) {
    sentences.push(
      `About ${formatPercent(zeroAccessPct)} of residents cannot reach any service within a 15-minute walk.`
    );
  }
  return sentences.slice(0, 4);
}

export function CityInsightsClient() {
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
    return (
      <div className="space-y-6">
        <Skeleton className="h-40 w-full rounded-2xl" />
        <Skeleton className="h-24 w-full rounded-2xl" />
        <Skeleton className="h-64 w-full rounded-2xl" />
      </div>
    );
  }

  if (wkQuery.error || accQuery.error || eqQuery.error || !wkQuery.data || !accQuery.data || !eqQuery.data) {
    const failed = wkQuery.error ?? accQuery.error ?? eqQuery.error;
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
        {failed ? <span className="sr-only">{failed.message}</span> : null}
      </Alert>
    );
  }

  const wk = wkQuery.data;
  const acc = accQuery.data;
  const eq = eqQuery.data;
  const area = overviewQuery.data?.area ?? validation.area;

  const grade = walkabilityGrade(wk.mean_walkability_score);
  const sparseCategories = overviewQuery.data?.sparse_categories ?? [];
  const sparseKeySet = new Set(sparseCategories);
  const sentences = buildSentences({
    score: wk.mean_walkability_score,
    meanReachable15m: acc.avg_reachable_pois_cumulative["15m"],
    lowAccessPct: eq.low_accessibility_population_pct,
    zeroAccessPct: eq.zero_access_population_pct,
  });
  const fairness = fairnessOfAccess(eq.gini_accessibility_score);

  const categories = Object.entries(acc.by_category)
    .map(([key, metrics]) => {
      const pct = metrics.pct_origins_with_access;
      return {
        key,
        label: serviceCategoryLabel(key),
        color: serviceCategoryColor(key),
        iconKey: SERVICE_CATEGORY_META[key]?.iconKey ?? "grocery",
        sparse: sparseKeySet.has(key),
        pct: typeof pct === "number" && Number.isFinite(pct) ? pct : null,
        mean15m:
          typeof metrics.mean_reachable_15m === "number" && Number.isFinite(metrics.mean_reachable_15m)
            ? metrics.mean_reachable_15m
            : null,
      };
    })
    .sort((a, b) => {
      // A category without mapped places is never ranked against categories that have data.
      if (a.sparse !== b.sparse) return a.sparse ? 1 : -1;
      return (b.pct ?? -1) - (a.pct ?? -1);
    });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-stone-900">
            {cityLabel(area)}
          </h1>
          <p className="mt-1 text-sm text-stone-600">City insights</p>
        </div>
        <Link
          href={`/city-explorer?area=${encodeURIComponent(area.area_id)}`}
          className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-teal-800"
        >
          <Map className="h-4 w-4" aria-hidden="true" />
          Explore the map
        </Link>
      </div>

      <Link
        href={`/reports?area=${encodeURIComponent(area.area_id)}`}
        className="self-start text-sm font-medium text-teal-800 hover:underline"
      >
        Download city summary
      </Link>

      <Card className="overflow-hidden">
        <CardContent className="flex flex-col gap-6 pt-6 sm:flex-row sm:items-center sm:gap-8">
          <div className="flex items-center gap-5">
            <div
              className="flex h-24 w-24 shrink-0 flex-col items-center justify-center rounded-2xl text-white"
              style={{ backgroundColor: grade.color }}
            >
              <span className="text-3xl font-bold leading-none">
                {formatScore(wk.mean_walkability_score)}
              </span>
              <span className="mt-1 text-[11px] font-medium opacity-90">out of 100</span>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-stone-500">Walkability</p>
              <p className="mt-1 text-2xl font-semibold text-stone-900">{grade.label}</p>
            </div>
          </div>
          <p className="text-base leading-relaxed text-stone-600 sm:max-w-xl">{grade.meaning}</p>
          {sparseCategories.length > 0 && (
            <p className="w-full text-sm leading-relaxed text-stone-500 sm:basis-full">
              {SPARSE_SCORE_NOTE}
            </p>
          )}
        </CardContent>
      </Card>

      {sentences.length > 0 && (
        <section aria-label="What this means" className="rounded-2xl border border-stone-200 bg-white p-6">
          <ul className="space-y-3">
            {sentences.map((sentence) => (
              <li key={sentence} className="flex gap-3 text-base leading-relaxed text-stone-700">
                <span className="mt-2.5 h-1.5 w-1.5 shrink-0 rounded-full bg-teal-700" aria-hidden="true" />
                <span>{sentence}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <Card>
        <CardHeader>
          <CardTitle>What you can reach in 15 minutes</CardTitle>
          <CardDescription>
            How much of the city is within a 15-minute walk of at least one of each kind of everyday
            place.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {categories.map((cat) => {
              const Icon = CATEGORY_ICONS[cat.iconKey] ?? ShoppingBasket;
              if (cat.sparse) {
                return (
                  <li
                    key={cat.key}
                    className="flex items-start gap-3 rounded-xl border border-dashed border-stone-300 bg-stone-100/70 p-4"
                  >
                    <span
                      className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-stone-300 text-stone-600"
                      aria-hidden="true"
                    >
                      <Icon className="h-4.5 w-4.5" />
                    </span>
                    <div>
                      <p className="text-sm font-semibold text-stone-600">{cat.label}</p>
                      <p className="mt-0.5 text-lg font-semibold text-stone-500">
                        {NOT_ENOUGH_MAP_DATA}
                      </p>
                      <p
                        className="mt-1 flex items-start gap-1 text-xs leading-snug text-stone-500"
                        title={sparseCategoryNote(cat.key)}
                      >
                        <Info className="mt-0.5 h-3 w-3 shrink-0" aria-hidden="true" />
                        <span>{sparseCategoryNote(cat.key)}</span>
                      </p>
                    </div>
                  </li>
                );
              }
              return (
                <li
                  key={cat.key}
                  className="flex items-start gap-3 rounded-xl border border-stone-200 bg-stone-50/60 p-4"
                >
                  <span
                    className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-white"
                    style={{ backgroundColor: cat.color }}
                    aria-hidden="true"
                  >
                    <Icon className="h-4.5 w-4.5" />
                  </span>
                  <div>
                    <p className="text-sm font-semibold text-stone-900">{cat.label}</p>
                    <p className="mt-0.5 text-lg font-semibold text-stone-900">
                      {cat.pct === null ? NOT_AVAILABLE : formatPercent(cat.pct)}
                    </p>
                    <p className="text-xs text-stone-500">
                      {cat.mean15m === null
                        ? "Average number reachable not available"
                        : `About ${formatCount(cat.mean15m)} within a 15-minute walk`}
                    </p>
                  </div>
                </li>
              );
            })}
          </ul>
        </CardContent>
      </Card>

      <CumulativeAccessibilityChart
        avgReachableCumulative={acc.avg_reachable_pois_cumulative}
        walkingSpeedKmh={acc.walking_speed_kmh}
        validOrigins={acc.valid_origins}
        originsWithNoReachableServices={acc.origins_with_no_reachable_services}
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Who has access</CardTitle>
            <CardDescription>Scores weighted by where people actually live.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-stone-200 bg-stone-50/60 p-4">
                <p className="text-xs text-stone-500">Residents with no services within a 15-minute walk</p>
                <p className="mt-1 text-xl font-semibold text-stone-900">
                  {formatPercent(eq.zero_access_population_pct)}
                </p>
                <p className="text-xs text-stone-500">{formatCount(eq.zero_access_population)} residents</p>
              </div>
              <div className="rounded-xl border border-stone-200 bg-stone-50/60 p-4">
                <p className="text-xs text-stone-500">Residents with limited access</p>
                <p className="mt-1 text-xl font-semibold text-stone-900">
                  {formatPercent(eq.low_accessibility_population_pct)}
                </p>
                <p className="text-xs text-stone-500">
                  {formatCount(eq.low_accessibility_population)} residents
                </p>
              </div>
            </div>
            <div className="rounded-xl border border-stone-200 bg-stone-50/60 p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="text-xs text-stone-500">Fairness of access</p>
                <span
                  className="cursor-help text-xs text-stone-400"
                  title={`Fairness value: ${fairness.label === "Not available" ? NOT_AVAILABLE : eq.gini_accessibility_score?.toFixed(2) ?? NOT_AVAILABLE}`}
                >
                  ⓘ
                </span>
              </div>
              <p className="mt-1 text-xl font-semibold text-stone-900">{fairness.label}</p>
              <p className="mt-1 text-sm leading-relaxed text-stone-600">{fairness.sentence}</p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Where people can and can&apos;t walk</CardTitle>
            <CardDescription>
              Compare the share of residents in the best-served and least-served parts of the city.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-3 gap-3 text-center">
              <div className="rounded-xl border border-stone-200 bg-stone-50/60 p-3">
                <p className="text-[11px] text-stone-500">Walkability score</p>
                <p className="mt-1 text-lg font-semibold text-stone-900">
                  {formatScore(eq.population_weighted_walkability_score)}
                </p>
              </div>
              <div className="rounded-xl border border-stone-200 bg-stone-50/60 p-3">
                <p className="text-[11px] text-stone-500">Access to daily needs</p>
                <p className="mt-1 text-lg font-semibold text-stone-900">
                  {formatScore(eq.population_weighted_accessibility_score)}
                </p>
              </div>
              <div className="rounded-xl border border-stone-200 bg-stone-50/60 p-3">
                <p className="text-[11px] text-stone-500">Residents counted</p>
                <p className="mt-1 text-lg font-semibold text-stone-900">
                  {formatCount(eq.valid_allocated_population)}
                </p>
              </div>
            </div>
            <p className="text-xs leading-relaxed text-stone-500">
              Walkability and access are shown out of 100. &ldquo;Residents counted&rdquo; is the
              population we could match to a location on the map.
            </p>
          </CardContent>
        </Card>
      </div>

      <DataQualityBanner warnings={[...wk.warnings, ...acc.warnings, ...eq.warnings]} />
    </div>
  );
}
