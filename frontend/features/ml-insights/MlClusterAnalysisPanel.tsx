"use client";

import type { ReactNode } from "react";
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
import type { MlClustersResponse, MlJsonObject, MlProfile } from "@/types";
import { MlKeyValueBlock } from "./MlKeyValueBlock";
import { MlLimitationsNotice } from "./MlLimitationsNotice";

const PROFILE_LABELS: Record<MlProfile, string> = {
  dimension_level: "Dimension level",
  indicator_level: "Indicator level",
};

function profileLabel(profile: string): string {
  return PROFILE_LABELS[profile as MlProfile] ?? profile;
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function asString(value: unknown): string | null {
  return typeof value === "string" && value.trim() !== "" ? value : null;
}

function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

function formatCount(value: number | null): string {
  return value === null || value === undefined ? "Unavailable" : value.toLocaleString("en-US");
}

function MetricRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
      <dt className="shrink-0 text-[11px] font-medium text-stone-500">{label}</dt>
      <dd className="min-w-0 break-words text-xs text-stone-800 sm:text-right">{children}</dd>
    </div>
  );
}

type DistRow = {
  label: string;
  fullLabel: string;
  origins: number | null;
  plotValue: number;
  share: string;
  isNoise: boolean;
};

function SummaryCard({ data, areaName }: { data: MlClustersResponse; areaName: string }) {
  const config: MlJsonObject | null = data.selected_configuration;
  const pick = (key: string): unknown => (config ? config[key] : undefined);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Clustering summary</CardTitle>
        <CardDescription>
          Phase 8.4 exploratory clustering recorded for the {profileLabel(data.profile)} profile.
          Values are shown exactly as reported; missing metrics are not inferred.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <dl className="space-y-1.5">
          <MetricRow label="Study area">
            {areaName} <span className="text-stone-400">({data.area_id})</span>
          </MetricRow>
          <MetricRow label="Profile">{profileLabel(data.profile)}</MetricRow>
          <MetricRow label="Bundle ID">{data.bundle_id}</MetricRow>
          <MetricRow label="Source phase">{data.source_phase}</MetricRow>
          <MetricRow label="Algorithm">{asString(pick("algorithm")) ?? "Unavailable"}</MetricRow>
          <MetricRow label="Number of clusters">
            {asNumber(pick("n_clusters")) !== null
              ? formatMetric(asNumber(pick("n_clusters")), { decimals: 0 })
              : "Unavailable"}
          </MetricRow>
          <MetricRow label="Clustered origins">{formatCount(data.n_clustered_origins)}</MetricRow>
          <MetricRow label="Noise origins">{formatCount(data.n_noise)}</MetricRow>
          <MetricRow label="Features">{formatCount(data.n_features)}</MetricRow>
          <MetricRow label="Silhouette score">
            {formatMetric(asNumber(pick("silhouette")), { decimals: 3 })}
          </MetricRow>
          <MetricRow label="Calinski–Harabasz">
            {formatMetric(asNumber(pick("calinski_harabasz")), { decimals: 2 })}
          </MetricRow>
          <MetricRow label="Davies–Bouldin">
            {formatMetric(asNumber(pick("davies_bouldin")), { decimals: 3 })}
          </MetricRow>
          <MetricRow label="Random seed">
            {asNumber(pick("random_seed")) !== null
              ? formatMetric(asNumber(pick("random_seed")), { decimals: 0 })
              : "Unavailable"}
          </MetricRow>
        </dl>

        <div>
          <p className="text-[11px] font-medium text-stone-500">Configuration details</p>
          <p className="mt-0.5 text-[11px] text-stone-400">
            The full configuration recorded by Phase 8.4, shown verbatim.
          </p>
          <div className="mt-1.5 rounded-lg border border-stone-200 bg-stone-50/60 p-3">
            <MlKeyValueBlock data={config} />
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function DistributionCard({ data }: { data: MlClustersResponse }) {
  const sizeSummary = data.cluster_size_summary;
  const clusteredTotal = data.n_clustered_origins;

  const distRows: DistRow[] = sizeSummary.map((entry) => {
    const origins = asNumber(entry.n_origins);
    const isNoise = entry.is_noise === true;
    let share = "Not clustered";
    if (!isNoise && origins !== null && clusteredTotal > 0) {
      share = `${((origins / clusteredTotal) * 100).toFixed(1)}%`;
    } else if (!isNoise) {
      share = "Unavailable";
    }
    return {
      label: entry.cluster_label,
      fullLabel: isNoise ? `${entry.cluster_label} (noise)` : `Cluster ${entry.cluster_label}`,
      origins,
      plotValue: origins ?? 0,
      share,
      isNoise,
    };
  });

  const plottableRows = distRows.filter((row) => row.origins !== null);
  const hasChart = plottableRows.length > 0;
  const missingRows = distRows.filter((row) => row.origins === null);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Cluster size distribution</CardTitle>
        <CardDescription>
          Number of origins assigned to each cluster. Cluster labels are arbitrary identifiers
          assigned by the algorithm — they are not rankings or quality scores.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {sizeSummary.length === 0 ? (
          <p className="text-xs text-stone-500">
            No cluster-size summary was returned for this profile.
          </p>
        ) : (
          <>
            {hasChart ? (
              <div
                role="img"
                aria-label="Bar chart of origin counts per cluster. Cluster labels are nominal identifiers, not rankings."
                className="h-64 w-full"
              >
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={distRows} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#1c1917" }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#57534e" }} />
                    <Tooltip
                      formatter={(_value, _name, item) => {
                        const payload = item.payload as DistRow;
                        const count =
                          payload.origins === null
                            ? "Unavailable"
                            : `${payload.origins.toLocaleString("en-US")} origins`;
                        return [count, payload.fullLabel];
                      }}
                    />
                    <Bar dataKey="plotValue" radius={[4, 4, 0, 0]}>
                      {distRows.map((entry) => (
                        <Cell
                          key={entry.label}
                          fill={
                            entry.origins === null
                              ? "#d6d3d1"
                              : entry.isNoise
                                ? "#b45309"
                                : "#0f766e"
                          }
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-xs text-stone-600">
                Cluster-size counts were not reported, so no distribution chart is shown.
              </p>
            )}

            {missingRows.length > 0 && (
              <div className="flex flex-wrap items-center gap-2 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-xs text-stone-700">
                <span className="font-medium">Clusters without a reported size:</span>
                {missingRows.map((row) => (
                  <Badge key={row.label} variant="outline">
                    {row.label}: Unavailable
                  </Badge>
                ))}
              </div>
            )}

            <div className="overflow-x-auto">
              <table className="w-full min-w-[360px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500">
                    <th className="py-2 pr-3 font-medium">Cluster</th>
                    <th className="py-2 pr-3 font-medium text-right">Origins</th>
                    <th className="py-2 font-medium text-right">Share</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {distRows.map((row) => (
                    <tr key={row.label}>
                      <td className="py-2 pr-3">
                        <span className="font-medium text-stone-900">{row.label}</span>
                        {row.isNoise && (
                          <Badge variant="warning" className="ml-2">
                            Noise
                          </Badge>
                        )}
                      </td>
                      <td className="py-2 pr-3 text-right text-stone-700">
                        {formatCount(row.origins)}
                      </td>
                      <td className="py-2 text-right text-stone-600">{row.share}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <p className="text-[11px] text-stone-500">
              Share is the percentage of clustered origins (noise origins are excluded from that
              denominator). Cluster labels are nominal and are neither ranked nor assigned
              descriptive names.
            </p>
          </>
        )}
      </CardContent>
    </Card>
  );
}

function FeaturesCard({ data }: { data: MlClustersResponse }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Features used</CardTitle>
        <CardDescription>
          The input features used to construct descriptive cluster profiles. They are not supervised
          prediction targets, and no target variable is modelled.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <dl className="space-y-1.5">
          <MetricRow label="Feature count">{formatCount(data.n_features)}</MetricRow>
          <MetricRow label="Origin alignment key">{data.origin_id_alignment_key}</MetricRow>
        </dl>
        {data.feature_names.length > 0 ? (
          <div className="flex flex-wrap gap-1">
            {data.feature_names.map((name) => (
              <Badge key={name} variant="outline" className="font-normal">
                {name}
              </Badge>
            ))}
          </div>
        ) : (
          <p className="text-xs text-stone-500">Unavailable</p>
        )}
      </CardContent>
    </Card>
  );
}

function InterpretationCard({ data }: { data: MlClustersResponse }) {
  const metricNotes = asStringArray(data.selected_configuration?.["metric_notes"]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Scientific interpretation</CardTitle>
        <CardDescription>What these exploratory clustering results do and do not mean.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <ul className="list-disc space-y-1.5 pl-5 text-xs text-stone-700">
          <li>These groups are exploratory and unsupervised — they are not labelled classes.</li>
          <li>Cluster labels are arbitrary identifiers, not ground truth.</li>
          <li>
            Internal clustering metrics (silhouette, Calinski–Harabasz, Davies–Bouldin) describe
            aspects of the clustering structure only. They are not measures of real-world predictive
            accuracy or scientific validity.
          </li>
          <li>
            The Walkability Score is not a clustering target, label, or ground truth for these
            groups.
          </li>
          <li>Clustering does not establish causal relationships.</li>
        </ul>

        <MlLimitationsNotice title="Backend safeguards" notes={data.safeguards} />
        <MlLimitationsNotice title="Metric notes" warnings={metricNotes} />
      </CardContent>
    </Card>
  );
}

/**
 * Section B (Cluster Analysis): Phase 8.4 exploratory clustering summary,
 * cluster-size distribution, the features used, and the scientific safeguards.
 * Read-only and descriptive — cluster labels are never presented as ground
 * truth or ranked, and origin-level assignments are intentionally not listed.
 */
export function MlClusterAnalysisPanel({
  data,
  areaName,
}: {
  data: MlClustersResponse;
  areaName: string;
}) {
  return (
    <div className="space-y-6">
      <SummaryCard data={data} areaName={areaName} />
      <DistributionCard data={data} />
      <FeaturesCard data={data} />
      <InterpretationCard data={data} />
    </div>
  );
}
