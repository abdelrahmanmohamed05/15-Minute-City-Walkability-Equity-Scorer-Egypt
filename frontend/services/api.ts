import { env } from "@/config/env";
import type {
  AccessibilityResponse,
  AreaListResponse,
  AreaOverviewResponse,
  AssistantChatMessage,
  AssistantChatResponse,
  AssistantStatusResponse,
  EquityResponse,
  ErrorResponse,
  GeoJsonFeatureCollection,
  HealthResponse,
  MlAvailabilityResponse,
  MlClustersResponse,
  MlExplainabilityResponse,
  MlProfile,
  MlSupervisedFeasibilityResponse,
  MlValidationResponse,
  SpatialLayerListResponse,
  SimulationFacility,
  SimulationResponse,
  WalkabilityResponse,
} from "@/types";

export class ApiError extends Error {
  readonly status: number;
  readonly errorCode: string;
  readonly detail: string | null;
  readonly isNetworkError: boolean;

  constructor(params: {
    status: number;
    errorCode: string;
    message: string;
    detail?: string | null;
    isNetworkError?: boolean;
  }) {
    super(params.message);
    this.name = "ApiError";
    this.status = params.status;
    this.errorCode = params.errorCode;
    this.detail = params.detail ?? null;
    this.isNetworkError = params.isNetworkError ?? false;
  }
}

export function apiUrl(path: string): string {
  const base = env.apiUrl.replace(/\/+$/, "");
  const suffix = path.startsWith("/") ? path : `/${path}`;
  return `${base}${suffix}`;
}

function isErrorResponsePayload(value: unknown): value is ErrorResponse {
  if (!value || typeof value !== "object") {
    return false;
  }
  const obj = value as Record<string, unknown>;
  return typeof obj.error_code === "string" && typeof obj.message === "string";
}

async function fetchJson<T>(
  path: string,
  signal?: AbortSignal,
  init?: { method?: string; body?: string }
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      method: init?.method ?? "GET",
      headers: {
        Accept: "application/json",
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
      },
      body: init?.body,
      cache: init?.method && init.method !== "GET" ? undefined : "no-store",
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiError({
      status: 0,
      errorCode: "NETWORK_ERROR",
      message: "Unable to reach the backend API. Ensure the FastAPI server is running.",
      detail: err instanceof Error ? err.message : null,
      isNetworkError: true,
    });
  }

  let parsedBody: unknown = null;
  try {
    parsedBody = await response.json();
  } catch {
    if (!response.ok) {
      throw new ApiError({
        status: response.status,
        errorCode: "HTTP_ERROR",
        message: `Request failed with HTTP ${response.status}`,
      });
    }
    throw new ApiError({
      status: response.status,
      errorCode: "INVALID_JSON",
      message: "Backend returned malformed JSON.",
    });
  }

  if (!response.ok) {
    if (isErrorResponsePayload(parsedBody)) {
      throw new ApiError({
        status: response.status,
        errorCode: parsedBody.error_code,
        message: parsedBody.message,
        detail: parsedBody.detail ?? null,
      });
    }
    throw new ApiError({
      status: response.status,
      errorCode: "HTTP_ERROR",
      message: `Request failed with HTTP ${response.status}`,
    });
  }

  return parsedBody as T;
}

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return fetchJson<HealthResponse>("/api/v1/health", signal);
}

export function getAreas(signal?: AbortSignal): Promise<AreaListResponse> {
  return fetchJson<AreaListResponse>("/api/v1/areas", signal);
}

export function getAreaOverview(areaId: string, signal?: AbortSignal): Promise<AreaOverviewResponse> {
  return fetchJson<AreaOverviewResponse>(`/api/v1/areas/${encodeURIComponent(areaId)}/overview`, signal);
}

export function getWalkability(areaId: string, signal?: AbortSignal): Promise<WalkabilityResponse> {
  return fetchJson<WalkabilityResponse>(`/api/v1/areas/${encodeURIComponent(areaId)}/walkability`, signal);
}

