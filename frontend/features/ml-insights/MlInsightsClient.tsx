"use client";

import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { AreaGateAlerts } from "@/components/layout/AreaGateAlerts";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useMlAvailability } from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import type { MlProfile } from "@/types";

const ML_PROFILE_OPTIONS: ReadonlyArray<{ value: MlProfile; label: string }> = [
  { value: "dimension_level", label: "Dimension level" },
  { value: "indicator_level", label: "Indicator level" },
];

function formatCount(value: number | null): string {
  return value === null ? "Unavailable" : value.toLocaleString("en-US");
}

export function MlInsightsClient() {
  const { areas, validation, selectArea, retryAreas } = useSelectedArea();
  const isValid = validation.status === "valid";
  const areaId = isValid ? validation.area.area_id : null;

  const [profile, setProfile] = useState<MlProfile>("dimension_level");

  const availabilityQuery = useMlAvailability(areaId, isValid);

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

  const availableProfiles = availabilityQuery.data?.available_profiles ?? [];
  const profiles = availabilityQuery.data?.profiles ?? [];
  const limitations = availabilityQuery.data
    ? [...availabilityQuery.data.global_limitations, ...availabilityQuery.data.limitations]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-stone-900">ML Insights</h1>
            <Badge variant="outline">Phase 8 exploratory outputs</Badge>
          </div>
          <p className="mt-1 text-sm text-stone-600">
            Selected area: <strong>{validation.area.name}</strong> ({validation.area.governorate})
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="ml-profile-select" className="text-xs font-medium text-stone-600">
            Profile
          </label>
          <select
            id="ml-profile-select"
            value={profile}
            onChange={(event) => setProfile(event.target.value as MlProfile)}
            disabled={availabilityQuery.isLoading || availableProfiles.length === 0}
            className="h-9 rounded-lg border border-stone-300 bg-white px-3 text-sm font-medium text-stone-900 focus:border-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-700/20 disabled:opacity-60"
          >
            {ML_PROFILE_OPTIONS.map((option) => {
              const isAvailable = availableProfiles.includes(option.value);
              const isDisabled = availableProfiles.length > 0 && !isAvailable;
              return (
                <option key={option.value} value={option.value} disabled={isDisabled}>
                  {option.label}
                  {isDisabled ? " — unavailable" : ""}
                </option>
              );
            })}
          </select>
        </div>
      </div>

      <Alert variant="info">
        <AlertTitle>Exploratory, descriptive outputs only</AlertTitle>
        <AlertDescription>
          These Phase 8 machine-learning outputs are exploratory and descriptive. They are not
          ground-truth neighborhood classifications, not causal explanations, and not supervised
          predictions of the Walkability Score. Supervised prediction is currently reported as{" "}
          <code>not_ready</code> because no independent observed target exists.
        </AlertDescription>
      </Alert>

      {availabilityQuery.isLoading ? (
        <Card>
          <CardHeader>
            <CardTitle>ML availability</CardTitle>
            <CardDescription>Checking available ML profiles for this study area…</CardDescription>
          </CardHeader>
          <CardContent>
            <Skeleton className="h-24 w-full" />
          </CardContent>
        </Card>
      ) : availabilityQuery.isError ? (
        <Alert variant="danger">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <AlertTitle>Unable to load ML availability</AlertTitle>
              <AlertDescription>
                {availabilityQuery.error?.message ??
                  "The backend ML availability request failed."}
              </AlertDescription>
            </div>
            <button
              type="button"
              onClick={() => availabilityQuery.refetch()}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </button>
          </div>
        </Alert>
      ) : availableProfiles.length === 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>No ML profiles available</CardTitle>
            <CardDescription>
              No Phase 8 machine-learning bundle is currently available for {validation.area.name}.
              No results are fabricated.
            </CardDescription>
          </CardHeader>
          {limitations.length > 0 && (
            <CardContent>
              <ul className="list-disc space-y-1.5 pl-5 text-xs text-stone-600">
                {limitations.map((item, index) => (
                  <li key={index}>{item}</li>
                ))}
              </ul>
            </CardContent>
          )}
        </Card>
      ) : (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>ML availability</CardTitle>
                <CardDescription>
                  Phase 8 machine-learning bundles the backend reports for {validation.area.name}.
                </CardDescription>
              </div>
              <Badge variant="secondary">
                {availableProfiles.length} of {profiles.length} profile
                {profiles.length === 1 ? "" : "s"} available
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-stone-200 text-stone-500">
                    <th className="py-2 pr-3 font-medium">Profile</th>
                    <th className="py-2 pr-3 font-medium">Availability</th>
                    <th className="py-2 pr-3 font-medium">Validation status</th>
                    <th className="py-2 pr-3 font-medium text-right">Clustered origins</th>
                    <th className="py-2 pr-3 font-medium text-right">Features</th>
                    <th className="py-2 font-medium">Stability confidence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {profiles.map((entry) => (
                    <tr key={entry.profile}>
                      <td className="py-2.5 pr-3 font-medium text-stone-900">{entry.profile}</td>
                      <td className="py-2.5 pr-3">
                        <Badge variant={entry.available ? "success" : "warning"}>
                          {entry.available ? "Available" : "Unavailable"}
                        </Badge>
                      </td>
                      <td className="py-2.5 pr-3 text-stone-600">{entry.validation_status}</td>
                      <td className="py-2.5 pr-3 text-right text-stone-700">
                        {formatCount(entry.n_clustered_origins)}
                      </td>
                      <td className="py-2.5 pr-3 text-right text-stone-700">
                        {formatCount(entry.feature_count)}
                      </td>
                      <td className="py-2.5 text-stone-600">{entry.stability_confidence ?? "Unavailable"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {limitations.length > 0 && (
              <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-3 text-xs text-amber-950">
                <p className="font-semibold">Scientific limitations (carried verbatim from the backend)</p>
                <ul className="mt-1.5 list-disc space-y-1 pl-5">
                  {limitations.map((item, index) => (
                    <li key={index}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardContent className="pt-6 text-xs text-stone-600">
          Detailed ML panels — availability overview, cluster analysis, explainability, validation,
          and supervised-feasibility assessment — are added in subsequent steps. The selected
          profile controls which bundle subsequent panels will read.
        </CardContent>
      </Card>
    </div>
  );
}
