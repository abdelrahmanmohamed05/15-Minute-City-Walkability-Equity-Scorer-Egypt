import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CityInsightsClient } from "@/features/city-insights/CityInsightsClient";
import { CompareCitiesClient } from "@/features/compare-cities/CompareCitiesClient";
import { ReportsClient } from "@/features/reports/ReportsClient";
import { SelectedAreaProvider } from "@/hooks/useSelectedArea";
import { createQueryClient } from "@/lib/queryClient";
import { ApiError } from "@/services/api";
import type {
  AccessibilityResponse,
  AreaListResponse,
  AreaOverviewResponse,
  EquityResponse,
  WalkabilityResponse,
} from "@/types";

let mockSearchParams = new URLSearchParams("area=obour_city");
const mockReplace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mockReplace }),
  usePathname: () => "/city-insights",
  useSearchParams: () => mockSearchParams,
}));

const MOCK_AREAS: AreaListResponse = {
  count: 4,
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

const MOCK_OBOUR_ACC: AccessibilityResponse = {
  area_id: "obour_city",
  name: "Obour City",
  walking_speed_kmh: 4.8,
  thresholds_min: [5, 10, 15],
  total_origins: 279,
  valid_origins: 217,
  origins_with_no_reachable_services: 53,
  avg_reachable_pois_cumulative: { "5m": 0.27, "10m": 0.99, "15m": 2.04 },
  by_category: {
    healthcare: { pct_origins_with_access: 15.21, median_nearest_time_min: 10.63, mean_reachable_15m: 0.15 },
    education: { pct_origins_with_access: 0.0, median_nearest_time_min: null, mean_reachable_15m: 0.0 },
    grocery: { pct_origins_with_access: 64.52, median_nearest_time_min: 9.16, mean_reachable_15m: 1.65 },
    parks_recreation: { pct_origins_with_access: 23.96, median_nearest_time_min: 10.72, mean_reachable_15m: 0.24 },
    public_transport: { pct_origins_with_access: 0.0, median_nearest_time_min: null, mean_reachable_15m: 0.0 },
  },
  sensitivity_excluding_duplicate_candidates: null,
  poi_snapping_summary: { total_pois: 19, snapped_pois: 19, unsnapped_pois: 0, mean_snap_distance_m: 12.4 },
  warnings: [],
};

const MOCK_EQ: EquityResponse = {
  area_id: "obour_city",
  name: "Obour City",
  admin_definition: "Obour Qism",
  population_source: "worldpop_2020_constrained",
  population_reference_year: 2020,
  total_boundary_population: 59691.46,
  valid_allocated_population: 53548.52,
  unassigned_population: 6142.94,
  unassigned_population_pct: 10.29,
  population_weighted_walkability_score: 41.2,
  unweighted_origin_walkability_score: 40.8,
  score_population_coverage_pct: 77.78,
  population_weighted_accessibility_score: 18.4,
  population_weighted_reachable_pois: { "15m": 2.1 },
  population_coverage: {
    "5m": { pct_with_ge_1_poi: 12.5, pct_with_ge_target_pois: 3.2, pop_without_access: 46854 },
    "10m": { pct_with_ge_1_poi: 45.0, pct_with_ge_target_pois: 11.0, pop_without_access: 29451 },
    "15m": { pct_with_ge_1_poi: 73.93, pct_with_ge_target_pois: 22.1, pop_without_access: 13960 },
  },
  gini_accessibility_score: 0.5255,
  gini_reachable_pois_15m: 0.61,
  standard_theil_t: 0.5064,
  theil_positive_access_only: 0.2043,
  zero_access_population: 13960,
  zero_access_population_pct: 26.07,
  low_accessibility_population: null,
  low_accessibility_population_pct: null,
  atkinson_eps_0_5: 0.241,
  atkinson_eps_1_0: 0.452,
  quantile_gap_accessibility_20pct: { bottom_mean: 0.0, top_mean: 42.5, abs_gap: 42.5, top_to_bottom_ratio: null },
  underserved_scenarios: {
    zero_access_15m: { description: "Zero reachable services", underserved_population: 13960, pct_of_valid_population: 26.07 },
  },
  warnings: [
    {
      code: "OBOUR_QISM_SCOPE_AND_OSM_SPARSITY",
      severity: "high",
      message: "Sparse public map coverage in this area.",
      affected_area: "obour_city",
      affected_metric: "equity",
    },
  ],
};

const MOCK_WK: WalkabilityResponse = {
  area_id: "obour_city",
  name: "Obour City",
  governorate: "Qalyubia",
  unit: "score_0_to_100",
  total_origins: 279,
  complete_score_origins: 217,
  incomplete_score_origins: 62,
  score_completeness_pct: 77.78,
  mean_walkability_score: 40.8,
  median_walkability_score: 41.0,
  std_walkability_score: 14.0,
  min_walkability_score: 0,
  max_walkability_score: 75.0,
  dimension_averages: { accessibility: 18.4, connectivity: 62.0, service_diversity: 21.0, network_density: null },
  classification_distribution: { Low: 100 },
  dimension_weights: { accessibility: 0.4, connectivity: 0.2, service_diversity: 0.2, network_density: 0.2 },
  infrastructure_excluded_from_composite: true,
  infrastructure_diagnostic: { sidewalk_observed_pct: 0.5, surface_observed_pct: 12.0 },
  warnings: [],
};

function makeOverview(areaId: string): AreaOverviewResponse {
  const area = MOCK_AREAS.areas.find((a) => a.area_id === areaId)!;
  return {
    area,
    walkability: {
      mean_walkability_score: areaId === "obour_city" ? 40.8 : 53.29,
      median_walkability_score: 50.0,
      dimension_averages: {
        accessibility: 30.0,
        connectivity: 80.0,
        service_diversity: 30.0,
        network_density: areaId === "obour_city" ? null : 77.87,
      },
      score_completeness_pct: 75.0,
      classification_distribution: {},
    },
    accessibility: {
      walking_speed_kmh: 4.8,
      avg_reachable_pois_cumulative: { "5m": 0.27, "10m": 0.99, "15m": areaId === "obour_city" ? 2.04 : 37.14 },
      valid_origins: 217,
      origins_with_no_reachable_services: 53,
    },
    population: {
      source: "worldpop_2020_constrained",
      reference_year: 2020,
      total_boundary_population: 59691,
      valid_allocated_population: 53548,
      unassigned_population: 6143,
      unassigned_population_pct: 10.29,
    },
    equity: {
      population_weighted_walkability_score: 41.2,
      population_weighted_accessibility_score: 18.4,
      gini_accessibility_score: 0.5255,
      standard_theil_t: 0.5064,
      theil_positive_access_only: 0.2043,
      zero_access_population_pct: 26.07,
      low_accessibility_population_pct: null,
    },
    sparse_categories: areaId === "obour_city" ? ["public_transport"] : [],
    available_layers: [],
    warnings: [],
  };
}

const apiMocks = vi.hoisted(() => ({
  getAreas: vi.fn(),
  getAreaOverview: vi.fn(),
  getWalkability: vi.fn(),
  getAccessibility: vi.fn(),
  getEquity: vi.fn(),
}));

vi.mock("@/services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/api")>();
  return {
    ...actual,
    getAreas: apiMocks.getAreas,
    getAreaOverview: apiMocks.getAreaOverview,
    getWalkability: apiMocks.getWalkability,
    getAccessibility: apiMocks.getAccessibility,
    getEquity: apiMocks.getEquity,
  };
});

