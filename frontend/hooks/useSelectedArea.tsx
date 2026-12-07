"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useAreas } from "@/hooks/useApiQueries";
import type { AreaSummary } from "@/types";

export type AreaValidationState =
  | { status: "loading" }
  | { status: "error" }
  | { status: "valid"; area: AreaSummary }
  | { status: "pending_boundary"; area: AreaSummary }
  | { status: "invalid"; requestedAreaId: string };

type SelectedAreaContextValue = {
  areas: AreaSummary[];
  activeAreas: AreaSummary[];
  selectedAreaId: string | null;
  validation: AreaValidationState;
  isAreasLoading: boolean;
  areasError: Error | null;
  selectArea: (areaId: string) => void;
  retryAreas: () => void;
};

const SelectedAreaContext = createContext<SelectedAreaContextValue | null>(null);

export function SelectedAreaProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const urlAreaParam = searchParams.get("area");

  const { data: areaList, isLoading, error, refetch } = useAreas();
  const areas = areaList?.areas ?? [];
  const activeAreas = useMemo(() => areas.filter((a) => a.is_active), [areas]);

  const [fallbackAreaId, setFallbackAreaId] = useState<string | null>(null);

  // When no ?area= param is set in URL, default once to the first active area.
  useEffect(() => {
    if (!urlAreaParam && !fallbackAreaId && activeAreas.length > 0) {
      setFallbackAreaId(activeAreas[0].area_id);
    }
  }, [urlAreaParam, fallbackAreaId, activeAreas]);

  const effectiveAreaId = urlAreaParam ?? fallbackAreaId;

  const validation: AreaValidationState = useMemo(() => {
    if (isLoading) {
      return { status: "loading" };
    }
    if (error) {
      return { status: "error" };
    }
    if (!effectiveAreaId) {
      return { status: "error" };
    }
    const matched = areas.find((a) => a.area_id === effectiveAreaId);
    if (!matched) {
      return { status: "invalid", requestedAreaId: effectiveAreaId };
    }
    if (!matched.is_active || matched.boundary_status === "pending_boundary") {
      return { status: "pending_boundary", area: matched };
    }
    return { status: "valid", area: matched };
  }, [isLoading, error, effectiveAreaId, areas]);

  const selectArea = useCallback(
    (areaId: string) => {
      setFallbackAreaId(areaId);
      const params = new URLSearchParams(searchParams.toString());
      params.set("area", areaId);
      router.replace(`${pathname}?${params.toString()}`, { scroll: false });
    },
    [pathname, router, searchParams]
  );

  const value: SelectedAreaContextValue = {
    areas,
    activeAreas,
    selectedAreaId: validation.status === "valid" ? validation.area.area_id : effectiveAreaId,
    validation,
    isAreasLoading: isLoading,
    areasError: (error as Error | null) ?? null,
    selectArea,
    retryAreas: () => {
      void refetch();
    },
  };

  return <SelectedAreaContext.Provider value={value}>{children}</SelectedAreaContext.Provider>;
}

export function useSelectedArea(): SelectedAreaContextValue {
  const ctx = useContext(SelectedAreaContext);
  if (!ctx) {
    throw new Error("useSelectedArea must be used inside SelectedAreaProvider");
  }
  return ctx;
}
