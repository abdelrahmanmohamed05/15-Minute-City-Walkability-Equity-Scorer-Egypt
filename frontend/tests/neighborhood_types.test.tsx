import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NeighborhoodTypesClient } from "@/features/neighborhood-types/NeighborhoodTypesClient";
import { SelectedAreaProvider } from "@/hooks/useSelectedArea";
import { createQueryClient } from "@/lib/queryClient";
import {
  deriveNeighborhoodTypes,
  SIMILAR_GROUPS_NOTE,
} from "@/lib/presentation/neighborhoodTypes";
import type { DimensionKey } from "@/lib/presentation/neighborhoodTypes";

vi.mock("next/navigation", () => {
  const params = new URLSearchParams("area=obour_city");
  return {
    useRouter: () => ({ replace: vi.fn() }),
    usePathname: () => "/neighborhood-types",
    useSearchParams: () => params,
  };
});

const apiMocks = vi.hoisted(() => ({
  getAreas: vi.fn(),
  getAreaOverview: vi.fn(),
  getMlAvailability: vi.fn(),
  getMlClusters: vi.fn(),
  getMlExplainability: vi.fn(),
}));

vi.mock("@/services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/api")>();
  return {
    ...actual,
    getAreas: apiMocks.getAreas,
    getAreaOverview: apiMocks.getAreaOverview,
    getMlAvailability: apiMocks.getMlAvailability,
    getMlClusters: apiMocks.getMlClusters,
    getMlExplainability: apiMocks.getMlExplainability,
  };
});

type Dimensions = Record<DimensionKey, number>;

function group(clusterLabel: string, sharePct: number, averages: Dimensions) {
  return { clusterLabel, sharePct, averages };
}

const FEATURE_BY_DIMENSION: Record<DimensionKey, string> = {
  access: "accessibility_score",
  connectivity: "connectivity_score",
  variety: "service_diversity_score",
  density: "network_density_score",
};

function profileTable(means: Array<{ label: string; values: Dimensions }>) {
  const rows = means.flatMap(({ label, values }) =>
    (Object.keys(FEATURE_BY_DIMENSION) as DimensionKey[]).map((dimension) => ({
      scope: "cluster",
      cluster_label: label,
      is_noise: "False",
      feature: FEATURE_BY_DIMENSION[dimension],
      mean: String(values[dimension]),
    }))
  );
  return { columns: ["cluster_label", "feature", "mean"], rows, row_count: rows.length, truncated: false };
}

