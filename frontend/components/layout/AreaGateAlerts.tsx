"use client";

import { RefreshCw } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import type { AreaValidationState } from "@/hooks/useSelectedArea";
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
    return <Skeleton className="h-72 w-full rounded-xl" />;
  }

  if (validation.status === "error") {
    return (
      <Alert variant="danger">
        <div className="flex items-center justify-between gap-4">
          <div>
            <AlertTitle>Unable to Load Study Areas</AlertTitle>
            <AlertDescription>
              The frontend could not fetch the configured Egyptian study areas from the backend API.
            </AlertDescription>
          </div>
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      </Alert>
    );
  }

  if (validation.status === "invalid") {
    const firstActive = areas.find((a) => a.is_active);
    return (
      <Alert variant="warning">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <AlertTitle>Unknown Study Area: &ldquo;{validation.requestedAreaId}&rdquo;</AlertTitle>
            <AlertDescription>
              This area ID is not configured in the backend. Select a valid active study area.
            </AlertDescription>
          </div>
          {firstActive && (
            <button
              type="button"
              onClick={() => onSelectArea(firstActive.area_id)}
              className="rounded-md border border-amber-300 bg-white px-3 py-1.5 text-xs font-medium text-amber-900 hover:bg-amber-50"
            >
              Switch to {firstActive.name}
            </button>
          )}
        </div>
      </Alert>
    );
  }

  if (validation.status === "pending_boundary") {
    const firstActive = areas.find((a) => a.is_active);
    return (
      <Alert variant="warning">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <AlertTitle>
              {validation.area.name} ({validation.area.area_id}) — Pending Boundary
            </AlertTitle>
            <AlertDescription>
              {validation.area.admin_definition}. This area has no verified administrative boundary
              or Phase 2–5 processed outputs yet (`409 AREA_PENDING`). No metrics are fabricated.
            </AlertDescription>
          </div>
          {firstActive && (
            <button
              type="button"
              onClick={() => onSelectArea(firstActive.area_id)}
              className="rounded-md border border-amber-300 bg-white px-3 py-1.5 text-xs font-medium text-amber-900 hover:bg-amber-50"
            >
              View {firstActive.name}
            </button>
          )}
        </div>
      </Alert>
    );
  }

  return null;
}
