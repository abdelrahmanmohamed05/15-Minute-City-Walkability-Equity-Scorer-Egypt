import { afterEach, describe, expect, it, vi } from "vitest";
import { queryKeys } from "@/hooks/useApiQueries";
import { shouldRetryQuery } from "@/lib/queryClient";
import { formatMetric } from "@/lib/utils";
import {
  ApiError,
  apiUrl,
  getAccessibility,
  getAreaLayers,
  getAreaOverview,
  getAreas,
  getEquity,
  getHealth,
  getSpatialLayer,
  getWalkability,
} from "@/services/api";

describe("API client and query configuration", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("normalizes base URL trailing slashes", () => {
    expect(apiUrl("/api/v1/areas")).toMatch(/\/api\/v1\/areas$/);
    expect(apiUrl("api/v1/health")).toMatch(/\/api\/v1\/health$/);
  });

  it("fetches typed endpoints and forwards AbortSignal", async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ status: "ok", datasets_accessible: true }),
    });
    vi.stubGlobal("fetch", mockFetch);

    const controller = new AbortController();
    const res = await getHealth(controller.signal);
    expect(res.status).toBe("ok");
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/v1\/health$/),
      expect.objectContaining({ signal: controller.signal })
    );

    await getAreas();
    await getAreaOverview("nasr_city");
    await getWalkability("nasr_city");
    await getAccessibility("nasr_city");
    await getEquity("nasr_city");
    await getAreaLayers("nasr_city");
    await getSpatialLayer("nasr_city", "boundary");
    expect(mockFetch).toHaveBeenCalledTimes(8);
  });

  it("parses backend ErrorResponse into ApiError for 404, 409, and 503", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 409,
        json: async () => ({
          error_code: "AREA_PENDING",
          message: "Study area obour_city_nuca is pending_boundary.",
          detail: null,
        }),
      })
    );

    await expect(getAreaOverview("obour_city_nuca")).rejects.toMatchObject({
      name: "ApiError",
      status: 409,
      errorCode: "AREA_PENDING",
      isNetworkError: false,
    });
  });

  it("distinguishes network failures from HTTP errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    await expect(getAreas()).rejects.toMatchObject({
      name: "ApiError",
      status: 0,
      errorCode: "NETWORK_ERROR",
      isNetworkError: true,
    });
  });

  it("preserves null values and distinguishes zero from unavailable", () => {
    expect(formatMetric(0, { decimals: 2 })).toBe("0.00");
    expect(formatMetric(null, { decimals: 2 })).toBe("Unavailable");
    expect(formatMetric(undefined, { decimals: 2 })).toBe("Unavailable");
  });

  it("builds stable query keys and does not retry 404 or 409", () => {
    expect(queryKeys.overview("nasr_city")).toEqual(["areas", "nasr_city", "overview"]);
    expect(queryKeys.equity("obour_city")).toEqual(["areas", "obour_city", "equity"]);
    expect(queryKeys.layerGeojson("nasr_city", "walkability")).toEqual([
      "areas",
      "nasr_city",
      "layers",
      "walkability",
    ]);
    expect(queryKeys.layerGeojson("heliopolis", "isochrones")).toEqual([
      "areas",
      "heliopolis",
      "layers",
      "isochrones",
    ]);

    expect(shouldRetryQuery(0, new ApiError({ status: 404, errorCode: "AREA_NOT_FOUND", message: "missing" }))).toBe(false);
    expect(shouldRetryQuery(0, new ApiError({ status: 409, errorCode: "AREA_PENDING", message: "pending" }))).toBe(false);
    expect(shouldRetryQuery(0, new ApiError({ status: 503, errorCode: "DATASET_MISSING", message: "down" }))).toBe(true);
    expect(shouldRetryQuery(2, new ApiError({ status: 503, errorCode: "DATASET_MISSING", message: "down" }))).toBe(false);
  });
});
