"use client";

import { useState, type ReactNode } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatMetric } from "@/lib/utils";
import type { MlExplainabilityResponse, MlProfile } from "@/types";
import { MlLimitationsNotice } from "./MlLimitationsNotice";

type MlRow = Record<string, string | null>;
type BadgeTone = "success" | "warning" | "danger" | "secondary" | "outline";

const PROFILE_LABELS: Record<MlProfile, string> = {
  dimension_level: "Dimension level",
  indicator_level: "Indicator level",
};

const CONFIDENCE_TONES: Record<string, BadgeTone> = {
  supported_across_folds: "success",
  partially_supported: "warning",
  limited_evidence: "warning",
  insufficient_evidence: "secondary",
};

function profileLabel(profile: string | null): string {
  if (!profile) {
    return "Unavailable";
  }
  return PROFILE_LABELS[profile as MlProfile] ?? profile;
}

// -- CSV cell parsing (cells arrive as raw strings from the API) ------------

function cell(row: MlRow | undefined, key: string): string | null {
  const raw = row?.[key];
  if (typeof raw !== "string") {
    return null;
  }
  const trimmed = raw.trim();
  return trimmed === "" ? null : trimmed;
}

function cellNumber(row: MlRow | undefined, key: string): number | null {
  const raw = cell(row, key);
  if (raw === null) {
    return null;
  }
  const value = Number(raw);
  return Number.isFinite(value) ? value : null;
}

function cellBool(row: MlRow | undefined, key: string): boolean | null {
  const raw = cell(row, key)?.toLowerCase();
  if (raw === "true") {
    return true;
  }
  if (raw === "false") {
    return false;
  }
  return null;
}

// -- JSON value parsing (nested objects are untyped on the wire) ------------

