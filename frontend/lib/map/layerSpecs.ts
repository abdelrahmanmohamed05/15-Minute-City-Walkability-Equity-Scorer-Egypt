import type { StyleSpecification } from "maplibre-gl";
import { env } from "@/config/env";
import { formatCount, formatScore, serviceCategoryLabel, walkabilityGrade } from "@/lib/presentation/labels";
import type { GeoJsonFeatureCollection, GeoJsonGeometry, GeoJsonPosition } from "@/types";

export type ThematicLayerName =
  | "walkability"
  | "accessibility"
  | "population"
  | "underserved"
  | "neighborhood_type"
  | "origins"
  | "pois"
  | "isochrones";

export type LayerName = "boundary" | ThematicLayerName;

export type LegendItem = {
  label: string;
  color: string;
  /** Set for service categories so the legend can flag unmapped categories. */
  categoryKey?: string;
};

export type LayerUiSpec = {
  layerName: ThematicLayerName;
  label: string;
  shortNote: string;
  isHeavyOptIn?: boolean;
  defaultOpacity: number;
  legend: LegendItem[];
  /** Optional plain-language explanation rendered under the legend swatches. */
  legendNote?: string;
};

export const DEFAULT_BASEMAP_STYLE: StyleSpecification = {
  version: 8,
  sources: {
    "osm-raster": {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: "© OpenStreetMap contributors",
    },
  },
  layers: [
    {
      id: "osm-raster-layer",
      type: "raster",
      source: "osm-raster",
      minzoom: 0,
      maxzoom: 19,
    },
  ],
};

export function getMapStyle(): string | StyleSpecification {
  return env.mapStyleUrl ? env.mapStyleUrl : DEFAULT_BASEMAP_STYLE;
}

export const POI_CATEGORIES = [
  { key: "healthcare", label: "Healthcare", color: "#dc2626" },
  { key: "education", label: "Schools", color: "#2563eb" },
  { key: "grocery", label: "Food and groceries", color: "#16a34a" },
  { key: "parks_recreation", label: "Parks and recreation", color: "#059669" },
  { key: "public_transport", label: "Public transport", color: "#7c3aed" },
] as const;

export const THEMATIC_LAYER_SPECS: LayerUiSpec[] = [
  {
    layerName: "walkability",
    label: "Walkability",
    shortNote: "How walkable each part of the city is, out of 100",
    defaultOpacity: 0.85,
    legend: [
      { label: "80 – 100 · Excellent", color: "#065f46" },
      { label: "65 – 79 · Good", color: "#0d9488" },
      { label: "50 – 64 · Fair", color: "#eab308" },
      { label: "35 – 49 · Poor", color: "#f97316" },
      { label: "Below 35 · Very poor", color: "#dc2626" },
      { label: "Not enough data", color: "#94a3b8" },
    ],
    legendNote:
      "Grey areas don't have enough information to give a score, so they are left out of the city averages.",
  },
  {
    layerName: "accessibility",
    label: "Access to daily needs",
    shortNote: "How many everyday places people can reach in a 15-minute walk",
    defaultOpacity: 0.85,
    legend: [
      { label: "40 or more places", color: "#0f766e" },
      { label: "20 – 39 places", color: "#14b8a6" },
      { label: "10 – 19 places", color: "#f59e0b" },
      { label: "1 – 9 places", color: "#f97316" },
      { label: "No places within 15 minutes", color: "#dc2626" },
      { label: "Not available", color: "#94a3b8" },
    ],
  },
  {
    layerName: "population",
    label: "Where people live",
    shortNote: "Estimated number of residents in each part of the city",
    defaultOpacity: 0.85,
    legend: [
      { label: "1,000 or more residents", color: "#312e81" },
      { label: "500 – 999 residents", color: "#4338ca" },
      { label: "200 – 499 residents", color: "#6366f1" },
      { label: "1 – 199 residents", color: "#a5b4fc" },
      { label: "No residents counted", color: "#e2e8f0" },
      { label: "Not available", color: "#94a3b8" },
    ],
  },
  {
    layerName: "underserved",
    label: "Areas with limited access",
    shortNote: "Places with little or no access to everyday services on foot",
    defaultOpacity: 0.85,
    legend: [
      { label: "No services within 15 minutes", color: "#b91c1c" },
      { label: "Limited access", color: "#ea580c" },
      { label: "Fewer than 3 services nearby", color: "#f59e0b" },
      { label: "Good access", color: "#0d9488" },
    ],
  },
  {
    layerName: "neighborhood_type",
    label: "Neighborhood type",
    shortNote: "Groups of areas that share similar walking and access patterns",
    defaultOpacity: 0.85,
    legend: [],
    legendNote:
      "Each colour is a different neighborhood type. Open the Neighborhood types page to see what each type means.",
  },
  {
    layerName: "pois",
    label: "Everyday services",
    shortNote: "Schools, healthcare, food, parks and public transport",
    defaultOpacity: 0.9,
    legend: POI_CATEGORIES.map((c) => ({ label: c.label, color: c.color, categoryKey: c.key })),
  },
  {
    layerName: "origins",
    label: "Grid locations",
    shortNote: "The grid of locations used to measure walking access",
    defaultOpacity: 0.8,
    legend: [
      { label: "Connected to the pedestrian network", color: "#0284c7" },
      { label: "Not connected (excluded)", color: "#94a3b8" },
    ],
  },
  {
    layerName: "isochrones",
    label: "Walking times",
    shortNote: "How far you can walk in 5, 10 and 15 minutes",
    isHeavyOptIn: true,
    defaultOpacity: 0.28,
    legend: [
      { label: "5-minute walk", color: "#0f766e" },
      { label: "10-minute walk", color: "#0284c7" },
      { label: "15-minute walk", color: "#6366f1" },
    ],
  },
];

