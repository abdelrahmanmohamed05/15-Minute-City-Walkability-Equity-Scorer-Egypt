import type { ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type {
  MlAvailabilityProfile,
  MlAvailabilityResponse,
  MlBundleValidationStatus,
  MlCheckStatus,
  MlProfile,
} from "@/types";
import { MlKeyValueBlock } from "./MlKeyValueBlock";
import { MlLimitationsNotice } from "./MlLimitationsNotice";

const PROFILE_LABELS: Record<MlProfile, string> = {
  dimension_level: "Dimension level",
  indicator_level: "Indicator level",
};

function profileLabel(profile: string): string {
  return PROFILE_LABELS[profile as MlProfile] ?? profile;
}

const VALIDATION_LABELS: Record<MlBundleValidationStatus, string> = {
  complete: "Complete",
  incomplete: "Incomplete",
  invalid: "Invalid",
  incompatible: "Incompatible",
  missing: "Missing",
  stale: "Stale",
};

type BadgeVariant = "success" | "warning" | "danger" | "secondary" | "outline";

const VALIDATION_BADGES: Record<MlBundleValidationStatus, BadgeVariant> = {
  complete: "success",
  incomplete: "warning",
  invalid: "danger",
  incompatible: "danger",
  missing: "secondary",
  stale: "warning",
};

const CHECK_STATUS_LABELS: Record<MlCheckStatus, string> = {
  ok: "Verified",
  missing: "Missing",
  size_mismatch: "Size mismatch",
  checksum_mismatch: "Checksum mismatch",
  unreadable: "Unreadable",
  not_checked: "Not checked",
};

const CHECK_STATUS_BADGES: Record<MlCheckStatus, BadgeVariant> = {
  ok: "success",
  missing: "danger",
  size_mismatch: "warning",
  checksum_mismatch: "warning",
  unreadable: "danger",
  not_checked: "secondary",
};

function formatCount(value: number | null): string {
  return value === null || value === undefined ? "Unavailable" : value.toLocaleString("en-US");
}

function formatBytes(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "Unavailable";
  }
  if (value < 1024) {
    return `${value} B`;
  }
  const units = ["KB", "MB", "GB", "TB"];
  let size = value / 1024;
  let unitIndex = 0;
  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024;
    unitIndex += 1;
  }
  return `${size.toFixed(size >= 10 ? 0 : 1)} ${units[unitIndex]}`;
}

function MetricRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
      <dt className="shrink-0 text-[11px] font-medium text-stone-500">{label}</dt>
      <dd className="min-w-0 break-words text-xs text-stone-800 sm:text-right">{children}</dd>
    </div>
  );
}