function asRecord(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function recordsFrom(value: unknown): Array<Record<string, unknown>> {
  if (!Array.isArray(value)) {
    return [];
  }
  return value
    .map((item) => asRecord(item))
    .filter((item): item is Record<string, unknown> => item !== null);
}

function asString(value: unknown): string | null {
  return typeof value === "string" && value.trim() !== "" ? value.trim() : null;
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function asBoolean(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function stringList(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value
    .map((item) => asString(item))
    .filter((item): item is string => item !== null);
}

// -- Display formatting -----------------------------------------------------

function fmtNum(value: number | null, decimals: number): string {
  return formatMetric(value, { decimals });
}

function fmtInt(value: number | null): string {
  return value === null ? "Unavailable" : value.toLocaleString("en-US");
}

function fmtMeasure(value: number | null, decimals = 1): string {
  return value === null
    ? "Unavailable"
    : value.toLocaleString("en-US", {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      });
}

function yesNo(value: boolean | null): string {
  return value === null ? "Unavailable" : value ? "Yes" : "No";
}

function MetricRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
      <dt className="shrink-0 text-[11px] font-medium text-stone-500">{label}</dt>
      <dd className="min-w-0 break-words text-xs text-stone-800 sm:text-right">{children}</dd>
    </div>
  );
}

function SubHeading({ children }: { children: ReactNode }) {
  return (
    <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-stone-400">{children}</p>
  );
}

// -- A. Overview and reference configuration --------------------------------

function OverviewCard({ data, areaName }: { data: MlExplainabilityResponse; areaName: string }) {
  const meta = asRecord(data.explainability_metadata) ?? {};
  const reference = asRecord(meta["reference"]);
  const coverage = asRecord(meta["coverage"]);
  const cohort = coverage ? asRecord(coverage["cohort"]) : null;
  const alignment = asRecord(meta["alignment"]);

  const featureNames = reference ? stringList(reference["feature_names"]) : [];
  const moranNote = coverage ? asString(coverage["moran_i_note"]) : null;

  const refStr = (key: string): string | null => (reference ? asString(reference[key]) : null);
  const refNum = (key: string): number | null => (reference ? asNumber(reference[key]) : null);
  const covNum = (key: string): number | null => (coverage ? asNumber(coverage[key]) : null);
  const cohNum = (key: string): number | null => (cohort ? asNumber(cohort[key]) : null);
  const alignNum = (key: string): number | null => (alignment ? asNumber(alignment[key]) : null);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Overview and reference configuration</CardTitle>
        <CardDescription>
          The reference clustering, coverage and origin alignment recorded by Phase 8.6, shown
          verbatim. Missing values are reported as Unavailable rather than inferred.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <div>
          <SubHeading>Reference clustering</SubHeading>
          <dl className="space-y-1.5">
            <MetricRow label="Study area">
              {areaName} <span className="text-stone-400">({data.area_id})</span>
            </MetricRow>
            <MetricRow label="Profile">{profileLabel(data.profile_label ?? data.profile)}</MetricRow>
            <MetricRow label="Bundle ID">{data.bundle_id}</MetricRow>
            <MetricRow label="Source phase">{data.source_phase}</MetricRow>
            <MetricRow label="Reference algorithm">{refStr("algorithm") ?? "Unavailable"}</MetricRow>
            <MetricRow label="Reference clusters">{fmtInt(refNum("n_clusters"))}</MetricRow>
            <MetricRow label="Scaler">{refStr("scaler") ?? "Unavailable"}</MetricRow>
            <MetricRow label="Reference origins">{fmtInt(refNum("n_reference_origins"))}</MetricRow>
            <MetricRow label="Reference feasible">
              {yesNo(reference ? asBoolean(reference["feasible"]) : null)}
            </MetricRow>
            <MetricRow label="Reference role">{refStr("role") ?? "Unavailable"}</MetricRow>
          </dl>
        </div>

        <div>
          <SubHeading>Coverage</SubHeading>
          <dl className="space-y-1.5">
            <MetricRow label="Total origins">{fmtInt(cohNum("total_origins"))}</MetricRow>
            <MetricRow label="Eligible origins">{fmtInt(cohNum("eligible_origins"))}</MetricRow>
            <MetricRow label="Included in profile">{fmtInt(cohNum("included_in_profile"))}</MetricRow>
            <MetricRow label="Excluded origins">{fmtInt(cohNum("excluded_origins"))}</MetricRow>
            <MetricRow label="Excluded (not eligible)">
              {fmtInt(cohNum("excluded_not_eligible"))}
            </MetricRow>
            <MetricRow label="Documented eligible origins">
              {fmtInt(covNum("documented_eligible_origins"))}
            </MetricRow>
            <MetricRow label="Reference origins (coverage)">
              {fmtInt(covNum("reference_origins"))}
            </MetricRow>
            <MetricRow label="Metric CRS">
              {coverage ? asString(coverage["metric_crs"]) ?? "Unavailable" : "Unavailable"}
            </MetricRow>
            <MetricRow label="Moran's I (walkability reference)">
              {fmtNum(covNum("moran_i_reference_walkability_score"), 3)}
            </MetricRow>
          </dl>
          {moranNote && <p className="mt-2 text-[11px] text-stone-500">{moranNote}</p>}
        </div>

        <div>
          <SubHeading>Origin alignment</SubHeading>
          <dl className="space-y-1.5">
            <MetricRow label="Feature rows">{fmtInt(alignNum("n_feature_rows"))}</MetricRow>
            <MetricRow label="Unique feature origins">
              {fmtInt(alignNum("n_unique_feature_origins"))}
            </MetricRow>
            <MetricRow label="Labelled origins">{fmtInt(alignNum("n_labelled_origins"))}</MetricRow>
            <MetricRow label="Unclustered origins">{fmtInt(alignNum("n_unclustered_origins"))}</MetricRow>
            <MetricRow label="Alignment key">
              {alignment ? asString(alignment["alignment_key"]) ?? "Unavailable" : "Unavailable"}
            </MetricRow>
            <MetricRow label="Aligned by row position">
              {yesNo(alignment ? asBoolean(alignment["aligned_by_row_position"]) : null)}
            </MetricRow>
            <MetricRow label="Features analysed">
              {featureNames.length > 0 ? fmtInt(featureNames.length) : "Unavailable"}
            </MetricRow>
          </dl>
          {featureNames.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1">
              {featureNames.map((name) => (
                <Badge key={name} variant="outline" className="font-normal">
                  {name}
                </Badge>
              ))}
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

// -- B. Cluster profiles ----------------------------------------------------

function ClusterProfilesCard({ data }: { data: MlExplainabilityResponse }) {
  const clusterTable = data.cluster_feature_profiles;
  const areaTable = data.area_wide_feature_profile;

  const features: string[] = [];
  const featureSeen = new Set<string>();
  for (const row of clusterTable.rows) {
    const feature = cell(row, "feature");
    if (feature && !featureSeen.has(feature)) {
      featureSeen.add(feature);
      features.push(feature);
    }
  }

  const clusterMap = new Map<string, boolean>();
  for (const row of clusterTable.rows) {
    const label = cell(row, "cluster_label");
    if (!label || clusterMap.has(label)) {
      continue;
    }
    clusterMap.set(label, cellBool(row, "is_noise") === true);
  }
  const clusters = Array.from(clusterMap, ([label, isNoise]) => ({ label, isNoise }));

  const [requestedFeature, setRequestedFeature] = useState<string>("");
  const activeFeature = features.includes(requestedFeature) ? requestedFeature : features[0] ?? "";

  const statsOf = (row: MlRow | undefined) => ({
    origins: cellNumber(row, "n_origins"),
    mean: cellNumber(row, "mean"),
    median: cellNumber(row, "median"),
    std: cellNumber(row, "std"),
    iqr: cellNumber(row, "iqr"),
    min: cellNumber(row, "min"),
    max: cellNumber(row, "max"),
    missing: cellNumber(row, "missing_count"),
  });

  const areaRow = areaTable.rows.find((row) => cell(row, "feature") === activeFeature);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Cluster profiles</CardTitle>
        <CardDescription>
          Recorded feature statistics per cluster, compared with the area-wide reference for the same
          feature. Cluster labels are nominal identifiers assigned by the clustering algorithm — they
          are not ranked and are not assigned qualitative names.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {features.length === 0 ? (
          <p className="text-xs text-stone-500">
            No cluster feature profiles were returned for this profile, so no comparison table is
            shown.
          </p>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <label htmlFor="ml-explain-feature" className="text-xs font-medium text-stone-600">
                Feature
              </label>
              <select
                id="ml-explain-feature"
                value={activeFeature}
                onChange={(event) => setRequestedFeature(event.target.value)}
                className="h-9 max-w-full rounded-lg border border-stone-300 bg-white px-3 text-sm font-medium text-stone-900 focus:border-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-700/20"
              >
                {features.map((feature) => (
                  <option key={feature} value={feature}>
                    {feature}
                  </option>
                ))}
              </select>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500">
                    <th className="py-2 pr-3 font-medium">Scope</th>
                    <th className="py-2 pr-3 font-medium text-right">Origins</th>
                    <th className="py-2 pr-3 font-medium text-right">Mean</th>
                    <th className="py-2 pr-3 font-medium text-right">Median</th>
                    <th className="py-2 pr-3 font-medium text-right">Std</th>
                    <th className="py-2 pr-3 font-medium text-right">IQR</th>
                    <th className="py-2 pr-3 font-medium text-right">Min</th>
                    <th className="py-2 pr-3 font-medium text-right">Max</th>
                    <th className="py-2 font-medium text-right">Missing</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {clusters.map((cluster) => {
                    const stats = statsOf(
                      clusterTable.rows.find(
                        (row) =>
                          cell(row, "cluster_label") === cluster.label &&
                          cell(row, "feature") === activeFeature
                      )
                    );
                    return (
                      <tr key={cluster.label}>
                        <td className="py-2 pr-3">
                          <span className="font-medium text-stone-900">Cluster {cluster.label}</span>
                          {cluster.isNoise && (
                            <Badge variant="warning" className="ml-2">
                              Noise
                            </Badge>
                          )}
                        </td>
                        <td className="py-2 pr-3 text-right text-stone-700">{fmtInt(stats.origins)}</td>
                        <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.mean, 3)}</td>
                        <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.median, 3)}</td>
                        <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.std, 3)}</td>
                        <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.iqr, 3)}</td>
                        <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.min, 3)}</td>
                        <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.max, 3)}</td>
                        <td className="py-2 text-right text-stone-600">{fmtInt(stats.missing)}</td>
                      </tr>
                    );
                  })}
                  <tr className="bg-stone-50/60">
                    <td className="py-2 pr-3 font-medium text-stone-700">Area-wide reference</td>
                    {(() => {
                      const stats = statsOf(areaRow);
                      return (
                        <>
                          <td className="py-2 pr-3 text-right text-stone-700">{fmtInt(stats.origins)}</td>
                          <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.mean, 3)}</td>
                          <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.median, 3)}</td>
                          <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.std, 3)}</td>
                          <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.iqr, 3)}</td>
                          <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.min, 3)}</td>
                          <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.max, 3)}</td>
                          <td className="py-2 text-right text-stone-600">{fmtInt(stats.missing)}</td>
                        </>
                      );
                    })()}
                  </tr>
                </tbody>
              </table>
            </div>

            <p className="text-[11px] text-stone-500">
              Values are shown on each feature&apos;s native recorded scale. The API does not attach
              explicit unit metadata per feature, so units are not asserted here. Missing values are
              excluded from the recorded statistics and reported in the Missing column; they are never
              imputed.
            </p>
          </>
        )}
      </CardContent>
    </Card>
  );
}

