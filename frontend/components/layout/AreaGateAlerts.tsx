"use client";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import type { AreaValidationState } from "@/hooks/useSelectedArea";
import { cityLabel } from "@/lib/presentation/labels";
import type { AreaSummary } from "@/types";

export function AreaGateAlerts({
  validation,
  areas,
  onSelectArea,
  onRetry,
}: {
  validation: AreaValidationState;
  areas: AreaSummary[];
  onSelectArea: (areaId: string) => void;
  onRetry: () => void;
}) {
  if (validation.status === "loading") {
    return (
      <div className="space-y-4" aria-label="Loading city data">
        <Skeleton className="h-10 w-64 rounded-lg" />
        <Skeleton className="h-40 w-full rounded-xl" />
        <Skeleton className="h-40 w-full rounded-xl" />
      </div>
    );
  }

  if (validation.status === "error") {
    return (
      <Alert variant="info">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <AlertTitle>We can&apos;t load city data right now</AlertTitle>
            <AlertDescription>Please try again in a moment.</AlertDescription>
          </div>
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-100"
          >
            Try again
          </button>
        </div>
      </Alert>
    );
  }

  if (validation.status === "invalid") {
    const firstActive = areas.find((a) => a.is_active && a.boundary_status !== "pending_boundary");
    return (
      <Alert variant="info">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <AlertTitle>We couldn&apos;t find that city</AlertTitle>
            <AlertDescription>Please pick a city to explore.</AlertDescription>
          </div>
          {firstActive && (
            <button
              type="button"
              onClick={() => onSelectArea(firstActive.area_id)}
              className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-100"
            >
              View {cityLabel(firstActive)}
            </button>
          )}
        </div>
      </Alert>
    );
  }

  if (validation.status === "pending_boundary") {
    const firstActive = areas.find((a) => a.is_active && a.boundary_status !== "pending_boundary");
    return (
      <Alert variant="info">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <AlertTitle>{cityLabel(validation.area)} isn&apos;t ready yet</AlertTitle>
            <AlertDescription>
              We don&apos;t have walking data for this area yet. Pick another city to explore.
            </AlertDescription>
          </div>
          {firstActive && (
            <button
              type="button"
              onClick={() => onSelectArea(firstActive.area_id)}
              className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-100"
            >
              View {cityLabel(firstActive)}
            </button>
          )}
        </div>
      </Alert>
    );
  }

  return null;
}
