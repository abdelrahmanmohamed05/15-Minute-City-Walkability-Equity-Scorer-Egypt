/**
 * Turns the backend's exploratory neighborhood groupings into human-friendly
 * "neighborhood types".
 *
 * Groupings are named RELATIVE to the rest of their own city: each group is
 * described by the one or two dimensions where it stands out most against the
 * city-wide average (weighted by how many locations the group holds). Absolute
 * levels (high/low) are only used as a second clause, because absolute
 * thresholds make every group of a city look the same.
 *
 * Nothing is invented: when the groups are too alike to separate, the set is
 * flagged as "similar" and the page says so instead of naming differences that
 * are not there.
 */

import type { MlClusterSizeEntry, MlTable } from "@/types";

export type DimensionKey = "access" | "connectivity" | "variety" | "density";

export const NEIGHBORHOOD_DIMENSION_LABELS: Record<DimensionKey, string> = {
  access: "Access to services",
  connectivity: "Street connectivity",
  variety: "Variety of services",
  density: "Street density",
};

/** Minimum gap from the city average, in score points, worth naming. */
export const MIN_DIMENSION_GAP = 5;

/** Gap between groups below which a city is reported as "fairly similar". */
export const SIMILAR_GROUPS_NOTE =
  "Neighborhoods in this city are fairly similar to each other";

const DIMENSION_ORDER: DimensionKey[] = ["access", "connectivity", "variety", "density"];

const GROUP_LETTERS = "ABCDEFGH";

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
  /** Share of the analysed locations that fall in this group (percent). */
  sharePct: number | null;
  averages: Partial<Record<DimensionKey, number>>;
};

export type NeighborhoodType = {
  clusterLabel: string;
  name: string;
  description: string;
  color: string;
  sharePct: number | null;
  /** Up to two plain-language lines: how this group differs from the city average. */
  differences: string[];
};

