import { QueryClient } from "@tanstack/react-query";
import { ApiError } from "@/services/api";

export const DEFAULT_STALE_TIME_MS = 1000 * 60 * 15; // 15 minutes
export const DEFAULT_GC_TIME_MS = 1000 * 60 * 60; // 60 minutes

export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError) {
    // Deterministic client/domain errors (404 area/layer not found, 409 pending boundary) must not retry.
    if (error.status === 404 || error.status === 409 || error.status === 400) {
      return false;
    }
  }
  return failureCount < 2;
}

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: DEFAULT_STALE_TIME_MS,
        gcTime: DEFAULT_GC_TIME_MS,
        refetchOnWindowFocus: false,
        retry: shouldRetryQuery,
      },
    },
  });
}
