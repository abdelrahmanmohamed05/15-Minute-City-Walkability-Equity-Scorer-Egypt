"use client";

import { useMutation, useQueries, useQuery } from "@tanstack/react-query";
import {
  getAccessibility,
  getAreaLayers,
  getAreaOverview,
  getAreas,
  getAssistantStatus,
  getEquity,
  getHealth,
  getMlAvailability,
  getMlClusters,
  getMlExplainability,
  getMlSupervisedFeasibility,
  getMlValidation,
  getSpatialLayer,
  getWalkability,
  postAssistantChat,
  postSimulation,
} from "@/services/api";
import type {
  AreaOverviewResponse,
  AssistantChatMessage,
  AssistantChatResponse,
  MlProfile,
  SimulationFacility,
  SimulationResponse,
} from "@/types";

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
  mlAvailability: (areaId: string) => ["areas", areaId, "ml", "availability"] as const,
  mlClusters: (areaId: string, profile: MlProfile) =>
    ["areas", areaId, "ml", "clusters", profile] as const,
  mlExplainability: (areaId: string, profile: MlProfile) =>
    ["areas", areaId, "ml", "explainability", profile] as const,
  mlValidation: (areaId: string, profile: MlProfile) =>
    ["areas", areaId, "ml", "validation", profile] as const,
  mlSupervisedFeasibility: () => ["ml", "supervised-feasibility"] as const,
  assistantStatus: ["assistant", "status"] as const,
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

/** Phase 8 ML availability + manifest integrity for one study area. */
export function useMlAvailability(areaId: string | null, enabled = true) {
  return useQuery({
    queryKey: queryKeys.mlAvailability(areaId ?? ""),
    queryFn: ({ signal }) => getMlAvailability(areaId as string, signal),
    enabled: Boolean(areaId) && enabled,
  });
}

/** Phase 8.4 clustering assignment summary for one study area and profile. */
export function useMlClusters(areaId: string | null, profile: MlProfile, enabled = true) {
  return useQuery({
    queryKey: queryKeys.mlClusters(areaId ?? "", profile),
    queryFn: ({ signal }) => getMlClusters(areaId as string, profile, signal),
    enabled: Boolean(areaId) && enabled,
  });
}

/** Phase 8.6 descriptive explainability tables for one study area and profile. */
export function useMlExplainability(areaId: string | null, profile: MlProfile, enabled = true) {
  return useQuery({
    queryKey: queryKeys.mlExplainability(areaId ?? "", profile),
    queryFn: ({ signal }) => getMlExplainability(areaId as string, profile, signal),
    enabled: Boolean(areaId) && enabled,
  });
}

/** Phase 8.5 internal-consistency validation tables for one study area and profile. */
export function useMlValidation(areaId: string | null, profile: MlProfile, enabled = true) {
  return useQuery({
    queryKey: queryKeys.mlValidation(areaId ?? "", profile),
    queryFn: ({ signal }) => getMlValidation(areaId as string, profile, signal),
    enabled: Boolean(areaId) && enabled,
  });
}

/**
 * Project-level Phase 8.7 supervised-feasibility assessment. Independent of the
 * selected study area (no areaId in the query key).
 */
export function useMlSupervisedFeasibility(enabled = true) {
  return useQuery({
    queryKey: queryKeys.mlSupervisedFeasibility(),
    queryFn: ({ signal }) => getMlSupervisedFeasibility(signal),
    enabled,
  });
}

/** What-if simulation: a POST that is never cached, run only when asked. */
export function useSimulationMutation() {
  return useMutation<SimulationResponse, Error, { areaId: string; facilities: SimulationFacility[] }>({
    mutationFn: ({ areaId, facilities }) => postSimulation(areaId, facilities),
  });
}

/** Whether the floating city assistant is offered at all. */
export function useAssistantStatus() {
  return useQuery({
    queryKey: queryKeys.assistantStatus,
    queryFn: ({ signal }) => getAssistantStatus(signal),
    staleTime: 1000 * 60 * 5,
    retry: false,
  });
}

/** Send the conversation so far and get one grounded answer back. */
export function useAssistantChatMutation() {
  return useMutation<
    AssistantChatResponse,
    Error,
    { areaId: string | null; messages: AssistantChatMessage[] }
  >({
    mutationFn: ({ areaId, messages }) => postAssistantChat(areaId, messages),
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