export type NeighborhoodTypeSet = {
  types: NeighborhoodType[];
  /** True when the groups are too alike to be named apart. */
  similar: boolean;
  /** Neutral sentence shown above the cards when `similar` is true. */
  similarNote: string | null;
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

type Direction = "higher" | "lower";

type DimensionPhrase = {
  /** Card title when this is the group's strongest difference. */
  headline: Record<Direction, string>;
  /** Short form used when two dimensions have to be combined into one title. */
  short: Record<Direction, string>;
  /** Clause that follows "Compared with the rest of the city, ...". */
  clause: Record<Direction, string>;
};

const DIMENSION_PHRASES: Record<DimensionKey, DimensionPhrase> = {
  access: {
    headline: {
      higher: "Better access than most of the city",
      lower: "Fewer services within reach",
    },
    short: { higher: "better access", lower: "fewer services within reach" },
    clause: {
      higher: "these areas can reach more everyday services on foot",
      lower: "these areas can reach fewer everyday services on foot",
    },
  },
  connectivity: {
    headline: { higher: "Best-connected streets", lower: "Less connected streets" },
    short: { higher: "better-connected streets", lower: "less connected streets" },
    clause: {
      higher: "the streets here are better connected than elsewhere in the city",
      lower: "the streets here are less well connected than elsewhere in the city",
    },
  },
  variety: {
    headline: { higher: "More service variety", lower: "Fewer kinds of services" },
    short: { higher: "more service variety", lower: "fewer kinds of services" },
    clause: {
      higher: "there is a wider mix of everyday services here",
      lower: "there is a narrower mix of everyday services here",
    },
  },
  density: {
    headline: { higher: "Denser street network", lower: "Sparser street network" },
    short: { higher: "denser streets", lower: "sparser streets" },
    clause: {
      higher: "more streets are packed into each area here",
      lower: "fewer streets are packed into each area here",
    },
  },
};

type DimensionGap = {
  key: DimensionKey;
  value: number;
  gap: number;
};

function directionOf(gap: number): Direction {
  return gap >= 0 ? "higher" : "lower";
}

function isNumber(value: number | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

/** City-wide average of each dimension, weighted by how many locations a group holds. */
function cityAverages(
  inputs: NeighborhoodTypeInput[]
): Record<DimensionKey, number | null> {
  const result = {} as Record<DimensionKey, number | null>;
  for (const key of DIMENSION_ORDER) {
    let weighted = 0;
    let weight = 0;
    for (const input of inputs) {
      const value = input.averages[key];
      if (!isNumber(value)) continue;
      const w = isNumber(input.sharePct ?? undefined) && (input.sharePct as number) > 0
        ? (input.sharePct as number)
        : 1;
      weighted += value * w;
      weight += w;
    }
    result[key] = weight > 0 ? weighted / weight : null;
  }
  return result;
}

/**
 * True when no dimension separates the groups by at least the minimum gap,
 * i.e. the city is made of near-identical groups.
 */
function groupsAreSimilar(
  inputs: NeighborhoodTypeInput[],
  averages: Record<DimensionKey, number | null>
): boolean {
  if (inputs.length < 2) return false;
  let comparedDimensions = 0;
  for (const key of DIMENSION_ORDER) {
    if (averages[key] === null) continue;
    const values = inputs
      .map((input) => input.averages[key])
      .filter((value): value is number => isNumber(value));
    if (values.length < 2) continue;
    comparedDimensions += 1;
    if (Math.max(...values) - Math.min(...values) >= MIN_DIMENSION_GAP) return false;
  }
  return comparedDimensions > 0;
}

/**
 * Second clause with the absolute reading, used only when it adds information:
 * a dimension whose overall level contradicts the relative story.
 */
function absoluteClause(
  input: NeighborhoodTypeInput,
  standoutKey: DimensionKey,
  direction: Direction
): string | null {
  for (const key of DIMENSION_ORDER) {
    if (key === standoutKey) continue;
    const value = input.averages[key];
    if (!isNumber(value)) continue;
    const label = NEIGHBORHOOD_DIMENSION_LABELS[key].toLowerCase();
    if (direction === "higher" && value < 40) {
      return `though ${label} overall is still limited here`;
    }
    if (direction === "lower" && value >= 80) {
      return `though ${label} overall is already strong here`;
    }
  }
  return null;
}

function differenceLine(key: DimensionKey, direction: Direction, scale?: "slight" | "plain"): string {
  const suffix = direction === "higher" ? "higher than average" : "lower than average";
  if (scale === "slight") {
    const compared = direction === "higher" ? "higher" : "lower";
    return `${NEIGHBORHOOD_DIMENSION_LABELS[key]}: slightly ${compared} than the other groups`;
  }
  return `${NEIGHBORHOOD_DIMENSION_LABELS[key]}: ${suffix}`;
}

function shareSentence(sharePct: number | null): string {
  if (!isNumber(sharePct ?? undefined)) return "";
  return `It holds ${Math.round(sharePct as number)}% of the locations analysed in the city.`;
}

/* -------------------------------------------------------------------------- */
/* Naming                                                                      */
/* -------------------------------------------------------------------------- */

function buildSimilarSet(
  inputs: NeighborhoodTypeInput[],
  gaps: DimensionGap[][],
  cityName: string
): NeighborhoodTypeSet {
  const types = inputs.map((input, index) => {
    const ranked = gaps[index];
    const top = ranked[0] ?? null;
    const letter = GROUP_LETTERS[index] ?? String(index + 1);
    const differs = top && Math.abs(top.gap) >= 0.5 ? [differenceLine(top.key, directionOf(top.gap), "slight")] : [];
    const description =
      index === 0
        ? `Shares almost the same profile as the other groups in ${cityName}. ${shareSentence(input.sharePct)}`.trim()
        : top && Math.abs(top.gap) >= 0.5
          ? `Compared with Group A, this group is slightly ${directionOf(top.gap)} on ${NEIGHBORHOOD_DIMENSION_LABELS[top.key].toLowerCase()}. ${shareSentence(input.sharePct)}`.trim()
          : `Compared with Group A, this group has almost the same profile. ${shareSentence(input.sharePct)}`.trim();
    return {
      clusterLabel: input.clusterLabel,
      name: `Group ${letter}`,
      description,
      color: TYPE_COLORS[index % TYPE_COLORS.length],
      sharePct: input.sharePct,
      differences: differs,
    };
  });
  return { types, similar: true, similarNote: SIMILAR_GROUPS_NOTE };
}

export function deriveNeighborhoodTypes(
  inputs: NeighborhoodTypeInput[],
  options: { cityName?: string } = {}
): NeighborhoodTypeSet {
  if (inputs.length === 0) return { types: [], similar: false, similarNote: null };

  const cityName = options.cityName?.trim() || "the city";
  const averages = cityAverages(inputs);

  // Without any dimension data nothing can be compared: stay neutral.
  if (DIMENSION_ORDER.every((key) => averages[key] === null)) {
    return {
      types: inputs.map((input, index) => ({
        clusterLabel: input.clusterLabel,
        name: `Neighborhood type ${index + 1}`,
        description: "These neighbourhoods share similar walking and access patterns.",
        color: TYPE_COLORS[index % TYPE_COLORS.length],
        sharePct: input.sharePct,
        differences: [],
      })),
      similar: false,
      similarNote: null,
    };
  }

  const gaps: DimensionGap[][] = inputs.map((input) =>
    DIMENSION_ORDER.flatMap((key) => {
      const value = input.averages[key];
      const average = averages[key];
      if (!isNumber(value) || average === null) return [];
      return [{ key, value, gap: value - average }];
    }).sort((a, b) => Math.abs(b.gap) - Math.abs(a.gap))
  );

  if (groupsAreSimilar(inputs, averages)) {
    return buildSimilarSet(inputs, gaps, cityName);
  }

  // First pass: the strongest difference per group becomes its title.
  const rankedGaps = gaps.map((list) => list.filter((item) => Math.abs(item.gap) >= MIN_DIMENSION_GAP));
  const primaryNames = rankedGaps.map((list) =>
    list.length === 0
      ? "Close to the city average"
      : DIMENSION_PHRASES[list[0].key].headline[directionOf(list[0].gap)]
  );
  const nameUse = new Map<string, number>();
  for (const name of primaryNames) nameUse.set(name, (nameUse.get(name) ?? 0) + 1);

  const used = new Set<string>();
  let fallbackCount = 0;

  const types = inputs.map((input, index) => {
    const ranked = rankedGaps[index];
    const best = ranked[0] ?? null;
    let name = primaryNames[index];
    let description: string;
    let differences: string[] = [];

    if (nameUse.get(name) !== 1 && best) {
      // Tie on the strongest dimension: combine it with the next strongest one.
      const second = ranked[1];
      if (second) {
        const combined = `${name} and ${DIMENSION_PHRASES[second.key].short[directionOf(second.gap)]}`;
        if (!used.has(combined)) name = combined;
      }
    }
    if (used.has(name)) {
      const letter = GROUP_LETTERS[fallbackCount] ?? String(fallbackCount + 1);
      fallbackCount += 1;
      name = `Group ${letter}`;
    }
    used.add(name);

    if (best) {
      const direction = directionOf(best.gap);
      const clause = absoluteClause(input, best.key, direction);
      description = `Compared with the rest of ${cityName}, ${DIMENSION_PHRASES[best.key].clause[direction]}${
        clause ? `, ${clause}` : ""
      }.`;
      differences = ranked
        .slice(0, 2)
        .map((item) => differenceLine(item.key, directionOf(item.gap)));
    } else {
      description = `Compared with the rest of ${cityName}, this group sits close to the average on every measure.`;
    }

    return {
      clusterLabel: input.clusterLabel,
      name,
      description,
      color: TYPE_COLORS[index % TYPE_COLORS.length],
      sharePct: input.sharePct,
      differences,
    };
  });

  return { types, similar: false, similarNote: null };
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
 * Returns an empty set when the backend has nothing to show.
 */
export function neighborhoodTypesFromTables(
  clusterSizeSummary: MlClusterSizeEntry[],
  dimensionTable: MlTable | undefined,
  cityName?: string
): NeighborhoodTypeSet {
  const entries = clusterSizeSummary.filter((entry) => entry.is_noise !== true);
  if (entries.length === 0) return { types: [], similar: false, similarNote: null };
  const averages = dimensionTable ? clusterDimensionAverages(dimensionTable) : new Map();
  const inputs: NeighborhoodTypeInput[] = entries.map((entry) => ({
    clusterLabel: entry.cluster_label,
    sharePct: typeof entry.fraction === "number" ? entry.fraction * 100 : null,
    averages: averages.get(entry.cluster_label) ?? {},
  }));
  return deriveNeighborhoodTypes(inputs, { cityName });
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