function sizes(entries: Array<{ label: string; fraction: number }>) {
  return entries.map(({ label, fraction }) => ({
    cluster_label: label,
    is_noise: false,
    n_origins: Math.round(fraction * 100),
    fraction,
  }));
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

describe("neighborhood type naming (relative to the city)", () => {
  it("gives three groups with the same absolute levels three different names and descriptions", () => {
    // Every group sits in the same absolute band (good streets, few services),
    // which used to give all three cards the same title.
    const set = deriveNeighborhoodTypes(
      [
        group("0", 33.3, { access: 65, connectivity: 90, variety: 10, density: 70 }),
        group("1", 33.3, { access: 82, connectivity: 92, variety: 20, density: 75 }),
        group("2", 33.4, { access: 75, connectivity: 88, variety: 30, density: 60 }),
      ],
      { cityName: "Obour City" }
    );

    expect(set.similar).toBe(false);
    const names = set.types.map((type) => type.name);
    const descriptions = set.types.map((type) => type.description);
    expect(new Set(names).size).toBe(3);
    expect(new Set(descriptions).size).toBe(3);
    for (const description of descriptions) {
      expect(description.startsWith("Compared with the rest of Obour City")).toBe(true);
    }
    // Each group is described by the dimension where it stands out most.
    expect(names).toEqual([
      "Fewer kinds of services",
      "Better access than most of the city",
      "More service variety",
    ]);
    // "How they differ" never needs the reader to interpret a score.
    for (const type of set.types) {
      expect(type.differences.length).toBeGreaterThan(0);
      expect(type.differences.join(" ")).not.toMatch(/\d/);
    }
  });

  it("does not invent differences when the groups are near-identical", () => {
    const set = deriveNeighborhoodTypes(
      [
        group("0", 50, { access: 70, connectivity: 90, variety: 30, density: 60 }),
        group("1", 30, { access: 71, connectivity: 90.5, variety: 31, density: 60.5 }),
        group("2", 20, { access: 72, connectivity: 91, variety: 32, density: 61 }),
      ],
      { cityName: "Obour City" }
    );

    expect(set.similar).toBe(true);
    expect(set.similarNote).toBe(SIMILAR_GROUPS_NOTE);
    expect(set.types.map((type) => type.name)).toEqual(["Group A", "Group B", "Group C"]);
    const descriptions = set.types.map((type) => type.description);
    expect(new Set(descriptions).size).toBe(3);
    for (const description of descriptions) {
      expect(description).not.toMatch(/\d+ points|score|z-score|cluster/i);
    }
  });

  it("keeps unique, sensible names for Nasr City and Heliopolis", () => {
    const nasr = deriveNeighborhoodTypes(
      [
        group("0", 70.239234, { access: 43.901903, connectivity: 98.02294, variety: 47.021871, density: 93.236449 }),
        group("1", 29.760766, { access: 4.345123, connectivity: 73.709467, variety: 1.741293, density: 41.601477 }),
      ],
      { cityName: "Nasr City" }
    );
    const heliopolis = deriveNeighborhoodTypes(
      [
        group("0", 76.428571, { access: 75.345794, connectivity: 99.514019, variety: 81.727921, density: 87.650797 }),
        group("1", 23.571429, { access: 28.101012, connectivity: 89.642548, variety: 32.372191, density: 46.191973 }),
      ],
      { cityName: "Heliopolis" }
    );

    for (const set of [nasr, heliopolis]) {
      expect(set.similar).toBe(false);
      expect(set.types).toHaveLength(2);
      expect(new Set(set.types.map((type) => type.name)).size).toBe(2);
      expect(new Set(set.types.map((type) => `${type.name}|${type.description}`)).size).toBe(2);
    }
    expect(nasr.types.map((type) => type.name)).toEqual([
      "Denser street network",
      "Sparser street network",
    ]);
    expect(heliopolis.types.map((type) => type.name)).toEqual([
      "More service variety",
      "Fewer kinds of services",
    ]);
  });

  it("names the three Obour City groups differently", () => {
    const set = deriveNeighborhoodTypes(
      [
        group("0", 50.230415, { access: 6.736996, connectivity: 98.736372, variety: 0.75795, density: 79.553521 }),
        group("1", 37.327189, { access: 23.032917, connectivity: 99.966019, variety: 50.33316, density: 96.78787 }),
        group("2", 12.442396, { access: 1.864193, connectivity: 77.55857, variety: 0, density: 40.227978 }),
      ],
      { cityName: "Obour City" }
    );

    const names = set.types.map((type) => type.name);
    expect(new Set(names).size).toBe(3);
    expect(names).toEqual([
      "Fewer kinds of services",
      "More service variety",
      "Sparser street network",
    ]);
  });
});

describe("neighborhood types page", () => {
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
    apiMocks.getAreaOverview.mockResolvedValue({ sparse_categories: [] });
    apiMocks.getMlAvailability.mockResolvedValue({
      area_id: "obour_city",
      profiles: [],
      available_profiles: ["dimension_level"],
      limitations: [],
      global_limitations: [],
    });
  });

  it("shows the fairly-similar note, the group share and how they differ", async () => {
    apiMocks.getMlClusters.mockResolvedValue({
      cluster_size_summary: sizes([
        { label: "0", fraction: 0.5 },
        { label: "1", fraction: 0.3 },
        { label: "2", fraction: 0.2 },
      ]),
      assignments: [],
    });
    apiMocks.getMlExplainability.mockResolvedValue({
      cluster_feature_profiles: profileTable([
        { label: "0", values: { access: 70, connectivity: 90, variety: 30, density: 60 } },
        { label: "1", values: { access: 71, connectivity: 90.5, variety: 31, density: 60.5 } },
        { label: "2", values: { access: 72, connectivity: 91, variety: 32, density: 61 } },
      ]),
      feature_distinction_ranking: { columns: [], rows: [], row_count: 0, truncated: false },
      feature_distinction_metrics: { columns: [], rows: [], row_count: 0, truncated: false },
    });

    renderWithClient(<NeighborhoodTypesClient />);

    await waitFor(() => {
      expect(screen.getByText(SIMILAR_GROUPS_NOTE)).toBeInTheDocument();
    });
    expect(screen.getByRole("heading", { name: "Group A" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Group B" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Group C" })).toBeInTheDocument();
    // The share is of the analysed locations, not of the city's area.
    expect(screen.getByText("50.0% of the locations analysed")).toBeInTheDocument();
    expect(screen.queryByText(/of the city/)).not.toBeInTheDocument();
    expect(screen.getAllByText("How they differ").length).toBeGreaterThanOrEqual(1);
  });

  it("names each group apart and adds the absolute reading only when it helps", async () => {
    apiMocks.getMlClusters.mockResolvedValue({
      cluster_size_summary: sizes([
        { label: "0", fraction: 50.23 },
        { label: "1", fraction: 37.33 },
        { label: "2", fraction: 12.44 },
      ]),
      assignments: [],
    });
    apiMocks.getMlExplainability.mockResolvedValue({
      cluster_feature_profiles: profileTable([
        { label: "0", values: { access: 6.74, connectivity: 98.74, variety: 0.76, density: 79.55 } },
        { label: "1", values: { access: 23.03, connectivity: 99.97, variety: 50.33, density: 96.79 } },
        { label: "2", values: { access: 1.86, connectivity: 77.56, variety: 0, density: 40.23 } },
      ]),
      feature_distinction_ranking: { columns: [], rows: [], row_count: 0, truncated: false },
      feature_distinction_metrics: { columns: [], rows: [], row_count: 0, truncated: false },
    });

    renderWithClient(<NeighborhoodTypesClient />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Fewer kinds of services" })).toBeInTheDocument();
    });
    expect(screen.getByRole("heading", { name: "More service variety" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Sparser street network" })).toBeInTheDocument();
    expect(screen.queryByText(SIMILAR_GROUPS_NOTE)).not.toBeInTheDocument();
    // Absolute reading appears as a second clause only where it adds information.
    expect(
      screen.getByText(/though access to services overall is still limited here/)
    ).toBeInTheDocument();
  });
});
