/**
 * Turns the backend's exploratory neighborhood groupings into human-friendly
 * "neighborhood types".
 *
 * Each group gets a stable, deterministic name derived from its average values
 * on the four walkability dimensions. Nothing is invented: if the averages are
 * unavailable the group simply falls back to a neutral "Neighborhood type N"
 * label rather than guessing.
 */

import type { MlClusterSizeEntry, MlTable } from "@/types";

export type DimensionKey = "access" | "connectivity" | "variety" | "density";

export const NEIGHBORHOOD_DIMENSION_LABELS: Record<DimensionKey, string> = {
  access: "Access to services",
  connectivity: "Street connectivity",
  variety: "Variety of services",
  density: "Street density",
};

/** Maps a backend feature name onto one of the four walkability dimensions. */
export function dimensionFromFeatureName(featureName: string): DimensionKey | null {
  const name = featureName.toLowerCase();
  if (name.includes("access")) return "access";
  if (name.includes("connect")) return "connectivity";
  if (name.includes("divers") || name.includes("variet")) return "variety";
  if (name.includes("densit") || name.includes("network")) return "density";
  return null;
}

export type NeighborhoodTypeInput = {
  clusterLabel: string;
  sharePct: number | null;
  averages: Partial<Record<DimensionKey, number>>;
};

export type NeighborhoodType = {
  clusterLabel: string;
  name: string;
  description: string;
  color: string;
  sharePct: number | null;
};

const TYPE_COLORS = [
  "#0f766e",
  "#0369a1",
  "#b45309",
  "#4338ca",
  "#be123c",
  "#15803d",
  "#7c3aed",
  "#a16207",
];

type Level = "high" | "mid" | "low" | "unknown";

function levelOf(value: number | undefined): Level {
  if (typeof value !== "number" || !Number.isFinite(value)) return "unknown";
  if (value >= 60) return "high";
  if (value < 40) return "low";
  return "mid";
}

function nameAndDescription(levels: Record<DimensionKey, Level>, fallbackIndex: number) {
  const { access, connectivity, variety } = levels;
  const anyKnown = access !== "unknown" || connectivity !== "unknown" || variety !== "unknown";

  if (!anyKnown) {
    return {
      name: `Neighborhood type ${fallbackIndex + 1}`,
      description: "These neighbourhoods share similar walking and access patterns.",
    };
  }

  if (access === "high" && variety === "high") {
    return connectivity === "high"
      ? {
          name: "Well-connected & service-rich",
          description: "These neighbourhoods have good streets and lots of everyday services close by.",
        }
      : {
          name: "Service-rich and easy to reach",
          description: "Many everyday services are within a short walk of these neighbourhoods.",
        };
  }

  if (connectivity === "high" && variety !== "high" && access !== "high") {
    return {
      name: "Good streets, few services",
      description: "The street network is well connected, but everyday services are few and far between.",
    };
  }

  if (access === "low" && connectivity === "low") {
    return {
      name: "Hard to walk",
      description: "Streets are poorly connected and few everyday services are within walking distance.",
    };
  }

  if (access === "high") {
    return {
      name: "Many services within reach",
      description: "Residents here can walk to a wide range of everyday services.",
    };
  }

  if (access === "low") {
    return {
      name: "Few services within reach",
      description: "Only a small number of everyday services can be reached on foot.",
    };
  }

  if (variety === "high") {
    return {
      name: "Varied services, uneven access",
      description: "A good mix of services exists, but reaching them on foot varies by location.",
    };
  }

  return {
    name: "Mixed walking conditions",
    description: "Walking conditions and nearby services vary from street to street.",
  };
}

export function deriveNeighborhoodType(
  input: NeighborhoodTypeInput,
  index: number
): NeighborhoodType {
  const levels: Record<DimensionKey, Level> = {
    access: levelOf(input.averages.access),
    connectivity: levelOf(input.averages.connectivity),
    variety: levelOf(input.averages.variety),
    density: levelOf(input.averages.density),
  };
  const { name, description } = nameAndDescription(levels, index);
  return {
    clusterLabel: input.clusterLabel,
    name,
    description,
    color: TYPE_COLORS[index % TYPE_COLORS.length],
    sharePct: input.sharePct,
  };
}

