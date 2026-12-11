"use client";

import { useState, type ReactNode } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatMetric } from "@/lib/utils";
import type { MlProfile, MlValidationResponse } from "@/types";
import { MlLimitationsNotice } from "./MlLimitationsNotice";

type MlRow = Record<string, string | null>;

const PROFILE_LABELS: Record<MlProfile, string> = {
  dimension_level: "Dimension level",
  indicator_level: "Indicator level",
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

/**
 * Render a single consistent value when every configured spatial gap reports
 * the same number. Never sums across gaps (the same folds are reused by each
 * gap configuration), so counts whose denominators differ stay distinct.
 */
function consistentValue(values: Array<number | null>): string {
  if (values.length === 0 || values.some((value) => value === null)) {
    return "Unavailable";
  }
  const [first] = values;
  return values.every((value) => value === first) ? fmtInt(first) : "Varies by configuration";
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

function FeasibilityBadge({ feasible }: { feasible: boolean | null }) {
  if (feasible === true) {
    return <Badge variant="secondary">Feasible</Badge>;
  }
  if (feasible === false) {
    return <Badge variant="warning">Infeasible</Badge>;
  }
  return <span className="text-stone-500">Unavailable</span>;
}

// -- A. Validation overview --------------------------------------------------

function ValidationOverviewCard({
  data,
  areaName,
}: {
  data: MlValidationResponse;
  areaName: string;
}) {
  const meta = asRecord(data.validation_metadata) ?? {};
  const reference = asRecord(meta["reference"]);
  const coverage = asRecord(data.validation_coverage) ?? asRecord(meta["coverage"]);
  const cohort = coverage ? asRecord(coverage["cohort"]) : null;

  const gapRows = data.gap_comparison.rows;
  const gapFolds = gapRows.map((row) => cellNumber(row, "n_folds"));
  const feasibleFolds = gapRows.map((row) => cellNumber(row, "n_folds_feasible"));
  const infeasibleFolds = gapRows.map((row) => cellNumber(row, "n_folds_infeasible"));
  const validationOrigins = gapRows.map((row) => cellNumber(row, "n_validation_origins"));
  const gapValues = gapRows
    .map((row) => cellNumber(row, "gap_m"))
    .filter((value): value is number => value !== null)
    .sort((a, b) => a - b);

  const refStr = (key: string): string | null => (reference ? asString(reference[key]) : null);
  const refNum = (key: string): number | null => (reference ? asNumber(reference[key]) : null);
  const cohNum = (key: string): number | null => (cohort ? asNumber(cohort[key]) : null);
  const covNum = (key: string): number | null => (coverage ? asNumber(coverage[key]) : null);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Validation overview</CardTitle>
        <CardDescription>
          {asString(meta["phase_title"]) ??
            "Phase 8.5 spatial-fold validation metadata, shown verbatim."}{" "}
          Missing values are reported as Unavailable rather than inferred.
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
          <SubHeading>Origins (distinct populations — not combined)</SubHeading>
          <dl className="space-y-1.5">
            <MetricRow label="Total origins in cohort">{fmtInt(cohNum("total_origins"))}</MetricRow>
            <MetricRow label="Total eligible origins">{fmtInt(cohNum("eligible_origins"))}</MetricRow>
            <MetricRow label="Origins used in reference clustering">
              {fmtInt(refNum("n_reference_origins"))}
            </MetricRow>
            <MetricRow label="Included in profile">{fmtInt(cohNum("included_in_profile"))}</MetricRow>
            <MetricRow label="Validation origins (per configuration)">
              {consistentValue(validationOrigins)}
            </MetricRow>
            <MetricRow label="Excluded origins">{fmtInt(cohNum("excluded_origins"))}</MetricRow>
            <MetricRow label="Excluded (not eligible)">
              {fmtInt(cohNum("excluded_not_eligible"))}
            </MetricRow>
            <MetricRow label="Documented eligible origins">
              {fmtInt(covNum("documented_eligible_origins"))}
            </MetricRow>
          </dl>
          <p className="mt-2 text-[11px] text-stone-500">
            These counts come from different denominators and describe different populations. They
            are listed separately and are never summed or treated as interchangeable.
          </p>
        </div>

        <div>
          <SubHeading>Spatial configuration</SubHeading>
          <dl className="space-y-1.5">
            <MetricRow label="Configured spatial gaps">
              {gapValues.length > 0
                ? gapValues.map((value) => `${fmtMeasure(value, 0)} m`).join(", ")
                : "Unavailable"}
            </MetricRow>
            <MetricRow label="Folds per configuration">{consistentValue(gapFolds)}</MetricRow>
            <MetricRow label="Feasible folds per configuration">
              {consistentValue(feasibleFolds)}
            </MetricRow>
            <MetricRow label="Infeasible folds per configuration">
              {consistentValue(infeasibleFolds)}
            </MetricRow>
          </dl>
        </div>
      </CardContent>
    </Card>
  );
}

// -- B. Spatial-gap comparison ----------------------------------------------

function GapComparisonCard({ data }: { data: MlValidationResponse }) {
  const rows = data.gap_comparison.rows
    .map((row) => ({
      gap: cellNumber(row, "gap_m"),
      blockSize: cellNumber(row, "block_size_m"),
      folds: cellNumber(row, "n_folds"),
      feasible: cellNumber(row, "n_folds_feasible"),
      infeasible: cellNumber(row, "n_folds_infeasible"),
      meanAri: cellNumber(row, "mean_val_ari"),
      minAri: cellNumber(row, "min_val_ari"),
      meanNmi: cellNumber(row, "mean_val_nmi"),
      meanConsistency: cellNumber(row, "mean_consistency"),
      pooledConsistency: cellNumber(row, "pooled_consistency"),
      minRetention: cellNumber(row, "min_retention_fraction"),
      excludedTraining: cellNumber(row, "total_excluded_training"),
      validationOrigins: cellNumber(row, "n_validation_origins"),
      scoredOrigins: cellNumber(row, "n_scored_validation_origins"),
      unassigned: cellNumber(row, "n_unassigned_validation_origins"),
      note: cell(row, "note"),
    }))
    .sort((a, b) => (a.gap ?? 0) - (b.gap ?? 0));

  const note = rows.map((row) => row.note).find((value) => value !== null) ?? null;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Spatial-gap comparison</CardTitle>
        <CardDescription>
          Each configured spatial gap is reported separately. Results are not combined into a single
          score.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {rows.length === 0 ? (
          <p className="text-xs text-stone-500">
            No spatial-gap comparison rows were returned for this profile.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1120px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500">
                  <th className="py-2 pr-3 font-medium">Gap (m)</th>
                  <th className="py-2 pr-3 font-medium">Block size (m)</th>
                  <th className="py-2 pr-3 font-medium text-right">Folds</th>
                  <th className="py-2 pr-3 font-medium text-right">Feasible</th>
                  <th className="py-2 pr-3 font-medium text-right">Infeasible</th>
                  <th className="py-2 pr-3 font-medium text-right">Mean ARI</th>
                  <th className="py-2 pr-3 font-medium text-right">Min ARI</th>
                  <th className="py-2 pr-3 font-medium text-right">Mean NMI</th>
                  <th className="py-2 pr-3 font-medium text-right">Mean consistency</th>
                  <th className="py-2 pr-3 font-medium text-right">Pooled consistency</th>
                  <th className="py-2 pr-3 font-medium text-right">Min retention</th>
                  <th className="py-2 pr-3 font-medium text-right">Excluded training</th>
                  <th className="py-2 pr-3 font-medium text-right">Validation origins</th>
                  <th className="py-2 pr-3 font-medium text-right">Scored origins</th>
                  <th className="py-2 font-medium text-right">Unassigned</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {rows.map((row, index) => (
                  <tr key={row.gap ?? `row-${index}`}>
                    <td className="py-2 pr-3 font-medium text-stone-900">
                      {row.gap === null ? "Unavailable" : fmtMeasure(row.gap, 0)}
                    </td>
                    <td className="py-2 pr-3 text-stone-700">{fmtMeasure(row.blockSize, 0)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtInt(row.folds)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtInt(row.feasible)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtInt(row.infeasible)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(row.meanAri, 3)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(row.minAri, 3)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(row.meanNmi, 3)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">
                      {fmtNum(row.meanConsistency, 3)}
                    </td>
                    <td className="py-2 pr-3 text-right text-stone-700">
                      {fmtNum(row.pooledConsistency, 3)}
                    </td>
                    <td className="py-2 pr-3 text-right text-stone-700">
                      {fmtNum(row.minRetention, 3)}
                    </td>
                    <td className="py-2 pr-3 text-right text-stone-700">
                      {fmtInt(row.excludedTraining)}
                    </td>
                    <td className="py-2 pr-3 text-right text-stone-700">
                      {fmtInt(row.validationOrigins)}
                    </td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtInt(row.scoredOrigins)}</td>
                    <td className="py-2 text-right text-stone-700">{fmtInt(row.unassigned)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {note && <p className="text-[11px] text-stone-500">{note}</p>}

        <ul className="list-disc space-y-1.5 pl-5 text-xs text-stone-700">
          <li>
            Gap 500 is a sensitivity configuration, not an empirically established
            spatial-independence distance, and it does not prove independence.
          </li>
          <li>
            Results are shown per gap and are never merged into a single synthetic validation score.
          </li>
          <li>A larger gap does not automatically mean better validation.</li>
          <li>
            Gap-specific values remain tied to their recorded gap; nothing is interpolated between
            configurations.
          </li>
        </ul>
      </CardContent>
    </Card>
  );
}

// -- C. Fold-level results ---------------------------------------------------

function FoldLevelCard({ data }: { data: MlValidationResponse }) {
  const rows = data.spatial_fold_validation.rows
    .map((row) => ({
      gap: cellNumber(row, "gap_m"),
      foldId: cell(row, "fold_id"),
      feasible: cellBool(row, "feasible"),
      validation: cellNumber(row, "n_validation"),
      retainedTraining: cellNumber(row, "n_retained_training"),
      excludedTraining: cellNumber(row, "n_excluded_training"),
      retention: cellNumber(row, "retention_fraction"),
      clustersTrain: cellNumber(row, "n_clusters_train"),
      clustersVal: cellNumber(row, "n_clusters_val"),
      scored: cellNumber(row, "n_scored_validation"),
      unassigned: cellNumber(row, "n_unassigned_validation"),
      ari: cellNumber(row, "val_vs_reference_ari"),
      nmi: cellNumber(row, "val_vs_reference_nmi"),
      agreement: cellNumber(row, "val_vs_reference_agreement"),
      assignmentMethod: cell(row, "assignment_method"),
      reason: cell(row, "feasibility_reason"),
    }))
    .sort((a, b) => (a.gap ?? 0) - (b.gap ?? 0) || Number(a.foldId ?? 0) - Number(b.foldId ?? 0));

  const infeasible = rows.filter((row) => row.feasible === false);
  const allInfeasible = rows.length > 0 && infeasible.length === rows.length;

  const methodsUsed = Array.from(
    new Set(rows.map((row) => row.assignmentMethod).filter((value): value is string => value !== null))
  );
  const assignmentMethods = asRecord(asRecord(data.validation_metadata)?.["assignment_methods"]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Fold-level results</CardTitle>
        <CardDescription>
          Held-out fold evidence for every configured gap. Infeasible folds are kept visible and
          their unavailable metrics are shown as Unavailable rather than as zero.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {rows.length === 0 ? (
          <p className="text-xs text-stone-500">
            No fold-level validation rows were returned for this profile.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1280px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500">
                  <th className="py-2 pr-3 font-medium">Gap (m)</th>
                  <th className="py-2 pr-3 font-medium">Fold</th>
                  <th className="py-2 pr-3 font-medium">Status</th>
                  <th className="py-2 pr-3 font-medium text-right">Validation</th>
                  <th className="py-2 pr-3 font-medium text-right">Retained training</th>
                  <th className="py-2 pr-3 font-medium text-right">Excluded training</th>
                  <th className="py-2 pr-3 font-medium text-right">Retention</th>
                  <th className="py-2 pr-3 font-medium text-right">Clusters (train/val)</th>
                  <th className="py-2 pr-3 font-medium text-right">Scored</th>
                  <th className="py-2 pr-3 font-medium text-right">Unassigned</th>
                  <th className="py-2 pr-3 font-medium text-right">ARI</th>
                  <th className="py-2 pr-3 font-medium text-right">NMI</th>
                  <th className="py-2 pr-3 font-medium text-right">Agreement</th>
                  <th className="py-2 pr-3 font-medium">Assignment</th>
                  <th className="py-2 font-medium">Feasibility reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {rows.map((row, index) => (
                  <tr key={`${row.gap ?? "?"}-${row.foldId ?? index}`}>
                    <td className="py-2 pr-3 text-stone-700">
                      {row.gap === null ? "Unavailable" : fmtMeasure(row.gap, 0)}
                    </td>
                    <td className="py-2 pr-3 font-medium text-stone-900">{row.foldId ?? "Unavailable"}</td>
                    <td className="py-2 pr-3">
                      <FeasibilityBadge feasible={row.feasible} />
                    </td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtInt(row.validation)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">
                      {fmtInt(row.retainedTraining)}
                    </td>
                    <td className="py-2 pr-3 text-right text-stone-700">
                      {fmtInt(row.excludedTraining)}
                    </td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(row.retention, 3)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">
                      {`${fmtInt(row.clustersTrain)} / ${fmtInt(row.clustersVal)}`}
                    </td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtInt(row.scored)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtInt(row.unassigned)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(row.ari, 3)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(row.nmi, 3)}</td>
                    <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(row.agreement, 3)}</td>
                    <td className="py-2 pr-3 text-stone-600">{row.assignmentMethod ?? "Unavailable"}</td>
                    <td className="py-2 text-stone-600">
                      {row.feasible === false ? row.reason ?? "Unavailable" : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {allInfeasible && (
          <Alert variant="danger">
            <AlertTitle>No feasible folds</AlertTitle>
            <AlertDescription>
              Every fold at every configured gap is infeasible, so no scorable held-out evidence
              exists for this profile. This must not be read as a positive stability result.
            </AlertDescription>
          </Alert>
        )}

        {!allInfeasible && infeasible.length > 0 && (
          <MlLimitationsNotice
            title="Infeasible folds (retained, not hidden)"
            warnings={infeasible.map(
              (row) =>
                `Gap ${row.gap === null ? "Unavailable" : fmtMeasure(row.gap, 0)} m · fold ${
                  row.foldId ?? "?"
                }: ${row.reason ?? "Unavailable"}`
            )}
          />
        )}

        {!allInfeasible && infeasible.length === 0 && rows.length > 0 && (
          <p className="text-xs text-stone-500">No infeasible folds were reported for this profile.</p>
        )}

        {methodsUsed.length > 0 && (
          <dl className="space-y-1.5">
            {methodsUsed.map((method) => (
              <MetricRow key={method} label={`Assignment method — ${method}`}>
                {assignmentMethods ? asString(assignmentMethods[method]) ?? "Unavailable" : "Unavailable"}
              </MetricRow>
            ))}
          </dl>
        )}

        <p className="text-[11px] text-stone-500">
          Fold-level ARI, NMI and agreement compare held-out assignments against the reference
          clustering. They describe internal consistency only — not supervised predictive accuracy,
          and not scientific validity. Retention is a fraction of the eligible training origins kept
          at a given spatial gap.
        </p>
      </CardContent>
    </Card>
  );
}

// -- D. Cluster stability and profiles --------------------------------------

function ClusterStabilityCard({ data }: { data: MlValidationResponse }) {
  const sizeRows = data.cluster_sizes.rows.map((row, index) => ({
    key: `${cell(row, "cluster_label") ?? index}`,
    label: cell(row, "cluster_label") ?? "Unavailable",
    isNoise: cellBool(row, "is_noise") === true,
    origins: cellNumber(row, "n_origins"),
    pctEligible: cellNumber(row, "pct_of_eligible"),
    pctClustered: cellNumber(row, "pct_of_clustered"),
  }));

  const profileTable = data.cluster_profiles;
  const features: string[] = [];
  const featureSeen = new Set<string>();
  for (const row of profileTable.rows) {
    const feature = cell(row, "feature");
    if (feature && !featureSeen.has(feature)) {
      featureSeen.add(feature);
      features.push(feature);
    }
  }
  const clusterMap = new Map<string, boolean>();
  for (const row of profileTable.rows) {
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
    min: cellNumber(row, "min"),
    max: cellNumber(row, "max"),
    missing: cellNumber(row, "missing_count"),
  });

  // Pairwise training agreement is optional and may be present but all-null.
  const stabilityRoot = asRecord(data.stability_summary);
  const pairwiseRoot = stabilityRoot ? asRecord(stabilityRoot["pairwise_training_agreement"]) : null;
  const pairwiseRows: Array<{
    gap: number;
    pair: string;
    ari: number | null;
    nmi: number | null;
    common: number | null;
  }> = [];
  if (pairwiseRoot) {
    for (const [gapKey, pairsValue] of Object.entries(pairwiseRoot)) {
      const pairs = asRecord(pairsValue);
      if (!pairs) {
        continue;
      }
      const gap = Number(gapKey);
      for (const [pairKey, entryValue] of Object.entries(pairs)) {
        const entry = asRecord(entryValue);
        pairwiseRows.push({
          gap: Number.isFinite(gap) ? gap : NaN,
          pair: pairKey,
          ari: entry ? asNumber(entry["adjusted_rand_index"]) : null,
          nmi: entry ? asNumber(entry["normalized_mutual_info"]) : null,
          common: entry ? asNumber(entry["n_common_origins"]) : null,
        });
      }
    }
  }
  const hasPairwise = pairwiseRows.some((row) => row.ari !== null || row.nmi !== null);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Cluster stability and profiles</CardTitle>
        <CardDescription>
          Cluster-level summaries recorded by Phase 8.5, shown separately from the fold-level
          metrics. Cluster labels are nominal identifiers — they are not ranked categories.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <div>
          <SubHeading>Cluster sizes</SubHeading>
          {sizeRows.length === 0 ? (
            <p className="text-xs text-stone-500">No cluster-size rows were returned.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[520px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500">
                    <th className="py-2 pr-3 font-medium">Cluster</th>
                    <th className="py-2 pr-3 font-medium text-right">Origins</th>
                    <th className="py-2 pr-3 font-medium text-right">Pct of eligible</th>
                    <th className="py-2 font-medium text-right">Pct of clustered</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {sizeRows.map((row) => (
                    <tr key={row.key}>
                      <td className="py-2 pr-3">
                        <span className="font-medium text-stone-900">Cluster {row.label}</span>
                        {row.isNoise && (
                          <Badge variant="warning" className="ml-2">
                            Noise
                          </Badge>
                        )}
                      </td>
                      <td className="py-2 pr-3 text-right text-stone-700">{fmtInt(row.origins)}</td>
                      <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(row.pctEligible, 3)}</td>
                      <td className="py-2 text-right text-stone-700">{fmtNum(row.pctClustered, 3)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div>
          <SubHeading>Cluster feature profiles</SubHeading>
          {features.length === 0 ? (
            <p className="text-xs text-stone-500">No cluster profile rows were returned.</p>
          ) : (
            <>
              <div className="mb-3 flex flex-wrap items-center gap-2">
                <label htmlFor="ml-validation-feature" className="text-xs font-medium text-stone-600">
                  Feature
                </label>
                <select
                  id="ml-validation-feature"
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
                      <th className="py-2 pr-3 font-medium">Cluster</th>
                      <th className="py-2 pr-3 font-medium text-right">Origins</th>
                      <th className="py-2 pr-3 font-medium text-right">Mean</th>
                      <th className="py-2 pr-3 font-medium text-right">Median</th>
                      <th className="py-2 pr-3 font-medium text-right">Std</th>
                      <th className="py-2 pr-3 font-medium text-right">Min</th>
                      <th className="py-2 pr-3 font-medium text-right">Max</th>
                      <th className="py-2 font-medium text-right">Missing</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-100">
                    {clusters.map((cluster) => {
                      const stats = statsOf(
                        profileTable.rows.find(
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
                          <td className="py-2 pr-3 text-right text-stone-700">
                            {fmtInt(stats.origins)}
                          </td>
                          <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.mean, 3)}</td>
                          <td className="py-2 pr-3 text-right text-stone-700">
                            {fmtNum(stats.median, 3)}
                          </td>
                          <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.std, 3)}</td>
                          <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.min, 3)}</td>
                          <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(stats.max, 3)}</td>
                          <td className="py-2 text-right text-stone-600">{fmtInt(stats.missing)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <p className="mt-2 text-[11px] text-stone-500">
                Values are shown on each feature&apos;s native recorded scale; the API does not attach
                explicit unit metadata. Cluster profiles are descriptive, not causal.
              </p>
            </>
          )}
        </div>

        {hasPairwise && (
          <div>
            <SubHeading>Pairwise training-fold agreement</SubHeading>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500">
                    <th className="py-2 pr-3 font-medium">Gap (m)</th>
                    <th className="py-2 pr-3 font-medium">Fold pair</th>
                    <th className="py-2 pr-3 font-medium text-right">ARI</th>
                    <th className="py-2 pr-3 font-medium text-right">NMI</th>
                    <th className="py-2 font-medium text-right">Common origins</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {pairwiseRows.map((row, index) => (
                    <tr key={`${row.gap}-${row.pair}-${index}`}>
                      <td className="py-2 pr-3 text-stone-700">
                        {Number.isFinite(row.gap) ? fmtMeasure(row.gap, 0) : "Unavailable"}
                      </td>
                      <td className="py-2 pr-3 font-medium text-stone-900">{row.pair}</td>
                      <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(row.ari, 3)}</td>
                      <td className="py-2 pr-3 text-right text-stone-700">{fmtNum(row.nmi, 3)}</td>
                      <td className="py-2 text-right text-stone-700">{fmtInt(row.common)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-[11px] text-stone-500">
              Agreement between the clusterings fitted on different training folds. This is internal
              consistency only and does not establish scientific validity.
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// -- E. Coverage, alignment and provenance ----------------------------------

function CoverageProvenanceCard({ data }: { data: MlValidationResponse }) {
  const meta = asRecord(data.validation_metadata) ?? {};
  const coverage = asRecord(data.validation_coverage) ?? asRecord(meta["coverage"]);
  const foldPlans = asRecord(meta["fold_plans"]);
  const reproducibility = asRecord(meta["reproducibility"]);

  const covStr = (key: string): string | null => (coverage ? asString(coverage[key]) : null);
  const covNum = (key: string): number | null => (coverage ? asNumber(coverage[key]) : null);

  const reconciliationRows = foldPlans
    ? Object.entries(foldPlans)
        .map(([gapKey, planValue]) => {
          const plan = asRecord(planValue);
          const reconciliation = plan ? asRecord(plan["reconciliation"]) : null;
          if (!reconciliation) {
            return null;
          }
          const gap = Number(gapKey);
          return {
            key: gapKey,
            gap: Number.isFinite(gap) ? gap : null,
            totalValidation: asNumber(reconciliation["total_validation_origins"]),
            gapExcludedTraining: asNumber(reconciliation["reported_gap_excluded_training"]),
            perFoldMatch: asBoolean(reconciliation["per_fold_counts_match"]),
            gapAccountingMatch: asBoolean(reconciliation["reported_gap_accounting_matches"]),
            retentionMatch: asBoolean(reconciliation["min_retention_matches_diagnostics"]),
            foldDesign: asString(reconciliation["fold_design_reused"]),
          };
        })
        .filter((row): row is NonNullable<typeof row> => row !== null)
        .sort((a, b) => (a.gap ?? 0) - (b.gap ?? 0))
    : [];

  const generatedAt =
    (reproducibility ? asString(reproducibility["generated_at_utc"]) : null) ??
    data.provenance.map((entry) => entry.generated_at_utc).find((value) => Boolean(value)) ??
    null;

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Coverage and alignment</CardTitle>
          <CardDescription>
            Coverage, coordinate-reference and fold-design reconciliation metadata recorded by Phase
            8.5.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <dl className="space-y-1.5">
            <MetricRow label="Documented eligible origins">
              {fmtInt(covNum("documented_eligible_origins"))}
            </MetricRow>
            <MetricRow label="Reference origins">{fmtInt(covNum("reference_origins"))}</MetricRow>
            <MetricRow label="Coordinate origins">{fmtInt(covNum("coordinate_origins"))}</MetricRow>
            <MetricRow label="Excluded (missing coordinates)">
              {fmtInt(covNum("excluded_missing_coordinates"))}
            </MetricRow>
            <MetricRow label="Metric CRS">{covStr("metric_crs") ?? "Unavailable"}</MetricRow>
            <MetricRow label="Moran's I (walkability reference)">
              {fmtNum(covNum("moran_i_reference_walkability_score"), 3)}
            </MetricRow>
          </dl>
          {(() => {
            const note = covStr("moran_i_note");
            return note ? <p className="text-[11px] text-stone-500">{note}</p> : null;
          })()}

          <div>
            <SubHeading>Fold-design reconciliation</SubHeading>
            {reconciliationRows.length === 0 ? (
              <p className="text-xs text-stone-500">No reconciliation metadata was returned.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[720px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-stone-200 text-stone-500">
                      <th className="py-2 pr-3 font-medium">Gap (m)</th>
                      <th className="py-2 pr-3 font-medium text-right">Total validation</th>
                      <th className="py-2 pr-3 font-medium text-right">Gap-excluded training</th>
                      <th className="py-2 pr-3 font-medium">Per-fold counts match</th>
                      <th className="py-2 pr-3 font-medium">Gap accounting matches</th>
                      <th className="py-2 pr-3 font-medium">Retention matches</th>
                      <th className="py-2 font-medium">Fold design reused</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-100">
                    {reconciliationRows.map((row) => (
                      <tr key={row.key}>
                        <td className="py-2 pr-3 font-medium text-stone-900">
                          {row.gap === null ? "Unavailable" : fmtMeasure(row.gap, 0)}
                        </td>
                        <td className="py-2 pr-3 text-right text-stone-700">
                          {fmtInt(row.totalValidation)}
                        </td>
                        <td className="py-2 pr-3 text-right text-stone-700">
                          {fmtInt(row.gapExcludedTraining)}
                        </td>
                        <td className="py-2 pr-3 text-stone-700">{yesNo(row.perFoldMatch)}</td>
                        <td className="py-2 pr-3 text-stone-700">{yesNo(row.gapAccountingMatch)}</td>
                        <td className="py-2 pr-3 text-stone-700">{yesNo(row.retentionMatch)}</td>
                        <td className="py-2 text-stone-600">{row.foldDesign ?? "Unavailable"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Provenance and integrity</CardTitle>
          <CardDescription>
            Phase 8.5 artifacts the backend consumed, with their recorded verification status and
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
                            entry.exists === true
                              ? "success"
                              : entry.exists === false
                                ? "danger"
                                : "secondary"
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

// -- F. Limitations and safeguards ------------------------------------------

function LimitationsCard({ data }: { data: MlValidationResponse }) {
  const meta = asRecord(data.validation_metadata) ?? {};
  const caveats = asRecord(meta["caveats"]);
  const areaCaveats = caveats ? stringList(caveats["area"]) : [];
  const globalCaveats = caveats ? stringList(caveats["global"]) : [];
  const gapInterpretation = asString(meta["gap_interpretation"]);

  const stabilityRoot = asRecord(data.stability_summary);
  const stabilityLimitations = stabilityRoot ? stringList(stabilityRoot["limitations"]) : [];

  return (
    <Card>
      <CardHeader>
        <CardTitle>Limitations and safeguards</CardTitle>
        <CardDescription>
          Scientific limitations and safeguards are carried verbatim from the backend; nothing is
          hidden or reworded.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <MlLimitationsNotice
          title="Backend safeguards"
          notes={data.safeguards}
          warnings={stabilityLimitations}
        />
        <MlLimitationsNotice title="Area-specific caveats" notes={areaCaveats} />
        <MlLimitationsNotice title="Global caveats" notes={globalCaveats} />
        <MlLimitationsNotice
          title="Gap interpretation"
          notes={gapInterpretation ? [gapInterpretation] : []}
        />

        <ul className="list-disc space-y-1.5 pl-5 text-xs text-stone-700">
          <li>Internal clustering consistency is not proof of scientific validity.</li>
          <li>Spatial gaps do not prove independence of observations.</li>
          <li>Gap 500 is sensitivity analysis only, not an empirical independence distance.</li>
          <li>The Walkability Score is not ground truth.</li>
          <li>
            Infeasible folds remain part of the evidence and are never hidden, omitted, or replaced
            with a zero score.
          </li>
          <li>
            These validation metrics are not supervised predictive accuracy; there is no independent
            observed target and no predictive model.
          </li>
        </ul>
      </CardContent>
    </Card>
  );
}

/**
 * Section D (Validation Analysis): the Phase 8.5 spatial-fold validation
 * outputs — reference configuration and coverage, per-gap comparison, fold-level
 * evidence, cluster stability/profiles, coverage/alignment/provenance and the
 * verbatim safeguards. Read-only and descriptive: infeasible folds stay visible,
 * missing metrics are never shown as zero, per-gap results are never summed into
 * one score, and Gap 500 is described as sensitivity analysis only.
 */
export function MlValidationPanel({
  data,
  areaName,
}: {
  data: MlValidationResponse;
  areaName: string;
}) {
  return (
    <div className="space-y-6">
      <ValidationOverviewCard data={data} areaName={areaName} />
      <GapComparisonCard data={data} />
      <FoldLevelCard data={data} />
      <ClusterStabilityCard data={data} />
      <CoverageProvenanceCard data={data} />
      <LimitationsCard data={data} />
    </div>
  );
}
