import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SimulatorClient } from "@/features/simulator/SimulatorClient";
import { SelectedAreaProvider } from "@/hooks/useSelectedArea";
import { createQueryClient } from "@/lib/queryClient";
import { ApiError } from "@/services/api";
import {
  SIMULATOR_COPY,
  simulatorHeadline,
  simulatorHypotheticalNote,
  SIMULATOR_MAX_PLACES,
  SIMULATOR_MEASURES,
} from "@/lib/presentation/labels";
import type { GeoJsonFeatureCollection, SimulationResponse } from "@/types";

vi.mock("next/navigation", () => {
  const params = new URLSearchParams("area=obour_city");
  return {
    useRouter: () => ({ replace: vi.fn() }),
    usePathname: () => "/simulator",
    useSearchParams: () => params,
  };
});

const mapStub = vi.hoisted(() => ({
  inside: { lon: 31.1, lat: 30.1 },
  outside: { lon: 31.5, lat: 30.5 },
}));

type MapStubProps = {
  boundaryData?: GeoJsonFeatureCollection;
  pins?: Array<{ id: string }>;
  beneficiariesData?: GeoJsonFeatureCollection;
  onMapClick?: (point: { lon: number; lat: number }) => void;
};

vi.mock("@/components/map/WalkabilityMap", () => ({
  WalkabilityMap: (props: MapStubProps) => (
    <div data-testid="map">
      <span data-testid="boundary-ready">{props.boundaryData ? "yes" : "no"}</span>
      <span data-testid="pin-count">{props.pins?.length ?? 0}</span>
      <span data-testid="beneficiary-count">{props.beneficiariesData?.features.length ?? 0}</span>
      <button type="button" onClick={() => props.onMapClick?.(mapStub.inside)}>
        click-inside
      </button>
      <button type="button" onClick={() => props.onMapClick?.(mapStub.outside)}>
        click-outside
      </button>
    </div>
  ),
}));

const apiMocks = vi.hoisted(() => ({
  getAreas: vi.fn(),
  getSpatialLayer: vi.fn(),
  postSimulation: vi.fn(),
}));

vi.mock("@/services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/api")>();
  return {
    ...actual,
    getAreas: apiMocks.getAreas,
    getSpatialLayer: apiMocks.getSpatialLayer,
    postSimulation: apiMocks.postSimulation,
  };
});

const MOCK_BOUNDARY: GeoJsonFeatureCollection = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      geometry: {
        type: "Polygon",
        coordinates: [
          [
            [31.0, 30.0],
            [31.2, 30.0],
            [31.2, 30.2],
            [31.0, 30.2],
            [31.0, 30.0],
          ],
        ],
      },
      properties: { study_area_id: "obour_city" },
    },
  ],
};

const MOCK_POIS: GeoJsonFeatureCollection = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      geometry: { type: "Point", coordinates: [31.05, 30.05] },
      properties: { category: "healthcare", name: "Existing clinic" },
    },
  ],
};

function makeResult(overrides: Partial<SimulationResponse> = {}): SimulationResponse {
  return {
    area_id: "obour_city",
    name: "Obour City",
    method: "Estimate only.",
    facilities: [{ category: "healthcare", lat: 30.1, lon: 31.1 }],
    hypothetical_categories: [],
    affected_categories: ["healthcare"],
    within_5_min: {
      before: { residents: 100, pct: 1 },
      after: { residents: 200, pct: 2 },
    },
    within_10_min: {
      before: { residents: 800, pct: 8 },
      after: { residents: 1000, pct: 10 },
    },
    within_15_min: {
      before: { residents: 1000, pct: 10 },
      after: { residents: 1240, pct: 12.4 },
    },
    no_service_15_min: {
      before: { residents: 500, pct: 5 },
      after: { residents: 260, pct: 2.6 },
    },
    limited_access: {
      before: { residents: 4000, pct: 40 },
      after: { residents: 3800, pct: 38 },
    },
    by_category: [
      {
        category: "healthcare",
        residents_within_15_min_before: 500,
        residents_within_15_min_after: 940,
        additional_residents: 440,
        hypothetical: false,
      },
    ],
    beneficiaries: {
      type: "FeatureCollection",
      features: [
        {
          type: "Feature",
          geometry: { type: "Point", coordinates: [31.1, 30.1] },
          properties: {
            origin_id: "obour_city_orig_00001",
            residents: 120,
            minutes_saved: 4,
            minutes_before: 14,
            minutes_after: 10,
            category: "healthcare",
          },
        },
        {
          type: "Feature",
          geometry: { type: "Point", coordinates: [31.1, 30.12] },
          properties: {
            origin_id: "obour_city_orig_00002",
            residents: 90,
            minutes_saved: 6,
            minutes_before: null,
            minutes_after: 9,
            category: "healthcare",
          },
        },
      ],
    },
    metadata: {},
    ...overrides,
  };
}

