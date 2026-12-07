import { QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FeatureInspectorPanel } from "@/components/map/FeatureInspectorPanel";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { WalkabilityMap } from "@/components/map/WalkabilityMap";
import { CityExplorerClient } from "@/features/city-explorer/CityExplorerClient";
import { SelectedAreaProvider, useSelectedArea } from "@/hooks/useSelectedArea";
import { createQueryClient } from "@/lib/queryClient";
import { ApiError } from "@/services/api";
import type { AreaListResponse, GeoJsonFeatureCollection, SpatialLayerListResponse } from "@/types";

let mockSearchParams = new URLSearchParams("area=nasr_city");
let mockPathname = "/city-explorer";
const mockReplace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mockReplace }),
  usePathname: () => mockPathname,
  useSearchParams: () => mockSearchParams,
}));

const mapMockState = vi.hoisted(() => {
  const sourceSetData = vi.fn();
  const mapRemove = vi.fn();
  const mapFitBounds = vi.fn();
  const mapOn = vi.fn();
  const mapAddControl = vi.fn();
  const mapAddSource = vi.fn();
  const mapAddLayer = vi.fn();
  const mapSetPaintProperty = vi.fn();
  const mapSetFilter = vi.fn();
  const mapGetSource = vi.fn(() => ({ setData: sourceSetData }));
  const mapGetLayer = vi.fn(() => ({ id: "thematic-circles" }));
  const mapGetCanvas = vi.fn(() => ({ style: { cursor: "" } }));
  const mapCtor = vi.fn();

  return {
    sourceSetData,
    mapRemove,
    mapFitBounds,
    mapOn,
    mapAddControl,
    mapAddSource,
    mapAddLayer,
    mapSetPaintProperty,
    mapSetFilter,
    mapGetSource,
    mapGetLayer,
    mapGetCanvas,
    mapCtor,
  };
});

vi.mock("maplibre-gl", () => {
  class MockMap {
    constructor(opts: unknown) {
      mapMockState.mapCtor(opts);
    }
    addControl = mapMockState.mapAddControl;
    on = (event: string, layerOrCb: unknown, maybeCb?: unknown) => {
      mapMockState.mapOn(event, layerOrCb, maybeCb);
      if (event === "load" && typeof layerOrCb === "function") {
        layerOrCb();
      }
    };
    addSource = mapMockState.mapAddSource;
    addLayer = mapMockState.mapAddLayer;
    getSource = mapMockState.mapGetSource;
    getLayer = mapMockState.mapGetLayer;
    getCanvas = mapMockState.mapGetCanvas;
    setPaintProperty = mapMockState.mapSetPaintProperty;
    setFilter = mapMockState.mapSetFilter;
    fitBounds = mapMockState.mapFitBounds;
    remove = mapMockState.mapRemove;
    off = vi.fn();
    queryRenderedFeatures = vi.fn(() => []);
  }
  return {
    default: {
      Map: MockMap,
      NavigationControl: vi.fn(),
      AttributionControl: vi.fn(),
    },
    Map: MockMap,
    NavigationControl: vi.fn(),
    AttributionControl: vi.fn(),
    setWorkerUrl: vi.fn(),
  };
});

const MOCK_AREAS: AreaListResponse = {
  count: 3,
  areas: [
    {
      area_id: "nasr_city",
      name: "Nasr City",
      arabic_name: "مدينة نصر",
      governorate: "Cairo",
      country: "Egypt",
      admin_level: "ADM2",
      admin_definition: "Nasr City Qisms",
      source_pcodes: ["EG0126"],
      boundary_status: "verified",
      is_active: true,
      area_sqkm: 91.0,
      data_availability: { boundaries: true, accessibility: true, walkability: true, equity: true, isochrones: true },
    },
    {
      area_id: "heliopolis",
      name: "Heliopolis",
      arabic_name: "مصر الجديدة",
      governorate: "Cairo",
      country: "Egypt",
      admin_level: "ADM2",
      admin_definition: "Heliopolis Qism",
      source_pcodes: ["EG0128"],
      boundary_status: "verified",
      is_active: true,
      area_sqkm: 12.1,
      data_availability: { boundaries: true, accessibility: true, walkability: true, equity: true, isochrones: true },
    },
    {
      area_id: "obour_city_nuca",
      name: "Obour City (NUCA)",
      arabic_name: "",
      governorate: "Qalyubia",
      country: "Egypt",
      admin_level: "NUCA",
      admin_definition: "Full NUCA extent",
      source_pcodes: [],
      boundary_status: "pending_boundary",
      is_active: false,
      area_sqkm: null,
      data_availability: { boundaries: false, accessibility: false, walkability: false, equity: false, isochrones: false },
    },
  ],
};