function ProfileAvailabilityCard({ data }: { data: MlAvailabilityResponse }) {
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>Profile availability</CardTitle>
            <CardDescription>
              Phase 8 machine-learning bundles the backend reports for this area. Availability means
              a bundle exists and its manifest validates — it does not imply scientific validity.
            </CardDescription>
          </div>
          <Badge variant="secondary">
            {data.available_profiles.length} of {data.profiles.length} profile
            {data.profiles.length === 1 ? "" : "s"} available
          </Badge>
        </div>
      </CardHeader>
      <CardContent>
        {data.profiles.length === 0 ? (
          <p className="text-xs text-stone-500">The backend reports no profiles for this area.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-stone-200 text-stone-500">
                  <th className="py-2 pr-3 font-medium">Profile</th>
                  <th className="py-2 pr-3 font-medium">Availability</th>
                  <th className="py-2 pr-3 font-medium">Validation status</th>
                  <th className="py-2 pr-3 font-medium">Validity</th>
                  <th className="py-2 pr-3 font-medium text-right">Clustered origins</th>
                  <th className="py-2 pr-3 font-medium text-right">Input origins</th>
                  <th className="py-2 pr-3 font-medium text-right">Features</th>
                  <th className="py-2 font-medium">Stability confidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {data.profiles.map((entry) => (
                  <tr key={entry.profile}>
                    <td className="py-2.5 pr-3 font-medium text-stone-900">
                      {profileLabel(entry.profile)}
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge variant={entry.available ? "success" : "warning"}>
                        {entry.available ? "Available" : "Unavailable"}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge variant={VALIDATION_BADGES[entry.validation_status]}>
                        {VALIDATION_LABELS[entry.validation_status]}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge variant={entry.valid ? "success" : "danger"}>
                        {entry.valid ? "Valid" : "Not valid"}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-3 text-right text-stone-700">
                      {formatCount(entry.n_clustered_origins)}
                    </td>
                    <td className="py-2.5 pr-3 text-right text-stone-700">
                      {formatCount(entry.n_input_origins)}
                    </td>
                    <td className="py-2.5 pr-3 text-right text-stone-700">
                      {formatCount(entry.feature_count)}
                    </td>
                    <td className="py-2.5 text-stone-600">
                      {entry.stability_confidence ?? "Unavailable"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function SelectedProfileCard({
  selected,
  selectedProfile,
}: {
  selected: MlAvailabilityProfile | null;
  selectedProfile: MlProfile;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Selected profile configuration</CardTitle>
        <CardDescription>
          Recorded settings for the {profileLabel(selectedProfile)} profile, shown exactly as the
          backend reports them. Missing values are left blank rather than inferred.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {!selected ? (
          <p className="text-xs text-stone-500">
            The backend does not report this profile for the selected area.
          </p>
        ) : (
          <>
            <dl className="space-y-1.5">
              <MetricRow label="Profile">{profileLabel(selected.profile)}</MetricRow>
              {selected.profile_internal && (
                <MetricRow label="Internal profile">{selected.profile_internal}</MetricRow>
              )}
              <MetricRow label="Bundle ID">{selected.bundle_id ?? "Unavailable"}</MetricRow>
              <MetricRow label="Alignment key">{selected.alignment_key ?? "Unavailable"}</MetricRow>
              <MetricRow label="Manifest schema version">
                {selected.manifest_schema_version ?? "Unavailable"}
              </MetricRow>
              <MetricRow label="Manifest generated">
                {selected.manifest_generated_at_utc ?? "Unavailable"}
              </MetricRow>
              <MetricRow label="Clustered origins">
                {formatCount(selected.n_clustered_origins)}
              </MetricRow>
              <MetricRow label="Input origins">{formatCount(selected.n_input_origins)}</MetricRow>
              <MetricRow label="Feature count">{formatCount(selected.feature_count)}</MetricRow>
              <MetricRow label="Stability confidence">
                {selected.stability_confidence ?? "Unavailable"}
              </MetricRow>
            </dl>

            <div>
              <p className="text-[11px] font-medium text-stone-500">Feature names</p>
              {selected.feature_names.length > 0 ? (
                <div className="mt-1 flex flex-wrap gap-1">
                  {selected.feature_names.map((name) => (
                    <Badge key={name} variant="outline" className="font-normal">
                      {name}
                    </Badge>
                  ))}
                </div>
              ) : (
                <p className="mt-1 text-xs text-stone-500">Unavailable</p>
              )}
            </div>

            <div>
              <p className="text-[11px] font-medium text-stone-500">
                Recommended clustering configuration
              </p>
              <p className="mt-0.5 text-[11px] text-stone-400">
                Algorithm, cluster count and related settings are shown only when Phase 8.4 recorded
                them.
              </p>
              <div className="mt-1.5 rounded-lg border border-stone-200 bg-stone-50/60 p-3">
                <MlKeyValueBlock data={selected.recommended_configuration} />
              </div>
            </div>

            <div>
              <p className="text-[11px] font-medium text-stone-500">Phases present</p>
              {selected.phases_present.length > 0 ? (
                <div className="mt-1 flex flex-wrap gap-1">
                  {selected.phases_present.map((phase) => (
                    <Badge key={phase} variant="secondary" className="font-normal">
                      Phase {phase}
                    </Badge>
                  ))}
                </div>
              ) : (
                <p className="mt-1 text-xs text-stone-500">Unavailable</p>
              )}
            </div>

            <div>
              <p className="text-[11px] font-medium text-stone-500">Phase generation metadata</p>
              <div className="mt-1.5 rounded-lg border border-stone-200 bg-stone-50/60 p-3">
                <MlKeyValueBlock data={selected.phase_generated_at_utc} />
              </div>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}

function ArtifactSummaryCard({ selected }: { selected: MlAvailabilityProfile | null }) {
  const artifacts = selected?.artifacts ?? [];
  const provenanceByKey = new Map(
    (selected?.provenance ?? []).map((provenance) => [provenance.artifact_key, provenance])
  );
  const verifiedCount = artifacts.filter((artifact) => artifact.status === "ok").length;
  const statusCounts = artifacts.reduce<Partial<Record<MlCheckStatus, number>>>((acc, artifact) => {
    acc[artifact.status] = (acc[artifact.status] ?? 0) + 1;
    return acc;
  }, {});

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>Artifacts and provenance</CardTitle>
            <CardDescription>
              Manifest-declared artifacts and their on-disk verification status. Only artifact keys
              and relative labels are shown; no local filesystem paths are exposed.
            </CardDescription>
          </div>
          {selected && (
            <Badge variant="secondary">
              {verifiedCount} of {artifacts.length} verified
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {!selected || artifacts.length === 0 ? (
          <p className="text-xs text-stone-500">No artifacts are declared for this profile.</p>
        ) : (
          <>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(statusCounts).map(([status, count]) => (
                <Badge key={status} variant={CHECK_STATUS_BADGES[status as MlCheckStatus]}>
                  {CHECK_STATUS_LABELS[status as MlCheckStatus]}: {count}
                </Badge>
              ))}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500">
                    <th className="py-2 pr-3 font-medium">Artifact</th>
                    <th className="py-2 pr-3 font-medium">Phase</th>
                    <th className="py-2 pr-3 font-medium">Role</th>
                    <th className="py-2 pr-3 font-medium">Status</th>
                    <th className="py-2 pr-3 font-medium text-right">Size</th>
                    <th className="py-2 font-medium">Generated</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {artifacts.map((artifact) => {
                    const provenance = provenanceByKey.get(artifact.artifact_key);
                    return (
                      <tr key={`${artifact.phase}-${artifact.artifact_key}`}>
                        <td className="py-2 pr-3">
                          <span className="block font-medium text-stone-900">
                            {artifact.artifact_key}
                          </span>
                          {artifact.required && (
                            <span className="text-[10px] uppercase tracking-wide text-stone-400">
                              required
                            </span>
                          )}
                        </td>
                        <td className="py-2 pr-3 text-stone-600">Phase {artifact.phase}</td>
                        <td className="py-2 pr-3 text-stone-600">{artifact.role ?? "—"}</td>
                        <td className="py-2 pr-3">
                          <Badge variant={CHECK_STATUS_BADGES[artifact.status]}>
                            {CHECK_STATUS_LABELS[artifact.status]}
                          </Badge>
                        </td>
                        <td className="py-2 pr-3 text-right text-stone-700">
                          {formatBytes(provenance?.size_bytes)}
                        </td>
                        <td className="py-2 text-stone-600">
                          {provenance?.generated_at_utc ?? "Unavailable"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}

function LimitationsCard({
  data,
  selected,
}: {
  data: MlAvailabilityResponse;
  selected: MlAvailabilityProfile | null;
}) {
  const globalTrimmed = new Set(data.global_limitations.map((item) => item.trim()));
  const areaOnlyLimitations = data.limitations.filter((item) => !globalTrimmed.has(item.trim()));
  const warningMessages = (selected?.warnings ?? []).map((issue) => issue.message);
  const errorMessages = (selected?.errors ?? []).map((issue) => issue.message);
  const hasAny =
    data.global_limitations.length +
      areaOnlyLimitations.length +
      warningMessages.length +
      errorMessages.length >
    0;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Limitations and safeguards</CardTitle>
        <CardDescription>
          Scientific limitations and validation messages are carried verbatim from the backend;
          nothing is hidden or reworded.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <MlLimitationsNotice
          title="Project-wide limitations"
          notes={data.global_limitations}
        />
        <MlLimitationsNotice
          title="Area-specific limitations"
          notes={areaOnlyLimitations}
        />
        <MlLimitationsNotice
          title="Validation messages"
          warnings={warningMessages}
          errors={errorMessages}
        />
        {!hasAny && (
          <p className="text-xs text-stone-500">
            No limitations or validation messages were reported for this area.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

/**
 * Section A (ML overview): profile availability, the selected profile's
 * recorded configuration, artifact/provenance status and every scientific
 * limitation. Read-only — it explains what the backend reports and never
 * fabricates missing values.
 */
export function MlAvailabilityPanel({
  data,
  selectedProfile,
}: {
  data: MlAvailabilityResponse;
  selectedProfile: MlProfile;
}) {
  const selected = data.profiles.find((entry) => entry.profile === selectedProfile) ?? null;

  return (
    <div className="space-y-6">
      <ProfileAvailabilityCard data={data} />
      <SelectedProfileCard selected={selected} selectedProfile={selectedProfile} />
      <ArtifactSummaryCard selected={selected} />
      <LimitationsCard data={data} selected={selected} />
    </div>
  );
}
