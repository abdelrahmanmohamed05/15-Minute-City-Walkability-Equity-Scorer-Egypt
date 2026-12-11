"use client";

import { MapPin } from "lucide-react";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import { cityLabel } from "@/lib/presentation/labels";

export function AreaSelector() {
  const { areas, selectedAreaId, isAreasLoading, areasError, selectArea } = useSelectedArea();

  if (isAreasLoading) {
    return (
      <div className="h-9 w-56 animate-pulse rounded-lg border border-stone-200 bg-stone-100" />
    );
  }

  const visibleAreas = areas.filter(
    (area) => area.is_active && area.boundary_status !== "pending_boundary"
  );

  if (areasError || visibleAreas.length === 0) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-lg border border-stone-200 bg-stone-50 px-3 py-1.5 text-xs font-medium text-stone-600">
        <MapPin className="h-3.5 w-3.5" />
        Cities unavailable
      </span>
    );
  }

  const currentValue = visibleAreas.some((a) => a.area_id === selectedAreaId)
    ? (selectedAreaId as string)
    : "";

  return (
    <div className="flex min-w-0 items-center gap-2">
      <label htmlFor="city-select" className="sr-only">
        Choose a city
      </label>
      <MapPin className="h-4 w-4 shrink-0 text-teal-700" aria-hidden="true" />
      <select
        id="city-select"
        aria-label="City"
        value={currentValue}
        onChange={(e) => selectArea(e.target.value)}
        className="h-9 w-56 min-w-0 max-w-[calc(100vw-5rem)] rounded-lg border border-stone-300 bg-white px-3 text-sm font-medium text-stone-900 shadow-2xs focus:border-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-700/20"
      >
        {currentValue === "" && (
          <option value="" disabled>
            Choose a city
          </option>
        )}
        {visibleAreas.map((area) => (
          <option key={area.area_id} value={area.area_id}>
            {cityLabel(area)}
          </option>
        ))}
      </select>
    </div>
  );
}
