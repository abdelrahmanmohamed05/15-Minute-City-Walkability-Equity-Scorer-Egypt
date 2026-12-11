"use client";

import { RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { AreaGateAlerts } from "@/components/layout/AreaGateAlerts";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useMlAvailability,
  useMlClusters,
  useMlExplainability,
  useMlValidation,
} from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import { cn } from "@/lib/utils";
import type { MlProfile } from "@/types";
import { MlAvailabilityPanel } from "./MlAvailabilityPanel";
import { MlClusterAnalysisPanel } from "./MlClusterAnalysisPanel";
import { MlExplainabilityPanel } from "./MlExplainabilityPanel";
import { MlLimitationsNotice } from "./MlLimitationsNotice";
import { MlValidationPanel } from "./MlValidationPanel";

const ML_PROFILE_OPTIONS: ReadonlyArray<{ value: MlProfile; label: string }> = [
  { value: "dimension_level", label: "Dimension level" },
  { value: "indicator_level", label: "Indicator level" },
];

type MlSection = "overview" | "clusters" | "explainability" | "validation";

const ML_SECTIONS: ReadonlyArray<{ value: MlSection; label: string }> = [
  { value: "overview", label: "Overview" },
  { value: "clusters", label: "Cluster Analysis" },
  { value: "explainability", label: "Explainability" },
  { value: "validation", label: "Validation Analysis" },
];

