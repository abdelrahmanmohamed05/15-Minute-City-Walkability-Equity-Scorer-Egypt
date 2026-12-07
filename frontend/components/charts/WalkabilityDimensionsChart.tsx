"use client";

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
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatMetric } from "@/lib/utils";
import type { InfrastructureDiagnostic } from "@/types";

const DIMENSION_LABELS: Record<string, string> = {
  accessibility: "Accessibility",
  connectivity: "Connectivity",
  service_diversity: "Service Diversity",
  network_density: "Network Density",
};

const DIMENSION_COLORS: Record<string, string> = {
  accessibility: "#0f766e",
  connectivity: "#0369a1",
  service_diversity: "#b45309",
  network_density: "#4338ca",
};

type Props = {
  dimensionAverages: Record<string, number | null>;
  dimensionWeights: Record<string, number>;
  infrastructureExcluded: boolean;
  infrastructureDiagnostic: InfrastructureDiagnostic;
};

export function WalkabilityDimensionsChart({
  dimensionAverages,
  dimensionWeights,
  infrastructureExcluded,
  infrastructureDiagnostic,
}: Props) {
  const rows = Object.entries(DIMENSION_LABELS).map(([key, label]) => {
    const rawScore = dimensionAverages[key];
    const weight = dimensionWeights[key];
    const weightPct = typeof weight === "number" ? `${Math.round(weight * 100)}%` : "N/A";
    return {
      key,
      label: `${label} (${weightPct})`,
      shortLabel: label,
      weightPct,
      score: typeof rawScore === "number" && Number.isFinite(rawScore) ? rawScore : null,
      color: DIMENSION_COLORS[key] ?? "#0f766e",
    };
  });

  const chartData = rows.map((r) => ({
    ...r,
    plotValue: r.score ?? 0,
    isUnavailable: r.score === null,
  }));

  const sidewalkPct = infrastructureDiagnostic?.sidewalk_observed_pct;
  const surfacePct = infrastructureDiagnostic?.surface_observed_pct;
  const hasInfra =
    typeof sidewalkPct === "number" || typeof surfacePct === "number";

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>Walkability Dimension Averages</CardTitle>
            <CardDescription>
              0–100 scale across complete origin scores with canonical Phase 4 weights
            </CardDescription>
          </div>
          <Badge variant="outline">4 Weighted Dimensions</Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} layout="vertical" margin={{ top: 4, right: 24, left: 16, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" horizontal={false} />
              <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: "#57534e" }} />
              <YAxis
                type="category"
                dataKey="label"
                width={145}
                tick={{ fontSize: 11, fill: "#1c1917" }}
              />
              <Tooltip
                formatter={(_value, _name, item) => {
                  const payload = item.payload as (typeof chartData)[number];
                  return payload.isUnavailable
                    ? ["Unavailable", "Score"]
                    : [`${formatMetric(payload.score, { decimals: 2 })} / 100`, `Weight ${payload.weightPct}`];
                }}
              />
              <Bar dataKey="plotValue" radius={[0, 4, 4, 0]}>
                {chartData.map((entry) => (
                  <Cell
                    key={entry.key}
                    fill={entry.isUnavailable ? "#d6d3d1" : entry.color}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {rows.some((r) => r.score === null) && (
          <div className="flex flex-wrap items-center gap-2 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-xs text-stone-700">
            <span className="font-medium">Unavailable dimensions:</span>
            {rows
              .filter((r) => r.score === null)
              .map((r) => (
                <Badge key={r.key} variant="outline">
                  {r.shortLabel}: Unavailable
                </Badge>
              ))}
          </div>
        )}

        <div className="rounded-lg border border-stone-200 bg-stone-50 p-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-stone-800">
              Pedestrian Infrastructure Diagnostic
            </span>
            <Badge variant="warning">
              {infrastructureExcluded ? "Excluded from composite score" : "Diagnostic"}
            </Badge>
          </div>
          {hasInfra ? (
            <p className="mt-1.5 text-stone-600">
              Observed OSM tags on physical edges: Sidewalk{" "}
              <strong className="text-stone-900">
                {formatMetric(sidewalkPct, { decimals: 2, suffix: "%" })}
              </strong>{" "}
              · Surface{" "}
              <strong className="text-stone-900">
                {formatMetric(surfacePct, { decimals: 2, suffix: "%" })}
              </strong>
              . Missing OSM tags do not indicate absence of sidewalks.
            </p>
          ) : (
            <p className="mt-1.5 text-stone-600">
              Infrastructure tag coverage diagnostic is unavailable for this area.
            </p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