function renderWithClient(ui: ReactNode) {
  const qc = createQueryClient();
  qc.setDefaultOptions({ queries: { retry: false } });
  return render(
    <QueryClientProvider client={qc}>
      <SelectedAreaProvider>{ui}</SelectedAreaProvider>
    </QueryClientProvider>
  );
}

describe("City insights and city summary", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSearchParams = new URLSearchParams("area=obour_city");
    apiMocks.getAreas.mockResolvedValue(MOCK_AREAS);
    apiMocks.getAreaOverview.mockImplementation(async (areaId: string) => makeOverview(areaId));
    apiMocks.getWalkability.mockResolvedValue(MOCK_WK);
    apiMocks.getAccessibility.mockResolvedValue(MOCK_OBOUR_ACC);
    apiMocks.getEquity.mockResolvedValue(MOCK_EQ);
  });

  it("renders city insights with friendly service names, fairness wording and no technical metric names", async () => {
    renderWithClient(<CityInsightsClient />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Obour City, Qalyubia" })).toBeInTheDocument();
    });

    expect(screen.getByText("Poor")).toBeInTheDocument();
    expect(screen.getByText("What you can reach in 15 minutes")).toBeInTheDocument();
    expect(screen.getByText("Food and groceries")).toBeInTheDocument();
    expect(screen.getByText("Healthcare")).toBeInTheDocument();
    expect(screen.getByText("64.5%")).toBeInTheDocument();
    expect(screen.getByText("26.1%")).toBeInTheDocument();
    expect(screen.getByText("Fairness of access")).toBeInTheDocument();
    expect(screen.getByText("Very uneven")).toBeInTheDocument();
    expect(screen.getAllByText("Not available").length).toBeGreaterThanOrEqual(1);

    // No technical metric names reach the page
    expect(screen.queryByText(/Gini/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Theil/i)).not.toBeInTheDocument();
  });

  it("renders the city summary with friendly labels and prints on request", async () => {
    const printSpy = vi.fn();
    vi.stubGlobal("print", printSpy);

    renderWithClient(<ReportsClient />);

    await waitFor(() => {
      expect(screen.getByText("Download city summary")).toBeInTheDocument();
    });

    expect(screen.getByText("Obour City, Qalyubia")).toBeInTheDocument();
    expect(screen.getByText("Average services reachable in 15 minutes")).toBeInTheDocument();
    expect(screen.getByText("Fairness of access")).toBeInTheDocument();
    expect(screen.getByText(/OpenStreetMap contributors/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Print or save as PDF/i }));
    expect(printSpy).toHaveBeenCalledTimes(1);
  });

  it("shows one friendly message when a city summary fails to load", async () => {
    apiMocks.getWalkability.mockRejectedValue(
      new ApiError({ status: 503, errorCode: "DATASET_MISSING", message: "Dataset unavailable" })
    );

    renderWithClient(<ReportsClient />);

    await waitFor(() => {
      expect(screen.getByText(/We can't load this city right now/i)).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("shows an unmapped category as not enough data instead of 0%", async () => {
    renderWithClient(<CityInsightsClient />);

    await waitFor(() => {
      expect(screen.getByText("Not enough map data yet")).toBeInTheDocument();
    });

    // The public transport card keeps its name and icon but has no value or bar.
    expect(screen.getByText("Public transport")).toBeInTheDocument();
    expect(
      screen.getByText(/Buses and minibuses run here, but their stops aren't on open maps yet/i)
    ).toBeInTheDocument();
    // Categories that do have mapped places keep showing their percentages.
    expect(screen.getByText("64.5%")).toBeInTheDocument();
    expect(screen.getByText("15.2%")).toBeInTheDocument();
    // A neutral sentence explains the score, in plain language.
    expect(
      screen.getByText(/This score is based on the services available on open maps/i)
    ).toBeInTheDocument();
  });

  it("renders every category normally when each one has mapped places", async () => {
    mockSearchParams = new URLSearchParams("area=heliopolis");
    apiMocks.getAccessibility.mockResolvedValue({
      ...MOCK_OBOUR_ACC,
      area_id: "heliopolis",
      name: "Heliopolis",
      by_category: {
        healthcare: { pct_origins_with_access: 92.1, median_nearest_time_min: 4.2, mean_reachable_15m: 9.4 },
        education: { pct_origins_with_access: 88.0, median_nearest_time_min: 5.0, mean_reachable_15m: 5.2 },
        grocery: { pct_origins_with_access: 99.0, median_nearest_time_min: 2.1, mean_reachable_15m: 14.0 },
        parks_recreation: { pct_origins_with_access: 70.0, median_nearest_time_min: 7.0, mean_reachable_15m: 3.3 },
        public_transport: {
          pct_origins_with_access: 61.0,
          median_nearest_time_min: 6.4,
          mean_reachable_15m: 1.9,
        },
      },
    });

    renderWithClient(<CityInsightsClient />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Heliopolis, Cairo" })).toBeInTheDocument();
    });
    expect(screen.getByText("92.1%")).toBeInTheDocument();
    expect(screen.getByText("61.0%")).toBeInTheDocument();
    expect(screen.queryByText("Not enough map data yet")).not.toBeInTheDocument();
    expect(
      screen.queryByText(/This score is based on the services available on open maps/i)
    ).not.toBeInTheDocument();
  });

  it("marks an unmapped category as not enough data in the printed city summary", async () => {
    renderWithClient(<ReportsClient />);

    await waitFor(() => {
      expect(screen.getByText("Everyday places in 15 minutes")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("Not enough data")).toBeInTheDocument();
    });
    expect(
      screen.getByText(/This score is based on the services available on open maps/i)
    ).toBeInTheDocument();
  });
});

describe("Compare cities table", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSearchParams = new URLSearchParams("area=obour_city");
    apiMocks.getAreas.mockResolvedValue(MOCK_AREAS);
    apiMocks.getAreaOverview.mockImplementation(async (areaId: string) => makeOverview(areaId));
  });

  it("flags a city whose category has no mapped places instead of showing a value", async () => {
    renderWithClient(<CompareCitiesClient />);

    await waitFor(() => {
      expect(screen.getByText("Obour City, Qalyubia")).toBeInTheDocument();
    });

    expect(screen.getByRole("columnheader", { name: "Not enough data" })).toBeInTheDocument();
    expect(screen.getByText("Public transport")).toBeInTheDocument();
  });

  it("keeps the table unchanged when every city has data for every category", async () => {
    apiMocks.getAreaOverview.mockImplementation(async (areaId: string) => ({
      ...makeOverview(areaId),
      sparse_categories: [],
    }));

    renderWithClient(<CompareCitiesClient />);

    await waitFor(() => {
      expect(screen.getByText("Obour City, Qalyubia")).toBeInTheDocument();
    });

    expect(screen.queryByRole("columnheader", { name: "Not enough data" })).not.toBeInTheDocument();
    expect(screen.queryByText("Not enough data")).not.toBeInTheDocument();
  });
});
