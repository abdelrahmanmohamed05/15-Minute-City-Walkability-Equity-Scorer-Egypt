import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import HomePage from "@/app/page";
import { AreaSelector } from "@/components/layout/AreaSelector";
import { CityInsightsClient } from "@/features/city-insights/CityInsightsClient";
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

let mockSearchParams = new URLSearchParams("area=nasr_city");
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
      admin_definition: "First & Second Nasr City Qisms",
      source_pcodes: ["EG0101"],
      boundary_status: "verified",
      is_active: true,
      area_sqkm: 68.5,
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
      source_pcodes: ["EG0102"],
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
      admin_definition: "Obour Qism (EG1413 only)",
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
      admin_definition: "Full NUCA new city extent",
      source_pcodes: [],
      boundary_status: "pending_boundary",
      is_active: false,
      area_sqkm: null,
      data_availability: { boundaries: false, accessibility: false, walkability: false, equity: false, isochrones: false },
    },
  ],
};

function makeOverview(areaId: string): AreaOverviewResponse {
  const area = MOCK_AREAS.areas.find((a) => a.area_id === areaId)!;
  return {
    area,
    walkability: {
      mean_walkability_score: areaId === "obour_city" ? 40.8 : 53.29,
      median_walkability_score: 55.15,
      dimension_averages: { accessibility: 32.13, connectivity: 90.79, service_diversity: 33.55, network_density: 77.87 },
      score_completeness_pct: 71.87,
      classification_distribution: { Moderate: 500 },
    },
    accessibility: {
      walking_speed_kmh: 4.8,
      avg_reachable_pois_cumulative: { "5m": 4.24, "10m": 16.46, "15m": 37.14 },
      valid_origins: 1045,
      origins_with_no_reachable_services: 120,
    },
    population: {
      source: "worldpop_2020_constrained",
      reference_year: 2020,
      total_boundary_population: 666310,
      valid_allocated_population: 624115.83,
      unassigned_population: 42194.32,
      unassigned_population_pct: 6.33,
    },
    equity: {
      population_weighted_walkability_score: 54.1,
      population_weighted_accessibility_score: 33.2,
      gini_accessibility_score: 0.3287,
      standard_theil_t: 0.2234,
      theil_positive_access_only: 0.1163,
      zero_access_population_pct: 10.16,
      low_accessibility_population_pct: 22.0,
    },
    sparse_categories: areaId === "obour_city" ? ["public_transport"] : [],
    available_layers: [],
    warnings: [
      {
        code: "POPULATION_MODELED_2020",
        severity: "warning",
        message: "Population figures are modelled.",
        affected_area: areaId,
        affected_metric: "equity",
      },
    ],
  };
}

const MOCK_WALKABILITY: WalkabilityResponse = {
  area_id: "nasr_city",
  name: "Nasr City",
  governorate: "Cairo",
  unit: "score_0_to_100_unweighted_origin_grid",
  total_origins: 1454,
  complete_score_origins: 1045,
  incomplete_score_origins: 409,
  score_completeness_pct: 71.87,
  mean_walkability_score: 53.29,
  median_walkability_score: 55.15,
  std_walkability_score: 18.2,
  min_walkability_score: 0,
  max_walkability_score: 89.4,
  dimension_averages: { accessibility: 32.13, connectivity: 90.79, service_diversity: 33.55, network_density: null },
  classification_distribution: { Moderate: 500 },
  dimension_weights: { accessibility: 0.4, connectivity: 0.2, service_diversity: 0.2, network_density: 0.2 },
  infrastructure_excluded_from_composite: true,
  infrastructure_diagnostic: { sidewalk_observed_pct: 4.1, surface_observed_pct: 31.2 },
  warnings: [],
};

const MOCK_ACCESSIBILITY: AccessibilityResponse = {
  area_id: "nasr_city",
  name: "Nasr City",
  walking_speed_kmh: 4.8,
  thresholds_min: [5, 10, 15],
  total_origins: 1454,
  valid_origins: 1045,
  origins_with_no_reachable_services: 110,
  avg_reachable_pois_cumulative: { "5m": 4.24, "10m": 16.46, "15m": 37.14 },
  by_category: {},
  sensitivity_excluding_duplicate_candidates: null,
  poi_snapping_summary: {},
  warnings: [],
};

