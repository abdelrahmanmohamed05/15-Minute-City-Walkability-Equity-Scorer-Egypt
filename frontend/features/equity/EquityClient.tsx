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
import { EquityOverviewPanel } from "@/components/dashboard/EquityOverviewPanel";
import { AreaGateAlerts } from "@/components/layout/AreaGateAlerts";
import { DataQualityBanner } from "@/components/layout/DataQualityBanner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useEquity } from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import { formatMetric, formatPopulation } from "@/lib/utils";

export function EquityClient() {
  const { areas, validation, selectArea, retryAreas } = useSelectedArea();
  const isValid = validation.status === "valid";
  const areaId = isValid ? validation.area.area_id : null;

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

  if (eqQuery.isLoading) {
    return <Skeleton className="h-96 w-full rounded-xl" />;
  }

  if (eqQuery.error || !eqQuery.data) {
    return (
      <Alert variant="danger">
        <div className="flex items-center justify-between gap-4">
          <div>
            <AlertTitle>Failed to Load Equity Data</AlertTitle>
            <AlertDescription>
              {eqQuery.error?.message ?? "Spatial equity metrics are currently unavailable."}
            </AlertDescription>
          </div>
          <button
            type="button"
            onClick={() => void eqQuery.refetch()}
            className="inline-flex items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      </Alert>
    );
  }

  const eq = eqQuery.data;
  const qGap = eq.quantile_gap_accessibility_20pct ?? {};
  const quantileChartData = [
    {
      group: "Bottom 20% Pop.",
      score: typeof qGap.bottom_mean === "number" ? qGap.bottom_mean : null,
      plot: typeof qGap.bottom_mean === "number" ? qGap.bottom_mean : 0,
      color: "#dc2626",
    },
    {
      group: "Top 20% Pop.",
      score: typeof qGap.top_mean === "number" ? qGap.top_mean : null,
      plot: typeof qGap.top_mean === "number" ? qGap.top_mean : 0,
      color: "#0f766e",
    },
  ];

  const coverageRows = ["5m", "10m", "15m"].map((band) => {
    const row = eq.population_coverage[band] ?? {};
    return {
      band,
      pctGe1: typeof row.pct_with_ge_1_poi === "number" ? row.pct_with_ge_1_poi : null,
      pctTarget: typeof row.pct_with_ge_target_pois === "number" ? row.pct_with_ge_target_pois : null,
      popWithout: typeof row.pop_without_access === "number" ? row.pop_without_access : null,
    };
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-stone-900">
              Spatial Equity Analysis — {eq.name}
            </h1>
            <Badge variant="warning">WorldPop {eq.population_reference_year}</Badge>
          </div>
          <p className="mt-1 text-sm text-stone-600">{eq.admin_definition}</p>
        </div>
        <Link
          href={`/city-explorer?area=${encodeURIComponent(eq.area_id)}`}
          className="inline-flex items-center gap-2 rounded-lg border border-teal-700 bg-teal-700 px-3.5 py-2 text-xs font-medium text-white hover:bg-teal-800"
        >
          <Map className="h-4 w-4" />
          Explore Underserved Layer on Map
        </Link>
      </div>

      <DataQualityBanner warnings={eq.warnings} />

      <section aria-label="Equity KPIs" className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-1.5">
            <CardTitle className="text-xs font-medium text-stone-500">
              Pop-Weighted Accessibility Score
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-stone-900">
              {formatMetric(eq.population_weighted_accessibility_score, { decimals: 2 })}
            </p>
            <p className="mt-1 text-[11px] text-stone-500">0–100 scale over valid allocated pop.</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1.5">
            <CardTitle className="text-xs font-medium text-stone-500">
              Pop-Weighted Walkability Score
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-stone-900">
              {formatMetric(eq.population_weighted_walkability_score, { decimals: 2 })}
            </p>
            <p className="mt-1 text-[11px] text-stone-500">
              Unweighted origin mean: {formatMetric(eq.unweighted_origin_walkability_score, { decimals: 2 })}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1.5">
            <CardTitle className="text-xs font-medium text-stone-500">
              Zero-Access Population (15m)
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-stone-900">
              {formatMetric(eq.zero_access_population_pct, { decimals: 2, suffix: "%" })}
            </p>
            <p className="mt-1 text-[11px] text-stone-500">
              {formatPopulation(eq.zero_access_population)} residents
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1.5">
            <CardTitle className="text-xs font-medium text-stone-500">
              Low-Accessibility Population
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-stone-900">
              {formatMetric(eq.low_accessibility_population_pct, { decimals: 2, suffix: "%" })}
            </p>
            <p className="mt-1 text-[11px] text-stone-500">
              {formatPopulation(eq.low_accessibility_population)} residents (Accessibility &lt; 30)
            </p>
          </CardContent>
        </Card>
      </section>

      <EquityOverviewPanel equity={eq} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Bottom 20% vs Top 20% Accessibility Score</CardTitle>
            <CardDescription>
              Absolute gap:{" "}
              <strong>{formatMetric(qGap.abs_gap, { decimals: 2 })} pts</strong> · Top-to-bottom
              ratio:{" "}
              <strong>{formatMetric(qGap.top_to_bottom_ratio, { decimals: 2, suffix: "×" })}</strong>
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={quantileChartData} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" vertical={false} />
                  <XAxis dataKey="group" tick={{ fontSize: 12, fill: "#1c1917" }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#57534e" }} />
                  <Tooltip
                    formatter={(_v, _n, item) => {
                      const p = item.payload as (typeof quantileChartData)[number];
                      return [
                        p.score === null
                          ? "Unavailable"
                          : `${formatMetric(p.score, { decimals: 2 })} / 100`,
                        p.group,
                      ];
                    }}
                  />
                  <Bar dataKey="plot" radius={[4, 4, 0, 0]}>
                    {quantileChartData.map((d) => (
                      <Cell key={d.group} fill={d.score === null ? "#d6d3d1" : d.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Cumulative Population Coverage by Walking Time</CardTitle>
            <CardDescription>
              Share of valid allocated population ({formatPopulation(eq.valid_allocated_population)})
              reaching mapped POIs
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500">
                    <th className="py-2 pr-3 font-medium">Threshold (Cumulative)</th>
                    <th className="py-2 pr-3 font-medium text-right">&ge; 1 POI (%)</th>
                    <th className="py-2 pr-3 font-medium text-right">&ge; Target POIs (%)</th>
                    <th className="py-2 font-medium text-right">Without Access (Pop.)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {coverageRows.map((row) => (
                    <tr key={row.band}>
                      <td className="py-2.5 pr-3 font-medium text-stone-900">
                        Within {row.band.toUpperCase()}
                      </td>
                      <td className="py-2.5 pr-3 text-right text-stone-700">
                        {formatMetric(row.pctGe1, { decimals: 2, suffix: "%" })}
                      </td>
                      <td className="py-2.5 pr-3 text-right text-stone-700">
                        {formatMetric(row.pctTarget, { decimals: 2, suffix: "%" })}
                      </td>
                      <td className="py-2.5 text-right text-stone-700">
                        {formatPopulation(row.popWithout)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Underserved Population Scenarios</CardTitle>
          <CardDescription>
            Multiple operational definitions of underserved populations (evaluated over valid
            allocated population)
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500">
                  <th className="py-2 pr-4 font-medium">Scenario</th>
                  <th className="py-2 pr-4 font-medium">Definition</th>
                  <th className="py-2 pr-4 font-medium text-right">Underserved Pop.</th>
                  <th className="py-2 font-medium text-right">% of Valid Pop.</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {Object.entries(eq.underserved_scenarios).map(([key, sc]) => (
                  <tr key={key}>
                    <td className="py-2.5 pr-4 font-medium text-stone-900">
                      {key.replace(/_/g, " ")}
                    </td>
                    <td className="py-2.5 pr-4 text-stone-600">{sc.description ?? "Unavailable"}</td>
                    <td className="py-2.5 pr-4 text-right text-stone-700">
                      {formatPopulation(sc.underserved_population)}
                    </td>
                    <td className="py-2.5 text-right font-medium text-stone-900">
                      {formatMetric(sc.pct_of_valid_population, { decimals: 2, suffix: "%" })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Methodological Notes &amp; Limitations</CardTitle>
        </CardHeader>
        <CardContent className="space-y-1.5 text-xs text-stone-600">
          <p>
            • <strong>Population source:</strong> {eq.population_source} ({eq.population_reference_year})
            modeled estimates, not 2026 CAPMAS census counts.
          </p>
          <p>
            • <strong>Voronoi allocation &amp; unassigned population:</strong> Area-weighted Voronoi
            catchments preserve{" "}
            <strong>
              {formatPopulation(eq.unassigned_population)} (
              {formatMetric(eq.unassigned_population_pct, { decimals: 2, suffix: "%" })})
            </strong>{" "}
            unassigned residents in unsnapped catchments and exclude them from the valid denominator
            rather than forcing them into distant origins.
          </p>
          <p>
            • <strong>Theil T interpretation:</strong> <code>standard_theil_t</code> (
            {formatMetric(eq.standard_theil_t, { decimals: 4 })}) includes zero-access residents via{" "}
            <code>0 * ln(0) = 0</code>; <code>theil_positive_access_only</code> (
            {formatMetric(eq.theil_positive_access_only, { decimals: 4 })}) is a conditional
            diagnostic over positive-access origins only. Lower inequality values reflect more even
            distribution of <em>mapped</em> access, not necessarily adequate service levels.
          </p>
          <p>
            • <strong>Physical barriers &amp; OSM completeness:</strong> Euclidean Voronoi catchments
            and snapping do not verify physical barriers, and sparse OSM POI mapping lowers measured
            accessibility.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