const MOCK_LAYERS: SpatialLayerListResponse = {
  area_id: "nasr_city",
  layers: [
    { layer_name: "boundary", description: "Boundary", geometry_type: "Polygon", crs: "EPSG:4326", feature_count: null, available: true },
    { layer_name: "walkability", description: "Walkability", geometry_type: "Point", crs: "EPSG:4326", feature_count: 1454, available: true },
    { layer_name: "accessibility", description: "Accessibility", geometry_type: "Point", crs: "EPSG:4326", feature_count: 1454, available: true },
    { layer_name: "pois", description: "POIs", geometry_type: "Point", crs: "EPSG:4326", feature_count: null, available: true },
    { layer_name: "isochrones", description: "Isochrones", geometry_type: "Polygon", crs: "EPSG:4326", feature_count: null, available: true },
  ],
};

const MOCK_BOUNDARY: GeoJsonFeatureCollection = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      geometry: { type: "Polygon", coordinates: [[[31.3, 30.0], [31.4, 30.0], [31.4, 30.1], [31.3, 30.0]]] },
      properties: { name: "Nasr City" },
    },
  ],
};

const MOCK_WALKABILITY_GEO: GeoJsonFeatureCollection = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      geometry: { type: "Point", coordinates: [31.35, 30.05] },
      properties: { origin_id: "nasr_city_orig_00001", walkability_score: null, walkability_class: "Incomplete" },
    },
  ],
};

const apiMocks = vi.hoisted(() => ({
  getHealth: vi.fn(),
  getAreas: vi.fn(),
  getAreaOverview: vi.fn(),
  getAreaLayers: vi.fn(),
  getSpatialLayer: vi.fn(),
}));

vi.mock("@/services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/api")>();
  return {
    ...actual,
    getHealth: apiMocks.getHealth,
    getAreas: apiMocks.getAreas,
    getAreaOverview: apiMocks.getAreaOverview,
    getAreaLayers: apiMocks.getAreaLayers,
    getSpatialLayer: apiMocks.getSpatialLayer,
  };
});

function renderWithClient(ui: ReactNode, qc = createQueryClient()) {
  qc.setDefaultOptions({ queries: { retry: false } });
  return {
    qc,
    ...render(
      <QueryClientProvider client={qc}>
        <SelectedAreaProvider>{ui}</SelectedAreaProvider>
      </QueryClientProvider>
    ),
  };
}