function collectPositions(geom: GeoJsonGeometry | null, out: GeoJsonPosition[]): void {
  if (!geom) return;
  switch (geom.type) {
    case "Point":
      out.push(geom.coordinates);
      break;
    case "MultiPoint":
    case "LineString":
      out.push(...geom.coordinates);
      break;
    case "MultiLineString":
    case "Polygon":
      for (const ring of geom.coordinates) out.push(...ring);
      break;
    case "MultiPolygon":
      for (const poly of geom.coordinates) {
        for (const ring of poly) out.push(...ring);
      }
      break;
    case "GeometryCollection":
      for (const child of geom.geometries) collectPositions(child, out);
      break;
  }
}

export function computeGeoJsonBounds(
  fc: GeoJsonFeatureCollection | undefined
): [[number, number], [number, number]] | null {
  if (!fc || fc.features.length === 0) return null;
  const pts: GeoJsonPosition[] = [];
  for (const f of fc.features) {
    collectPositions(f.geometry, pts);
  }
  if (pts.length === 0) return null;
  let minLon = Infinity;
  let minLat = Infinity;
  let maxLon = -Infinity;
  let maxLat = -Infinity;
  for (const [lon, lat] of pts) {
    if (!Number.isFinite(lon) || !Number.isFinite(lat)) continue;
    if (lon < minLon) minLon = lon;
    if (lat < minLat) minLat = lat;
    if (lon > maxLon) maxLon = lon;
    if (lat > maxLat) maxLat = lat;
  }
  if (!Number.isFinite(minLon)) return null;
  return [
    [minLon, minLat],
    [maxLon, maxLat],
  ];
}

export type FormattedPropertyRow = {
  label: string;
  value: string;
};

/** Friendly name for whichever layer a clicked point belongs to. */
export function layerDisplayLabel(layerName: string): string | null {
  if (layerName === "boundary") return "City boundary";
  return THEMATIC_LAYER_SPECS.find((s) => s.layerName === layerName)?.label ?? null;
}

function fmtScore(val: unknown): string {
  if (typeof val !== "number" || !Number.isFinite(val)) return "Not available";
  return `${formatScore(val)} out of 100 (${walkabilityGrade(val).label})`;
}

function fmtCount(val: unknown): string {
  if (typeof val !== "number" || !Number.isFinite(val)) return "Not available";
  return formatCount(val);
}

function fmtTime(val: unknown): string {
  if (typeof val !== "number" || !Number.isFinite(val)) return "Not available";
  return `${Math.round(val)} min`;
}

/**
 * Friendly, ID-free rows shown when a visitor clicks a point on the map.
 */
export function formatFeatureProperties(
  layerName: string,
  props: Record<string, unknown>
): FormattedPropertyRow[] {
  switch (layerName) {
    case "walkability":
      return [
        { label: "Walkability", value: fmtScore(props.walkability_score) },
        { label: "Access to services", value: fmtScore(props.accessibility_score) },
        { label: "Street connectivity", value: fmtScore(props.connectivity_score) },
        { label: "Variety of services", value: fmtScore(props.service_diversity_score) },
        { label: "Street density", value: fmtScore(props.network_density_score) },
      ];
    case "accessibility":
      return [
        { label: "Places within 15 minutes", value: fmtCount(props.reachable_total_15m) },
        { label: "Nearest healthcare", value: fmtTime(props.nearest_healthcare_time_min) },
        { label: "Nearest school", value: fmtTime(props.nearest_education_time_min) },
        { label: "Nearest food shop", value: fmtTime(props.nearest_grocery_time_min) },
      ];
    case "population":
      return [
        { label: "Residents", value: fmtCount(props.allocated_population) },
        { label: "Walkability", value: fmtScore(props.walkability_score) },
        { label: "Places within 15 minutes", value: fmtCount(props.reachable_total_15m) },
      ];
    case "underserved":
      return [
        { label: "Residents", value: fmtCount(props.allocated_population) },
        { label: "Places within 15 minutes", value: fmtCount(props.reachable_total_15m) },
        {
          label: "Access",
          value:
            props.is_zero_access_15m === true
              ? "No services within 15 minutes"
              : props.is_low_acc_score === true
                ? "Limited access"
                : "Good access",
        },
      ];
    case "neighborhood_type":
      return [
        { label: "Neighborhood type", value: props.type_name ? String(props.type_name) : "Not available" },
      ];
    case "pois": {
      const name = props.name ?? props["name:en"] ?? props["name:ar"];
      const category = props.category;
      return [
        { label: "Name", value: name ? String(name) : "Not available" },
        {
          label: "Kind of place",
          value: category ? serviceCategoryLabel(String(category)) : "Not available",
        },
      ];
    }
    default:
      return [];
  }
}