export function deriveNeighborhoodTypes(inputs: NeighborhoodTypeInput[]): NeighborhoodType[] {
  return inputs.map((input, index) => deriveNeighborhoodType(input, index));
}

/* -------------------------------------------------------------------------- */
/* Reading the raw API tables                                                  */
/* -------------------------------------------------------------------------- */

function toNumber(value: string | null | undefined): number | null {
  if (value === null || value === undefined || value.trim() === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

/** Average each group's per-feature means onto the four walkability dimensions. */
export function clusterDimensionAverages(
  table: MlTable
): Map<string, Partial<Record<DimensionKey, number>>> {
  const sums = new Map<string, Partial<Record<DimensionKey, number>>>();
  const counts = new Map<string, Partial<Record<DimensionKey, number>>>();

  for (const row of table.rows) {
    const label = row.cluster_label;
    const feature = row.feature;
    const mean = toNumber(row.mean);
    if (!label || !feature || mean === null) continue;
    const dimension = dimensionFromFeatureName(feature);
    if (!dimension) continue;

    const sum = sums.get(label) ?? {};
    const count = counts.get(label) ?? {};
    sum[dimension] = (sum[dimension] ?? 0) + mean;
    count[dimension] = (count[dimension] ?? 0) + 1;
    sums.set(label, sum);
    counts.set(label, count);
  }

  const averages = new Map<string, Partial<Record<DimensionKey, number>>>();
  for (const [label, sum] of sums) {
    const count = counts.get(label) ?? {};
    const merged: Partial<Record<DimensionKey, number>> = {};
    for (const key of Object.keys(sum) as DimensionKey[]) {
      const n = count[key] ?? 0;
      if (n > 0) merged[key] = (sum[key] as number) / n;
    }
    averages.set(label, merged);
  }
  return averages;
}

/**
 * Builds the human neighborhood types for one city, filtering out noise points.
 * Returns an empty list when the backend has nothing to show.
 */
export function neighborhoodTypesFromTables(
  clusterSizeSummary: MlClusterSizeEntry[],
  dimensionTable: MlTable | undefined
): NeighborhoodType[] {
  const entries = clusterSizeSummary.filter((entry) => entry.is_noise !== true);
  if (entries.length === 0) return [];
  const averages = dimensionTable ? clusterDimensionAverages(dimensionTable) : new Map();
  const inputs: NeighborhoodTypeInput[] = entries.map((entry) => ({
    clusterLabel: entry.cluster_label,
    sharePct: typeof entry.fraction === "number" ? entry.fraction * 100 : null,
    averages: averages.get(entry.cluster_label) ?? {},
  }));
  return deriveNeighborhoodTypes(inputs);
}

export type WalkabilityFactorBar = {
  key: DimensionKey;
  label: string;
  widthPct: number;
};

/** Top factors behind walkability, derived from the grouping separation table. */
export function walkabilityFactorBars(
  table: MlTable,
  metricKey: "normalized_separation_score" | "standardized_mean_difference"
): WalkabilityFactorBar[] {
  const totals = new Map<DimensionKey, number>();
  for (const row of table.rows) {
    const feature = row.feature;
    const value = toNumber(row[metricKey]);
    if (!feature || value === null) continue;
    const dimension = dimensionFromFeatureName(feature);
    if (!dimension) continue;
    totals.set(dimension, (totals.get(dimension) ?? 0) + Math.abs(value));
  }
  const entries = Array.from(totals.entries()).sort((a, b) => b[1] - a[1]).slice(0, 4);
  if (entries.length === 0) return [];
  const max = entries[0][1] || 1;
  return entries.map(([key, total]) => ({
    key,
    label: NEIGHBORHOOD_DIMENSION_LABELS[key],
    widthPct: Math.max(8, Math.round((total / max) * 100)),
  }));
}
