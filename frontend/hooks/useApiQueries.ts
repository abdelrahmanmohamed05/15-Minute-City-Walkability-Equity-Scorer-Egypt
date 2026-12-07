"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import {
  getAccessibility,
  getAreaLayers,
  getAreaOverview,
  getAreas,
  getEquity,
  getHealth,
  getSpatialLayer,
  getWalkability,
} from "@/services/api";
import type { AreaOverviewResponse } from "@/types";

export const queryKeys = {
  health: ["health"] as const,
  areas: ["areas"] as const,
  overview: (areaId: string) => ["areas", areaId, "overview"] as const,
  walkability: (areaId: string) => ["areas", areaId, "walkability"] as const,
  accessibility: (areaId: string) => ["areas", areaId, "accessibility"] as const,
  equity: (areaId: string) => ["areas", areaId, "equity"] as const,
  layers: (areaId: string) => ["areas", areaId, "layers"] as const,
  layerGeojson: (areaId: string, layerName: string) =>
    ["areas", areaId, "layers", layerName] as const,
};

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: ({ signal }) => getHealth(signal),
    staleTime: 1000 * 30, // Check backend readiness more frequently (30s)
  });
}

export function useAreas() {
  return useQuery({
    queryKey: queryKeys.areas,
    queryFn: ({ signal }) => getAreas(signal),
  });
}

export function useAreaOverview(areaId: string | null, enabled = true) {
  return useQuery({
    queryKey: queryKeys.overview(areaId ?? ""),
    queryFn: ({ signal }) => getAreaOverview(areaId as string, signal),
    enabled: Boolean(areaId) && enabled,
  });
}

export function useWalkability(areaId: string | null, enabled = true) {
  return useQuery({
    queryKey: queryKeys.walkability(areaId ?? ""),
    queryFn: ({ signal }) => getWalkability(areaId as string, signal),
    enabled: Boolean(areaId) && enabled,
  });
}

export function useAccessibility(areaId: string | null, enabled = true) {
  return useQuery({
    queryKey: queryKeys.accessibility(areaId ?? ""),
    queryFn: ({ signal }) => getAccessibility(areaId as string, signal),
    enabled: Boolean(areaId) && enabled,
  });
}

export function useEquity(areaId: string | null, enabled = true) {
  return useQuery({
    queryKey: queryKeys.equity(areaId ?? ""),
    queryFn: ({ signal }) => getEquity(areaId as string, signal),
    enabled: Boolean(areaId) && enabled,
  });
}

export function useAreaLayers(areaId: string | null, enabled = true) {
  return useQuery({
    queryKey: queryKeys.layers(areaId ?? ""),
    queryFn: ({ signal }) => getAreaLayers(areaId as string, signal),
    enabled: Boolean(areaId) && enabled,
  });
}

export function useSpatialLayer(
  areaId: string | null,
  layerName: string,
  enabled = true
) {
  return useQuery({
    queryKey: queryKeys.layerGeojson(areaId ?? "", layerName),
    queryFn: ({ signal }) => getSpatialLayer(areaId as string, layerName, signal),
    enabled: Boolean(areaId) && Boolean(layerName) && enabled,
  });
}

export type ComparisonAreaResult = {
  areaId: string;
  data: AreaOverviewResponse | undefined;
  isLoading: boolean;
  isError: boolean;
  error: Error | null;
  refetch: () => void;
};

/**
 * Fetch overview for each active area independently so a single area failure
 * never invalidates comparison results for the remaining areas.
 */
export function useAreaOverviewsComparison(areaIds: string[]): ComparisonAreaResult[] {
  const results = useQueries({
    queries: areaIds.map((areaId) => ({
      queryKey: queryKeys.overview(areaId),
      queryFn: ({ signal }: { signal: AbortSignal }) => getAreaOverview(areaId, signal),
      enabled: Boolean(areaId),
    })),
  });

  return areaIds.map((areaId, idx) => {
    const q = results[idx];
    return {
      areaId,
      data: q?.data,
      isLoading: Boolean(q?.isLoading),
      isError: Boolean(q?.isError),
      error: (q?.error as Error | null) ?? null,
      refetch: () => {
        void q?.refetch();
      },
    };
  });
}