export function MlInsightsClient() {
  const { areas, validation, selectArea, retryAreas } = useSelectedArea();
  const isValid = validation.status === "valid";
  const areaId = isValid ? validation.area.area_id : null;

  const [profile, setProfile] = useState<MlProfile>("dimension_level");
  const [section, setSection] = useState<MlSection>("overview");

  const availabilityQuery = useMlAvailability(areaId, isValid);
  const availabilityData = availabilityQuery.data ?? null;
  const availableProfiles = availabilityData?.available_profiles ?? [];
  const profileAvailable = availableProfiles.includes(profile);

  // Lazy activation: fetch cluster results only while the Cluster Analysis
  // section is active AND the selected profile is available for the area. The
  // query is scoped to the current areaId + profile through the existing hook
  // and query key, so no duplicate request is made.
  const clustersQuery = useMlClusters(
    areaId,
    profile,
    section === "clusters" && profileAvailable
  );

  // Lazy activation for the Explainability section, mirroring the Cluster
  // Analysis pattern: the Phase 8.6 query only runs while the Explainability
  // section is active AND the selected profile is available. It is scoped to
  // the current areaId + profile by the existing hook and query key, so it
  // reuses the shared cache and never shows another area's or profile's data.
  const explainabilityQuery = useMlExplainability(
    areaId,
    profile,
    section === "explainability" && profileAvailable
  );

  // Lazy activation for the Validation Analysis section: the Phase 8.5 query
  // only runs while the Validation Analysis section is active AND the selected
  // profile is available. It is scoped to the current areaId + profile by the
  // existing hook and query key, so it reuses the shared cache and never shows
  // another area's or profile's data. It stays disabled on Overview, Cluster
  // Analysis and Explainability.
  const validationQuery = useMlValidation(
    areaId,
    profile,
    section === "validation" && profileAvailable
  );

  // Reconcile the selected profile with the profiles the backend actually
  // reports for the current area. Prefer dimension_level, fall back to
  // indicator_level when it is the only option, and leave an already-available
  // profile untouched so manual selection is preserved. When no profile is
  // available the no-available-profile state is kept as-is.
  useEffect(() => {
    const available = availabilityData?.available_profiles;
    if (!available || available.length === 0 || available.includes(profile)) {
      return;
    }
    const preferred: MlProfile = available.includes("dimension_level")
      ? "dimension_level"
      : available.includes("indicator_level")
        ? "indicator_level"
        : (available[0] as MlProfile);
    setProfile(preferred);
  }, [availabilityData, profile]);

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

  const limitations = availabilityData
    ? [...availabilityData.global_limitations, ...availabilityData.limitations]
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
          predictions of the Walkability Score.
        </AlertDescription>
      </Alert>

      <div
        role="tablist"
        aria-label="ML Insights sections"
        className="flex flex-wrap gap-1 border-b border-stone-200"
      >
        {ML_SECTIONS.map((entry) => {
          const isActive = section === entry.value;
          return (
            <button
              key={entry.value}
              type="button"
              role="tab"
              id={`ml-tab-${entry.value}`}
              aria-selected={isActive}
              aria-controls={`ml-tabpanel-${entry.value}`}
              onClick={() => setSection(entry.value)}
              className={cn(
                "-mb-px border-b-2 px-3 py-2 text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-700/30",
                isActive
                  ? "border-teal-700 text-teal-800"
                  : "border-transparent text-stone-500 hover:text-stone-800"
              )}
            >
              {entry.label}
            </button>
          );
        })}
      </div>

      <div
        role="tabpanel"
        id={`ml-tabpanel-${section}`}
        aria-labelledby={`ml-tab-${section}`}
        className="space-y-6"
      >
        {section === "overview" && (
          <>
            <Alert variant="info">
              <AlertTitle>Supervised prediction not available</AlertTitle>
              <AlertDescription>
                Supervised prediction is not currently available because no independent observed
                target has been established. Current ML insights are based on exploratory
                unsupervised clustering and descriptive analysis.
              </AlertDescription>
            </Alert>

            {availabilityQuery.isLoading ? (
              <Card>
                <CardHeader>
                  <CardTitle>ML availability</CardTitle>
                  <CardDescription>
                    Checking available ML profiles for this study area…
                  </CardDescription>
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
            ) : availabilityData && availableProfiles.length > 0 ? (
              <MlAvailabilityPanel data={availabilityData} selectedProfile={profile} />
            ) : (
              <Card>
                <CardHeader>
                  <CardTitle>No ML profiles available</CardTitle>
                  <CardDescription>
                    No Phase 8 machine-learning bundle is currently available for{" "}
                    {validation.area.name}. No results are fabricated.
                  </CardDescription>
                </CardHeader>
                {limitations.length > 0 && (
                  <CardContent>
                    <MlLimitationsNotice title="Scientific limitations" notes={limitations} />
                  </CardContent>
                )}
              </Card>
            )}

            <Card>
              <CardContent className="pt-6 text-xs text-stone-600">
                The ML overview is shown above. Cluster Analysis, Explainability and Validation
                Analysis are each available in their own section. The selected profile controls
                which bundle those panels read.
              </CardContent>
            </Card>
          </>
        )}

        {section === "clusters" && (
          <>
            {!profileAvailable ? (
              <Card>
                <CardHeader>
                  <CardTitle>Profile unavailable</CardTitle>
                  <CardDescription>
                    The selected profile is not available for {validation.area.name}, so cluster
                    results cannot be loaded.
                  </CardDescription>
                </CardHeader>
              </Card>
            ) : clustersQuery.isLoading ? (
              <Card>
                <CardHeader>
                  <CardTitle>Cluster analysis</CardTitle>
                  <CardDescription>
                    Loading Phase 8.4 clustering results for the selected profile…
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <Skeleton className="h-40 w-full" />
                </CardContent>
              </Card>
            ) : clustersQuery.isError ? (
              <Alert variant="danger">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <AlertTitle>Unable to load cluster analysis</AlertTitle>
                    <AlertDescription>
                      {clustersQuery.error?.message ??
                        "The backend cluster analysis request failed."}
                    </AlertDescription>
                  </div>
                  <button
                    type="button"
                    onClick={() => clustersQuery.refetch()}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Retry
                  </button>
                </div>
              </Alert>
            ) : clustersQuery.data ? (
              <MlClusterAnalysisPanel data={clustersQuery.data} areaName={validation.area.name} />
            ) : (
              <Card>
                <CardHeader>
                  <CardTitle>No cluster results</CardTitle>
                  <CardDescription>
                    No Phase 8.4 clustering results are available for the selected profile.
                  </CardDescription>
                </CardHeader>
              </Card>
            )}
          </>
        )}

        {section === "explainability" && (
          <>
            {!profileAvailable ? (
              <Card>
                <CardHeader>
                  <CardTitle>Profile unavailable</CardTitle>
                  <CardDescription>
                    The selected profile is not available for {validation.area.name}, so
                    explainability results cannot be loaded.
                  </CardDescription>
                </CardHeader>
              </Card>
            ) : explainabilityQuery.isLoading ? (
              <Card>
                <CardHeader>
                  <CardTitle>Explainability</CardTitle>
                  <CardDescription>
                    Loading Phase 8.6 descriptive explainability results for the selected profile…
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <Skeleton className="h-40 w-full" />
                </CardContent>
              </Card>
            ) : explainabilityQuery.isError ? (
              <Alert variant="danger">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <AlertTitle>Unable to load explainability</AlertTitle>
                    <AlertDescription>
                      {explainabilityQuery.error?.message ??
                        "The backend explainability request failed."}
                    </AlertDescription>
                  </div>
                  <button
                    type="button"
                    onClick={() => explainabilityQuery.refetch()}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Retry
                  </button>
                </div>
              </Alert>
            ) : explainabilityQuery.data ? (
              <MlExplainabilityPanel
                data={explainabilityQuery.data}
                areaName={validation.area.name}
              />
            ) : (
              <Card>
                <CardHeader>
                  <CardTitle>No explainability results</CardTitle>
                  <CardDescription>
                    No Phase 8.6 explainability results are available for the selected profile. No
                    results are fabricated.
                  </CardDescription>
                </CardHeader>
              </Card>
            )}
          </>
        )}

        {section === "validation" && (
          <>
            {!profileAvailable ? (
              <Card>
                <CardHeader>
                  <CardTitle>Profile unavailable</CardTitle>
                  <CardDescription>
                    The selected profile is not available for {validation.area.name}, so validation
                    results cannot be loaded.
                  </CardDescription>
                </CardHeader>
              </Card>
            ) : validationQuery.isLoading ? (
              <Card>
                <CardHeader>
                  <CardTitle>Validation Analysis</CardTitle>
                  <CardDescription>
                    Loading Phase 8.5 spatial-fold validation results for the selected profile…
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <Skeleton className="h-40 w-full" />
                </CardContent>
              </Card>
            ) : validationQuery.isError ? (
              <Alert variant="danger">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <AlertTitle>Unable to load validation analysis</AlertTitle>
                    <AlertDescription>
                      {validationQuery.error?.message ??
                        "The backend validation request failed."}
                    </AlertDescription>
                  </div>
                  <button
                    type="button"
                    onClick={() => validationQuery.refetch()}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Retry
                  </button>
                </div>
              </Alert>
            ) : validationQuery.data ? (
              <MlValidationPanel data={validationQuery.data} areaName={validation.area.name} />
            ) : (
              <Card>
                <CardHeader>
                  <CardTitle>No validation results</CardTitle>
                  <CardDescription>
                    No Phase 8.5 validation results are available for the selected profile. No
                    results are fabricated.
                  </CardDescription>
                </CardHeader>
              </Card>
            )}
          </>
        )}
      </div>
    </div>
  );
}
