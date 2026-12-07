"use client";

import { MapPin } from "lucide-react";
import { useSelectedArea } from "@/hooks/useSelectedArea";

export function AreaSelector() {
  const { areas, selectedAreaId, isAreasLoading, areasError, selectArea } = useSelectedArea();

  if (isAreasLoading) {
    return (
      <div className="h-9 w-56 animate-pulse rounded-lg border border-stone-200 bg-stone-100" />
    );
  }

  if (areasError || areas.length === 0) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-800">
        <MapPin className="h-3.5 w-3.5" />
        Areas unavailable
      </span>
    );
  }

  const currentValue = areas.some((a) => a.area_id === selectedAreaId)
    ? (selectedAreaId as string)
    : "";

  return (
    <div className="flex min-w-0 items-center gap-2">
      <label htmlFor="study-area-select" className="sr-only">
        Select Egyptian Study Area
      </label>
      <MapPin className="h-4 w-4 shrink-0 text-teal-700" aria-hidden="true" />
      <select
        id="study-area-select"
        aria-label="Study Area"
        value={currentValue}
        onChange={(e) => selectArea(e.target.value)}
        className="h-9 w-56 min-w-0 max-w-[calc(100vw-5rem)] rounded-lg border border-stone-300 bg-white px-3 text-sm font-medium text-stone-900 shadow-2xs focus:border-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-700/20"
      >
        {currentValue === "" && (
          <option value="" disabled>
            Invalid area ({selectedAreaId})
          </option>
        )}
        {areas.map((area) => {
          const isPending = !area.is_active || area.boundary_status === "pending_boundary";
          return (
            <option key={area.area_id} value={area.area_id} disabled={isPending}>
              {area.name} ({area.governorate})
              {isPending ? " — Pending Boundary" : ""}
            </option>
          );
        })}
      </select>
    </div>
  );
}