// -- C. Feature separation ---------------------------------------------------

function FeatureSeparationCard({ data }: { data: MlExplainabilityResponse }) {
  const ranking = data.feature_distinction_ranking;
  const metrics = data.feature_distinction_metrics;
  const hasRanking = ranking.rows.length > 0;
  const table = hasRanking ? ranking : metrics;

  const summaries = asRecord(data.cluster_interpretation_summaries);
  const interpretation = summaries ? asRecord(summaries["interpretation"]) : null;
  const notes = interpretation ? stringList(interpretation["notes"]) : [];
  const distribution = interpretation
    ? asRecord(interpretation["observed_separation_score_distribution"])
    : null;

  const rows = table.rows.map((row) => ({
    key: `${cell(row, "cluster_label") ?? "?"}-${cell(row, "feature") ?? "?"}`,
    clusterLabel: cell(row, "cluster_label") ?? "Unavailable",
    isNoise: cellBool(row, "is_noise") === true,
    feature: cell(row, "feature") ?? "Unavailable",
    direction: cell(row, "direction"),
    separation: cellNumber(row, "normalized_separation_score"),
    cohensD: cellNumber(row, "standardized_mean_difference"),
    rank: cellNumber(row, "rank"),
    topK: cellBool(row, "is_top_k"),
    defined: cellBool(row, "separation_defined"),
    undefinedReason: cell(row, "undefined_reason"),
  }));

  return (
    <Card>
      <CardHeader>
        <CardTitle>Feature separation</CardTitle>
        <CardDescription>
          {hasRanking
            ? "Backend-reported per-feature separation between each cluster and the rest of the area cohort, including the backend's own ranking when it provides one."
            : "Backend-reported per-feature separation between each cluster and the rest of the area cohort. No ranking was provided by the backend for this profile."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {rows.length === 0 ? (
          <p className="text-xs text-stone-500">
            No feature distinction metrics were returned for this profile.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500">
                  <th className="py-2 pr-3 font-medium">Cluster</th>
                  <th className="py-2 pr-3 font-medium">Feature</th>
                  <th className="py-2 pr-3 font-medium">Direction</th>
                  <th className="py-2 pr-3 font-medium text-right">Separation score</th>
                  <th className="py-2 pr-3 font-medium text-right">Cohen&apos;s d</th>
                  {hasRanking && <th className="py-2 pr-3 font-medium text-right">Rank</th>}
                  {hasRanking && <th className="py-2 pr-3 font-medium">Top-k</th>}
                  <th className="py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {rows.map((row) => (
                  <tr key={row.key}>
                    <td className="py-2 pr-3">
                      <span className="font-medium text-stone-900">Cluster {row.clusterLabel}</span>
                      {row.isNoise && (
                        <Badge variant="warning" className="ml-2">
                          Noise
                        </Badge>
                      )}
                    </td>
                    <td className="py-2 pr-3 text-stone-700">{row.feature}</td>
                    <td className="py-2 pr-3 text-stone-700">{row.direction ?? "Unavailable"}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(row.separation, 3)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(row.cohensD, 3)}</td>
                    {hasRanking && (
                      <td className="py-2 pr-3 text-right text-stone-700">
                        {row.rank === null ? "—" : fmtNum(row.rank, 0)}
                      </td>
                    )}
                    {hasRanking && (
                      <td className="py-2 pr-3">
                        {row.topK === true ? (
                          <Badge variant="secondary">Top</Badge>
                        ) : (
                          <span className="text-stone-400">—</span>
                        )}
                      </td>
                    )}
                    <td className="py-2 text-stone-600">
                      {row.defined === false ? (
                        <span className="text-amber-800">
                          Undefined{row.undefinedReason ? `: ${row.undefinedReason}` : ""}
                        </span>
                      ) : (
                        "Defined"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {distribution && (
          <dl className="space-y-1.5">
            <MetricRow label="Observed separation scores">
              {fmtInt(asNumber(distribution["count"]))}
            </MetricRow>
            <MetricRow label="Minimum separation">{fmtNum(asNumber(distribution["min"]), 3)}</MetricRow>
            <MetricRow label="Median separation">{fmtNum(asNumber(distribution["median"]), 3)}</MetricRow>
            <MetricRow label="Maximum separation">{fmtNum(asNumber(distribution["max"]), 3)}</MetricRow>
          </dl>
        )}

        <Alert variant="info">
          <AlertTitle>How to read separation scores</AlertTitle>
          <AlertDescription>
            Separation scores describe how strongly a feature&apos;s measured values differ between a
            cluster and the rest of the area cohort. They are descriptive differences only — not
            causal effects, not predictive importance, and not supervised feature importance (there
            is no target and no model to attribute). Cohen&apos;s d is a standardized mean difference,
            not a probability. Rankings, when shown, are provided by the backend and are not
            recomputed here.
          </AlertDescription>
        </Alert>

        <MlLimitationsNotice title="Interpretation notes" notes={notes} />
      </CardContent>
    </Card>
  );
}

// -- D. Stability-aware interpretation --------------------------------------

function StabilityCard({ data }: { data: MlExplainabilityResponse }) {
  const root = asRecord(data.stability_aware_interpretation);
  const stability = root ? asRecord(root["stability_aware_interpretation"]) : null;

  if (!stability) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Stability-aware interpretation</CardTitle>
          <CardDescription>
            How the Phase 8.5 spatial stability evidence qualifies the Phase 8.6 interpretations.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Alert variant="warning">
            <AlertTitle>Stability evidence unavailable</AlertTitle>
            <AlertDescription>
              No stability-aware interpretation was returned for this area and profile. An absent
              stability result is not evidence that the clustering is stable and must not be read as
              such.
            </AlertDescription>
          </Alert>
        </CardContent>
      </Card>
    );
  }

  const confidence = asString(stability["confidence"]);
  const confidenceReasons = stringList(stability["confidence_reasons"]);
  const evidence = asRecord(stability["evidence_summary"]);
  const perGap = evidence ? asRecord(evidence["per_gap"]) : null;
  const totalInfeasible = evidence ? asNumber(evidence["total_infeasible_folds"]) : null;
  const infeasibleReasons = evidence ? stringList(evidence["infeasible_fold_reasons"]) : [];
  const clusterQualifications = recordsFrom(stability["cluster_qualifications"]);
  const limitations = stringList(stability["limitations"]);
  const gapInterpretation = asString(stability["gap_interpretation"]);
  const perClusterNote = asString(stability["per_cluster_stability_note"]);

  const gapRows = perGap
    ? Object.values(perGap)
        .map((entry) => asRecord(entry))
        .filter((entry): entry is Record<string, unknown> => entry !== null)
        .sort((a, b) => (asNumber(a["gap_m"]) ?? 0) - (asNumber(b["gap_m"]) ?? 0))
    : [];

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>Stability-aware interpretation</CardTitle>
            <CardDescription>
              The backend&apos;s rule-based qualification of the Phase 8.6 interpretations using the
              Phase 8.5 spatial stability evidence. No combined numeric confidence score is
              fabricated.
            </CardDescription>
          </div>
          <Badge variant={confidence ? CONFIDENCE_TONES[confidence] ?? "outline" : "outline"}>
            {confidence ?? "Unavailable"}
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <dl className="space-y-1.5">
          <MetricRow label="Total infeasible folds">{fmtInt(totalInfeasible)}</MetricRow>
        </dl>

        {gapRows.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500">
                  <th className="py-2 pr-3 font-medium">Spatial gap</th>
                  <th className="py-2 pr-3 font-medium text-right">Folds</th>
                  <th className="py-2 pr-3 font-medium text-right">Feasible</th>
                  <th className="py-2 pr-3 font-medium text-right">Infeasible</th>
                  <th className="py-2 pr-3 font-medium text-right">Mean ARI</th>
                  <th className="py-2 pr-3 font-medium text-right">Mean NMI</th>
                  <th className="py-2 pr-3 font-medium text-right">Min retention</th>
                  <th className="py-2 pr-3 font-medium text-right">Validation origins</th>
                  <th className="py-2 font-medium">Assignment</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {gapRows.map((gap, index) => {
                  const gapM = asNumber(gap["gap_m"]);
                  return (
                    <tr key={gapM ?? index}>
                      <td className="py-2 pr-3 font-medium text-stone-900">
                        {gapM === null ? "Unavailable" : `${fmtMeasure(gapM, 0)} m`}
                      </td>
                      <td className="py-2 pr-3 text-right text-stone-700">
                        {fmtInt(asNumber(gap["n_folds_total"]))}
                      </td>
                      <td className="py-2 pr-3 text-right text-stone-700">
                        {fmtInt(asNumber(gap["n_folds_feasible"]))}
                      </td>
                      <td className="py-2 pr-3 text-right text-stone-700">
                        {fmtInt(asNumber(gap["n_folds_infeasible"]))}
                      </td>
                      <td className="py-2 pr-3 text-right text-stone-700">
                        {fmtNum(asNumber(gap["mean_val_ari"]), 3)}
                      </td>
                      <td className="py-2 pr-3 text-right text-stone-700">
                        {fmtNum(asNumber(gap["mean_val_nmi"]), 3)}
                      </td>
                      <td className="py-2 pr-3 text-right text-stone-700">
                        {fmtNum(asNumber(gap["min_retention_fraction"]), 3)}
                      </td>
                      <td className="py-2 pr-3 text-right text-stone-700">
                        {fmtInt(asNumber(gap["n_validation_origins"]))}
                      </td>
                      <td className="py-2 text-stone-600">
                        {asString(gap["assignment_method"]) ?? "Unavailable"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-xs text-stone-500">No per-gap stability metrics were reported.</p>
        )}

        {(totalInfeasible ?? 0) > 0 || infeasibleReasons.length > 0 ? (
          <MlLimitationsNotice title="Infeasible folds (retained and reported)" warnings={infeasibleReasons} />
        ) : null}
        {(totalInfeasible ?? 0) === 0 && infeasibleReasons.length === 0 && (
          <p className="text-xs text-stone-500">No infeasible folds were reported for this profile.</p>
        )}

        {confidenceReasons.length > 0 && (
          <MlLimitationsNotice title="Why this confidence applies" notes={confidenceReasons} />
        )}

        {clusterQualifications.length > 0 && (
          <div>
            <SubHeading>Cluster qualifications</SubHeading>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500">
                    <th className="py-2 pr-3 font-medium">Cluster</th>
                    <th className="py-2 pr-3 font-medium text-right">Origins</th>
                    <th className="py-2 pr-3 font-medium">Backend neutral summary</th>
                    <th className="py-2 pr-3 font-medium">Feature reliability</th>
                    <th className="py-2 font-medium">Combined qualification</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {clusterQualifications.map((qualification, index) => {
                    const label = asNumber(qualification["cluster_label"]);
                    const isNoise = asBoolean(qualification["is_noise"]) === true;
                    return (
                      <tr key={label ?? index}>
                        <td className="py-2 pr-3">
                          <span className="font-medium text-stone-900">
                            {label === null ? "Unavailable" : `Cluster ${label}`}
                          </span>
                          {isNoise && (
                            <Badge variant="warning" className="ml-2">
                              Noise
                            </Badge>
                          )}
                        </td>
                        <td className="py-2 pr-3 text-right text-stone-700">
                          {fmtInt(asNumber(qualification["n_origins"]))}
                        </td>
                        <td className="py-2 pr-3 text-stone-700">
                          {asString(qualification["neutral_profile_label"]) ?? "Unavailable"}
                        </td>
                        <td className="py-2 pr-3 text-stone-700">
                          {asString(qualification["feature_reliability"]) ?? "Unavailable"}
                        </td>
                        <td className="py-2 text-stone-700">
                          {asString(qualification["combined_qualification"]) ?? "Unavailable"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        <ul className="list-disc space-y-1.5 pl-5 text-xs text-stone-700">
          <li>
            Gap 500 is a sensitivity configuration, not an empirically established independence
            distance.
          </li>
          <li>
            Spatial validation consistency describes internal consistency; it does not prove scientific
            validity or that observations are spatially independent.
          </li>
          <li>Infeasible or unscorable folds remain listed above and are never hidden.</li>
          <li>
            Phase 8.5 reports stability for the whole partition, not per cluster
            {perClusterNote ? `: ${perClusterNote}` : "."}
          </li>
        </ul>

        {gapInterpretation && <p className="text-[11px] text-stone-500">{gapInterpretation}</p>}

        <MlLimitationsNotice title="Stability limitations" notes={limitations} />
      </CardContent>
    </Card>
  );
}

// -- E. Geographic context ---------------------------------------------------

function GeographicContextCard({ data }: { data: MlExplainabilityResponse }) {
  const table = data.geographic_context;
  const rows = table.rows.map((row, index) => ({
    key: cell(row, "cluster_label") ?? `row-${index}`,
    clusterLabel: cell(row, "cluster_label") ?? "Unavailable",
    isNoise: cellBool(row, "is_noise") === true,
    nOrigins: cellNumber(row, "n_origins"),
    centroidX: cellNumber(row, "centroid_x_m"),
    centroidY: cellNumber(row, "centroid_y_m"),
    spanX: cellNumber(row, "span_x_m"),
    spanY: cellNumber(row, "span_y_m"),
    bboxArea: cellNumber(row, "bbox_area_m2"),
    meanNn: cellNumber(row, "mean_nn_distance_m"),
    occupied: cellNumber(row, "occupied_grid_cells"),
    perOrigin: cellNumber(row, "grid_cells_per_origin"),
    crs: cell(row, "crs"),
    contextNote: cell(row, "context_note"),
  }));

  const crs = rows.map((row) => row.crs).find((value) => value !== null) ?? null;
  const contextNote = rows.map((row) => row.contextNote).find((value) => value !== null) ?? null;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Geographic context</CardTitle>
        <CardDescription>
          Descriptive spatial summaries for each cluster. Coordinates are supporting context only —
          they are never explanatory features and are never used to distinguish clusters.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {rows.length === 0 ? (
          <p className="text-xs text-stone-500">
            No geographic context was returned for this profile.
          </p>
        ) : (
          <>
            <dl className="space-y-1.5">
              <MetricRow label="Coordinate reference system">{crs ?? "Unavailable"}</MetricRow>
            </dl>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[880px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500">
                    <th className="py-2 pr-3 font-medium">Cluster</th>
                    <th className="py-2 pr-3 font-medium text-right">Origins</th>
                    <th className="py-2 pr-3 font-medium text-right">Centroid X (m)</th>
                    <th className="py-2 pr-3 font-medium text-right">Centroid Y (m)</th>
                    <th className="py-2 pr-3 font-medium text-right">Span X (m)</th>
                    <th className="py-2 pr-3 font-medium text-right">Span Y (m)</th>
                    <th className="py-2 pr-3 font-medium text-right">BBox area (m²)</th>
                    <th className="py-2 pr-3 font-medium text-right">Mean NN distance (m)</th>
                    <th className="py-2 pr-3 font-medium text-right">Occupied cells</th>
                    <th className="py-2 font-medium text-right">Cells / origin</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {rows.map((row) => (
                    <tr key={row.key}>
                      <td className="py-2 pr-3">
                        <span className="font-medium text-stone-900">Cluster {row.clusterLabel}</span>
                        {row.isNoise && (
                          <Badge variant="warning" className="ml-2">
                            Noise
                          </Badge>
                        )}
                      </td>
                      <td className="py-2 pr-3 text-right text-stone-700">{fmtInt(row.nOrigins)}</td>
                      <td className="py-2 pr-3 text-right text-stone-700">{fmtMeasure(row.centroidX, 1)}</td>
                      <td className="py-2 pr-3 text-right text-stone-700">{fmtMeasure(row.centroidY, 1)}</td>
                      <td className="py-2 pr-3 text-right text-stone-700">{fmtMeasure(row.spanX, 1)}</td>
                      <td className="py-2 pr-3 text-right text-stone-700">{fmtMeasure(row.spanY, 1)}</td>
                      <td className="py-2 pr-3 text-right text-stone-700">{fmtMeasure(row.bboxArea, 1)}</td>
                      <td className="py-2 pr-3 text-right text-stone-700">{fmtMeasure(row.meanNn, 1)}</td>
                      <td className="py-2 pr-3 text-right text-stone-700">{fmtInt(row.occupied)}</td>
                      <td className="py-2 text-right text-stone-700">{fmtNum(row.perOrigin, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-[11px] text-stone-500">
              Distances and coordinates are reported in the recorded coordinate reference system
              ({crs ?? "Unavailable"}). Observed spatial separation does not imply that origins are
              independent observations, and no causal mechanism is implied.
            </p>
            {contextNote && <p className="text-[11px] text-stone-500">{contextNote}</p>}
          </>
        )}
      </CardContent>
    </Card>
  );
}

// -- F. Limitations and provenance -------------------------------------------

function LimitsAndProvenanceCard({ data }: { data: MlExplainabilityResponse }) {
  const meta = asRecord(data.explainability_metadata) ?? {};
  const caveats = asRecord(meta["caveats"]);
  const areaLimits = caveats ? stringList(caveats["area"]) : [];
  const globalLimits = caveats ? stringList(caveats["global"]) : [];

  const root = asRecord(data.stability_aware_interpretation);
  const stability = root ? asRecord(root["stability_aware_interpretation"]) : null;
  const stabilityLimits = stability ? stringList(stability["limitations"]) : [];

  const reproducibility = asRecord(meta["reproducibility"]);
  const generatedAt =
    (reproducibility ? asString(reproducibility["generated_at_utc"]) : null) ??
    data.provenance.map((entry) => entry.generated_at_utc).find((value) => Boolean(value)) ??
    null;

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Limitations and safeguards</CardTitle>
          <CardDescription>
            Scientific limitations and safeguards are carried verbatim from the backend; nothing is
            hidden or reworded.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <MlLimitationsNotice title="Backend safeguards" notes={data.safeguards} />
          <MlLimitationsNotice title="Area-specific limitations" notes={areaLimits} />
          <MlLimitationsNotice title="Global limitations" notes={globalLimits} />
          <MlLimitationsNotice title="Stability limitations" notes={stabilityLimits} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Provenance and integrity</CardTitle>
          <CardDescription>
            Phase 8.6 artifacts the backend consumed, with their recorded verification status and
            generation time. No filesystem paths or checksums are shown.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <dl className="space-y-1.5">
            <MetricRow label="Generated at (UTC)">{generatedAt ?? "Unavailable"}</MetricRow>
          </dl>
          {data.provenance.length === 0 ? (
            <p className="text-xs text-stone-500">No provenance records were returned.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500">
                    <th className="py-2 pr-3 font-medium">Artifact</th>
                    <th className="py-2 pr-3 font-medium">Phase</th>
                    <th className="py-2 pr-3 font-medium">Role</th>
                    <th className="py-2 pr-3 font-medium">Status</th>
                    <th className="py-2 font-medium">Generated</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {data.provenance.map((entry) => (
                    <tr key={`${entry.phase}-${entry.artifact_key}`}>
                      <td className="py-2 pr-3 font-medium text-stone-900">{entry.artifact_key}</td>
                      <td className="py-2 pr-3 text-stone-600">Phase {entry.phase}</td>
                      <td className="py-2 pr-3 text-stone-600">{entry.role ?? "—"}</td>
                      <td className="py-2 pr-3">
                        <Badge
                          variant={
                            entry.exists === true ? "success" : entry.exists === false ? "danger" : "secondary"
                          }
                        >
                          {entry.exists === true
                            ? "Present"
                            : entry.exists === false
                              ? "Missing"
                              : "Unverified"}
                        </Badge>
                      </td>
                      <td className="py-2 text-stone-600">{entry.generated_at_utc ?? "Unavailable"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}

/**
 * Section C (Explainability): the Phase 8.6 descriptive explainability outputs —
 * reference configuration and coverage, cluster feature profiles, feature
 * separation, stability-aware interpretation, geographic context and the
 * verbatim safeguards/provenance. Read-only and descriptive: cluster labels are
 * nominal, no labels, rankings or confidence levels are invented, and an absent
 * stability result is never read as stable.
 */
export function MlExplainabilityPanel({
  data,
  areaName,
}: {
  data: MlExplainabilityResponse;
  areaName: string;
}) {
  return (
    <div className="space-y-6">
      <OverviewCard data={data} areaName={areaName} />
      <ClusterProfilesCard data={data} />
      <FeatureSeparationCard data={data} />
      <StabilityCard data={data} />
      <GeographicContextCard data={data} />
      <LimitsAndProvenanceCard data={data} />
    </div>
  );
}