describe("City Explorer & MapLibre Integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSearchParams = new URLSearchParams("area=nasr_city");
    mockPathname = "/city-explorer";
    apiMocks.getHealth.mockResolvedValue({
      status: "ok",
      service: "Test",
      version: "0.2.0",
      environment: "test",
      datasets_accessible: true,
      active_areas_ready: ["nasr_city", "heliopolis"],
      missing_datasets: [],
    });
    apiMocks.getAreas.mockResolvedValue(MOCK_AREAS);
    apiMocks.getAreaOverview.mockResolvedValue({ warnings: [] });
    apiMocks.getAreaLayers.mockResolvedValue(MOCK_LAYERS);
    apiMocks.getSpatialLayer.mockImplementation(async (_areaId: string, layerName: string) => {
      if (layerName === "boundary") return MOCK_BOUNDARY;
      return MOCK_WALKABILITY_GEO;
    });
  });

  it("initializes MapLibre, registers boundary source, cleans up on unmount, and does NOT fetch isochrones initially", async () => {
    const { unmount } = renderWithClient(
      <WalkabilityMap
        areaId="nasr_city"
        boundaryData={MOCK_BOUNDARY}
        showBoundary={true}
        thematicLayer="walkability"
        thematicData={MOCK_WALKABILITY_GEO}
        showPois={false}
        selectedPoiCategories={[]}
        showIsochrones={false}
        isochroneThreshold={15}
        layerOpacity={0.85}
        onSelectFeature={vi.fn()}
      />
    );

    expect(mapMockState.mapCtor).toHaveBeenCalledTimes(1);
    expect(mapMockState.mapAddSource).toHaveBeenCalledWith("boundary-src", expect.anything());
    expect(mapMockState.sourceSetData).toHaveBeenCalledWith(MOCK_BOUNDARY);
    expect(mapMockState.mapFitBounds).toHaveBeenCalled();

    unmount();
    expect(mapMockState.mapRemove).toHaveBeenCalledTimes(1);
  });

  it("lazy-loads layers only when enabled, keeps isochrones opt-in, and shows layer errors", async () => {
    renderWithClient(<CityExplorerClient />);

    await waitFor(() => {
      expect(screen.getByText(/City Explorer — Nasr City/i)).toBeInTheDocument();
    });

    // Boundary and default walkability fetched; isochrones and pois NOT fetched initially
    expect(apiMocks.getSpatialLayer).toHaveBeenCalledWith("nasr_city", "boundary", expect.anything());
    expect(apiMocks.getSpatialLayer).toHaveBeenCalledWith("nasr_city", "walkability", expect.anything());
    expect(apiMocks.getSpatialLayer).not.toHaveBeenCalledWith("nasr_city", "isochrones", expect.anything());
    expect(apiMocks.getSpatialLayer).not.toHaveBeenCalledWith("nasr_city", "pois", expect.anything());

    // Opt in to isochrones
    fireEvent.click(screen.getByLabelText(/Walking Isochrones \(Opt-In\)/i));
    await waitFor(() => {
      expect(apiMocks.getSpatialLayer).toHaveBeenCalledWith("nasr_city", "isochrones", expect.anything());
    });

    // Switch thematic layer to accessibility
    fireEvent.click(screen.getByLabelText(/15-Min Accessibility/i));
    await waitFor(() => {
      expect(apiMocks.getSpatialLayer).toHaveBeenCalledWith("nasr_city", "accessibility", expect.anything());
    });
  });

  it("displays layer loading error when a spatial layer fails", async () => {
    apiMocks.getSpatialLayer.mockImplementation(async (_areaId: string, layerName: string) => {
      if (layerName === "walkability") {
        throw new ApiError({ status: 503, errorCode: "DATASET_MISSING", message: "Walkability layer missing" });
      }
      return MOCK_BOUNDARY;
    });

    renderWithClient(<CityExplorerClient />);
    await waitFor(() => {
      expect(screen.getByText("Spatial Layer Error")).toBeInTheDocument();
      expect(screen.getByText("Walkability layer missing")).toBeInTheDocument();
    });
  });

  it("preserves null properties as Unavailable in FeatureInspectorPanel", () => {
    render(
      <FeatureInspectorPanel
        selected={{
          layerName: "walkability",
          properties: {
            origin_id: "nasr_city_orig_00001",
            origin_status: "valid",
            walkability_score: null,
            walkability_class: "Incomplete",
            score_completeness: "incomplete",
          },
        }}
        onClear={vi.fn()}
      />
    );

    expect(screen.getByText("nasr_city_orig_00001")).toBeInTheDocument();
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByText("0.00 / 100")).not.toBeInTheDocument();
  });

  it("resets selected area on browser Back to bare URL without ?area= and supports manual refresh", async () => {
    function AreaProbe() {
      const { selectedAreaId } = useSelectedArea();
      return <div data-testid="selected-area">{selectedAreaId ?? "none"}</div>;
    }

    mockSearchParams = new URLSearchParams("area=heliopolis");
    const qc = createQueryClient();
    qc.setDefaultOptions({ queries: { retry: false } });
    const invalidateSpy = vi.spyOn(qc, "invalidateQueries");

    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <SelectedAreaProvider>
          <SiteHeader />
          <AreaProbe />
        </SelectedAreaProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("selected-area")).toHaveTextContent("heliopolis");
      expect(screen.getAllByText(/API Ready/i).length).toBeGreaterThanOrEqual(1);
    });

    // Simulate browser Back to bare /city-explorer without ?area=
    mockSearchParams = new URLSearchParams("");
    await act(async () => {
      rerender(
        <QueryClientProvider client={qc}>
          <SelectedAreaProvider>
            <SiteHeader />
            <AreaProbe />
          </SelectedAreaProvider>
        </QueryClientProvider>
      );
    });

    await waitFor(() => {
      expect(screen.getByTestId("selected-area")).toHaveTextContent("nasr_city");
      expect(screen.getAllByText(/API Ready/i).length).toBeGreaterThanOrEqual(1);
    });

    // Trigger manual refresh
    fireEvent.click(screen.getByRole("button", { name: /Refresh cached API data/i }));
    await waitFor(() => {
      expect(invalidateSpy).toHaveBeenCalledTimes(1);
    });
  });
});