const MOCK_EQUITY: EquityResponse = {
  area_id: "nasr_city",
  name: "Nasr City",
  admin_definition: "First & Second Nasr City Qisms",
  population_source: "worldpop_2020_constrained",
  population_reference_year: 2020,
  total_boundary_population: 666310,
  valid_allocated_population: 624115.83,
  unassigned_population: 42194.32,
  unassigned_population_pct: 6.33,
  population_weighted_walkability_score: 54.1,
  unweighted_origin_walkability_score: 53.29,
  score_population_coverage_pct: 80.5,
  population_weighted_accessibility_score: 33.2,
  population_weighted_reachable_pois: { "15m": 38.0 },
  population_coverage: {},
  gini_accessibility_score: 0.3287,
  gini_reachable_pois_15m: 0.41,
  standard_theil_t: 0.2234,
  theil_positive_access_only: 0.1163,
  zero_access_population: 63410,
  zero_access_population_pct: 10.16,
  low_accessibility_population: null,
  low_accessibility_population_pct: null,
  atkinson_eps_0_5: 0.104,
  atkinson_eps_1_0: 0.215,
  quantile_gap_accessibility_20pct: {},
  underserved_scenarios: {},
  warnings: [],
};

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

function renderWithProviders(ui: ReactNode) {
  const qc = createQueryClient();
  qc.setDefaultOptions({ queries: { retry: false } });
  return render(
    <QueryClientProvider client={qc}>
      <SelectedAreaProvider>{ui}</SelectedAreaProvider>
    </QueryClientProvider>
  );
}

describe("Home, city selection and city insights", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSearchParams = new URLSearchParams("area=nasr_city");
    apiMocks.getAreas.mockResolvedValue(MOCK_AREAS);
    apiMocks.getAreaOverview.mockImplementation(async (areaId: string) => makeOverview(areaId));
    apiMocks.getWalkability.mockResolvedValue(MOCK_WALKABILITY);
    apiMocks.getAccessibility.mockResolvedValue(MOCK_ACCESSIBILITY);
    apiMocks.getEquity.mockResolvedValue(MOCK_EQUITY);
  });

  it("shows friendly city names in the selector and hides areas without walking data", async () => {
    renderWithProviders(<AreaSelector />);

    await waitFor(() => {
      expect(screen.getByRole("option", { name: "Nasr City, Cairo" })).toBeInTheDocument();
    });
    expect(screen.getByRole("option", { name: "Heliopolis, Cairo" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Obour City, Qalyubia" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /NUCA/i })).not.toBeInTheDocument();
  });

  it("renders city insights with a walkability grade, a plain-language summary and access sections", async () => {
    renderWithProviders(<CityInsightsClient />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Nasr City, Cairo" })).toBeInTheDocument();
    });

    expect(screen.getByText("Walkability")).toBeInTheDocument();
    expect(screen.getByText("Fair")).toBeInTheDocument();
    expect(screen.getByText("What you can reach in 15 minutes")).toBeInTheDocument();
    expect(screen.getByText("Who has access")).toBeInTheDocument();
    expect(screen.getByText("Fairness of access")).toBeInTheDocument();
  });

  it("keeps other cities usable when one city's summary fails to load", async () => {
    apiMocks.getAreaOverview.mockImplementation(async (areaId: string) => {
      if (areaId === "heliopolis") {
        throw new ApiError({ status: 503, errorCode: "DATASET_MISSING", message: "Missing heliopolis" });
      }
      return makeOverview(areaId);
    });

    renderWithProviders(<HomePage />);

    await waitFor(() => {
      expect(screen.getByText(/We couldn't load this city right now/i)).toBeInTheDocument();
    });
    expect(screen.getByText("Nasr City, Cairo")).toBeInTheDocument();
    expect(screen.getByText("Obour City, Qalyubia")).toBeInTheDocument();
  });

  it("shows a friendly message for an unknown city without switching silently", async () => {
    mockSearchParams = new URLSearchParams("area=nonexistent_city");
    renderWithProviders(<CityInsightsClient />);

    await waitFor(() => {
      expect(screen.getByText(/We couldn't find that city/i)).toBeInTheDocument();
    });
  });

  it("shows a friendly notice for a city without walking data", async () => {
    mockSearchParams = new URLSearchParams("area=obour_city_nuca");
    renderWithProviders(<CityInsightsClient />);

    await waitFor(() => {
      expect(screen.getByText(/Obour City \(NUCA\), Qalyubia isn't ready yet/i)).toBeInTheDocument();
    });
  });
});