export function getAccessibility(areaId: string, signal?: AbortSignal): Promise<AccessibilityResponse> {
  return fetchJson<AccessibilityResponse>(`/api/v1/areas/${encodeURIComponent(areaId)}/accessibility`, signal);
}

export function getEquity(areaId: string, signal?: AbortSignal): Promise<EquityResponse> {
  return fetchJson<EquityResponse>(`/api/v1/areas/${encodeURIComponent(areaId)}/equity`, signal);
}

export function getAreaLayers(areaId: string, signal?: AbortSignal): Promise<SpatialLayerListResponse> {
  return fetchJson<SpatialLayerListResponse>(`/api/v1/areas/${encodeURIComponent(areaId)}/layers`, signal);
}

export function getSpatialLayer(
  areaId: string,
  layerName: string,
  signal?: AbortSignal
): Promise<GeoJsonFeatureCollection> {
  return fetchJson<GeoJsonFeatureCollection>(
    `/api/v1/areas/${encodeURIComponent(areaId)}/layers/${encodeURIComponent(layerName)}`,
    signal
  );
}

export function getMlAvailability(
  areaId: string,
  signal?: AbortSignal
): Promise<MlAvailabilityResponse> {
  return fetchJson<MlAvailabilityResponse>(
    `/api/v1/areas/${encodeURIComponent(areaId)}/ml/availability`,
    signal
  );
}

export function getMlClusters(
  areaId: string,
  profile: MlProfile,
  signal?: AbortSignal
): Promise<MlClustersResponse> {
  return fetchJson<MlClustersResponse>(
    `/api/v1/areas/${encodeURIComponent(areaId)}/ml/clusters?profile=${encodeURIComponent(profile)}`,
    signal
  );
}

export function getMlExplainability(
  areaId: string,
  profile: MlProfile,
  signal?: AbortSignal
): Promise<MlExplainabilityResponse> {
  return fetchJson<MlExplainabilityResponse>(
    `/api/v1/areas/${encodeURIComponent(areaId)}/ml/explainability?profile=${encodeURIComponent(profile)}`,
    signal
  );
}

export function getMlValidation(
  areaId: string,
  profile: MlProfile,
  signal?: AbortSignal
): Promise<MlValidationResponse> {
  return fetchJson<MlValidationResponse>(
    `/api/v1/areas/${encodeURIComponent(areaId)}/ml/validation?profile=${encodeURIComponent(profile)}`,
    signal
  );
}

export function getMlSupervisedFeasibility(
  signal?: AbortSignal
): Promise<MlSupervisedFeasibilityResponse> {
  return fetchJson<MlSupervisedFeasibilityResponse>("/api/v1/ml/supervised-feasibility", signal);
}

/** Estimate who could reach hypothetical services on foot (walkability is not recomputed). */
export function postSimulation(
  areaId: string,
  facilities: SimulationFacility[],
  signal?: AbortSignal
): Promise<SimulationResponse> {
  return fetchJson<SimulationResponse>(
    `/api/v1/areas/${encodeURIComponent(areaId)}/simulate`,
    signal,
    { method: "POST", body: JSON.stringify({ facilities }) }
  );
}

/** Whether the city assistant is switched on for this deployment. */
export function getAssistantStatus(signal?: AbortSignal): Promise<AssistantStatusResponse> {
  return fetchJson<AssistantStatusResponse>("/api/v1/assistant/status", signal);
}

/** Ask the city assistant a question about the selected city. */
export function postAssistantChat(
  areaId: string | null,
  messages: AssistantChatMessage[],
  signal?: AbortSignal
): Promise<AssistantChatResponse> {
  return fetchJson<AssistantChatResponse>("/api/v1/assistant/chat", signal, {
    method: "POST",
    body: JSON.stringify({ area_id: areaId, messages }),
  });
}