function renderWithClient(ui: ReactNode) {
  const qc = createQueryClient();
  qc.setDefaultOptions({ queries: { retry: false } });
  return render(
    <QueryClientProvider client={qc}>
      <SelectedAreaProvider>{ui}</SelectedAreaProvider>
    </QueryClientProvider>
  );
}

async function renderReady() {
  renderWithClient(<SimulatorClient />);
  const inside = await screen.findByRole("button", { name: "click-inside" });
  await waitFor(() => {
    expect(screen.getByTestId("boundary-ready")).toHaveTextContent("yes");
  });
  return inside;
}

describe("what-if simulator", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.getAreas.mockResolvedValue({
      count: 1,
      areas: [
        {
          area_id: "obour_city",
          name: "Obour City",
          arabic_name: "مدينة العبور",
          governorate: "Qalyubia",
          country: "Egypt",
          admin_level: "ADM2",
          admin_definition: "Obour Qism",
          source_pcodes: ["EG1413"],
          boundary_status: "verified",
          is_active: true,
          area_sqkm: 19.4,
          data_availability: {
            boundaries: true,
            accessibility: true,
            walkability: true,
            equity: true,
            isochrones: true,
          },
        },
      ],
    });
    apiMocks.getSpatialLayer.mockImplementation(
      async (_areaId: string, layerName: string) =>
        layerName === "boundary" ? MOCK_BOUNDARY : MOCK_POIS
    );
  });

  it("drops a place inside the city and asks the API for the impact", async () => {
    apiMocks.postSimulation.mockResolvedValue(makeResult());
    const inside = await renderReady();

    fireEvent.click(inside);
    fireEvent.click(inside);

    expect(screen.getByTestId("pin-count")).toHaveTextContent("2");
    expect(screen.getByText("Place 1")).toBeInTheDocument();
    expect(screen.getByText("Place 2")).toBeInTheDocument();
    expect(screen.getByText(SIMULATOR_COPY.disclaimer)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: SIMULATOR_COPY.run }));

    await waitFor(() => {
      expect(apiMocks.postSimulation).toHaveBeenCalledWith("obour_city", [
        { category: "healthcare", lat: 30.1, lon: 31.1 },
        { category: "healthcare", lat: 30.1, lon: 31.1 },
      ]);
    });
  });

  it(`stops after ${SIMULATOR_MAX_PLACES} places with a friendly message`, async () => {
    const inside = await renderReady();

    for (let i = 0; i < SIMULATOR_MAX_PLACES; i += 1) {
      fireEvent.click(inside);
    }
    fireEvent.click(inside);

    expect(screen.getByTestId("pin-count")).toHaveTextContent(String(SIMULATOR_MAX_PLACES));
    expect(screen.getByRole("status")).toHaveTextContent(SIMULATOR_COPY.maxPlaces);
  });

  it("shows a friendly message when the tap is outside the city", async () => {
    await renderReady();

    fireEvent.click(screen.getByRole("button", { name: "click-outside" }));

    expect(screen.getByTestId("pin-count")).toHaveTextContent("0");
    expect(screen.getByRole("status")).toHaveTextContent(
      SIMULATOR_COPY.outsideCity("Obour City")
    );
  });

  it("renders the before/after result and highlights the places that benefit", async () => {
    const result = makeResult();
    apiMocks.postSimulation.mockResolvedValue(result);
    const inside = await renderReady();

    fireEvent.click(inside);
    fireEvent.click(screen.getByRole("button", { name: SIMULATOR_COPY.run }));

    const additional = 1240 - 1000;
    expect(
      await screen.findByText(simulatorHeadline(additional, result.affected_categories))
    ).toBeInTheDocument();
    expect(screen.getByText(SIMULATOR_MEASURES[0].label)).toBeInTheDocument();
    expect(screen.getAllByText(SIMULATOR_COPY.beforeLabel).length).toBeGreaterThan(0);
    expect(screen.getByTestId("beneficiary-count")).toHaveTextContent("2");
    expect(screen.getByText(SIMULATOR_COPY.mapLegend)).toBeInTheDocument();
  });

  it("flags a kind of service that open maps do not have for this area yet", async () => {
    apiMocks.postSimulation.mockResolvedValue(
      makeResult({
        affected_categories: ["public_transport"],
        hypothetical_categories: ["public_transport"],
        facilities: [{ category: "public_transport", lat: 30.1, lon: 31.1 }],
        by_category: [
          {
            category: "public_transport",
            residents_within_15_min_before: 0,
            residents_within_15_min_after: 600,
            additional_residents: 600,
            hypothetical: true,
          },
        ],
      })
    );
    const inside = await renderReady();

    fireEvent.click(inside);
    fireEvent.click(screen.getByRole("button", { name: SIMULATOR_COPY.run }));

    expect(
      await screen.findByText(simulatorHypotheticalNote("public_transport"))
    ).toBeInTheDocument();
    expect(screen.getByText(SIMULATOR_COPY.whatIfBadge)).toBeInTheDocument();
  });

  it("keeps the estimate note and shows no change honestly", async () => {
    apiMocks.postSimulation.mockResolvedValue(
      makeResult({
        within_15_min: {
          before: { residents: 1000, pct: 10 },
          after: { residents: 1000, pct: 10 },
        },
        beneficiaries: { type: "FeatureCollection", features: [] },
      })
    );
    const inside = await renderReady();

    fireEvent.click(inside);
    fireEvent.click(screen.getByRole("button", { name: SIMULATOR_COPY.run }));

    expect(await screen.findByText(SIMULATOR_COPY.noBeneficiaries)).toBeInTheDocument();
    expect(screen.getByText(SIMULATOR_COPY.disclaimer)).toBeInTheDocument();
  });

  it("asks for at least one place before running", async () => {
    await renderReady();

    const runButton = screen.getByRole("button", { name: SIMULATOR_COPY.run });
    expect(runButton).toBeDisabled();
    fireEvent.click(runButton);

    expect(apiMocks.postSimulation).not.toHaveBeenCalled();
  });

  it("explains an outside-the-city rejection instead of the generic failure", async () => {
    apiMocks.postSimulation.mockRejectedValue(
      new ApiError({
        status: 422,
        errorCode: "OUTSIDE_CITY",
        message: "Place 1 is outside the Obour City boundary. Please choose a spot inside the city.",
      })
    );
    const inside = await renderReady();

    fireEvent.click(inside);
    fireEvent.click(screen.getByRole("button", { name: SIMULATOR_COPY.run }));

    expect(
      await screen.findByText(SIMULATOR_COPY.outsideCity("Obour City"))
    ).toBeInTheDocument();
    expect(screen.queryByText(SIMULATOR_COPY.error)).not.toBeInTheDocument();
  });

  it("explains a too-many-places rejection instead of the generic failure", async () => {
    apiMocks.postSimulation.mockRejectedValue(
      new ApiError({
        status: 422,
        errorCode: "TOO_MANY_FACILITIES",
        message: `Place at most ${SIMULATOR_MAX_PLACES} services at a time.`,
      })
    );
    const inside = await renderReady();

    fireEvent.click(inside);
    fireEvent.click(screen.getByRole("button", { name: SIMULATOR_COPY.run }));

    expect(await screen.findByText(SIMULATOR_COPY.maxPlaces)).toBeInTheDocument();
    expect(screen.queryByText(SIMULATOR_COPY.error)).not.toBeInTheDocument();
  });

  it("keeps the generic wording for an unexpected server failure", async () => {
    apiMocks.postSimulation.mockRejectedValue(
      new ApiError({ status: 500, errorCode: "HTTP_ERROR", message: "Request failed with HTTP 500" })
    );
    const inside = await renderReady();

    fireEvent.click(inside);
    fireEvent.click(screen.getByRole("button", { name: SIMULATOR_COPY.run }));

    expect(await screen.findByText(SIMULATOR_COPY.error)).toBeInTheDocument();
  });
});
