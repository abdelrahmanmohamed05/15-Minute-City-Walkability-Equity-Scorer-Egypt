import type { StyleSpecification } from "maplibre-gl";
import { env } from "@/config/env";
import { formatMetric, formatPopulation } from "@/lib/utils";
import type { GeoJsonFeatureCollection, GeoJsonGeometry, GeoJsonPosition } from "@/types";

export type ThematicLayerName =
  | "walkability"
  | "accessibility"
  | "population"
  | "underserved"
  | "origins"
  | "pois"
  | "isochrones";

export type LayerName = "boundary" | ThematicLayerName;

export type LegendItem = {
  label: string;
  color: string;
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
  { key: "education", label: "Education", color: "#2563eb" },
  { key: "grocery", label: "Grocery & Food", color: "#16a34a" },
  { key: "parks_recreation", label: "Parks & Recreation", color: "#059669" },
  { key: "public_transport", label: "Public Transport", color: "#7c3aed" },
] as const;

export const THEMATIC_LAYER_SPECS: LayerUiSpec[] = [
  {
    layerName: "walkability",
    label: "Walkability Scores",
    shortNote: "Valid 0–100 origin scores; incomplete origins carry no numeric score",
    defaultOpacity: 0.85,
    legend: [
      { label: "Valid score · 80 – 100 (Very High)", color: "#065f46" },
      { label: "Valid score · 60 – 79.9 (High)", color: "#0d9488" },
      { label: "Valid score · 40 – 59.9 (Moderate)", color: "#eab308" },
      { label: "Valid score · 20 – 39.9 (Low)", color: "#f97316" },
      { label: "Valid score · 0 – 19.9 (Very Low)", color: "#dc2626" },
      { label: "Incomplete — no valid score (excluded)", color: "#94a3b8" },
    ],
    legendNote:
      "Only origins with a valid walkability score are coloured on the 0–100 scale. Incomplete origins have no numeric score and are shown in gray; they are excluded from walkability statistics.",
  },
  {
    layerName: "accessibility",
    label: "15-Min Accessibility",
    shortNote: "Cumulative reachable POIs within 15 min at 4.8 km/h",
    defaultOpacity: 0.85,
    legend: [
      { label: ">= 40 POIs", color: "#0f766e" },
      { label: "20 – 39 POIs", color: "#14b8a6" },
      { label: "10 – 19 POIs", color: "#f59e0b" },
      { label: "1 – 9 POIs", color: "#f97316" },
      { label: "0 POIs (Zero Access)", color: "#dc2626" },
      { label: "Unavailable (null)", color: "#94a3b8" },
    ],
  },
  {
    layerName: "population",
    label: "Allocated Population",
    shortNote: "WorldPop 2020 Voronoi-allocated population per origin",
    defaultOpacity: 0.85,
    legend: [
      { label: ">= 1,000 residents", color: "#312e81" },
      { label: "500 – 999 residents", color: "#4338ca" },
      { label: "200 – 499 residents", color: "#6366f1" },
      { label: "1 – 199 residents", color: "#a5b4fc" },
      { label: "0 residents", color: "#e2e8f0" },
      { label: "Unavailable (null)", color: "#94a3b8" },
    ],
  },
  {
    layerName: "underserved",
    label: "Underserved Origins",
    shortNote: "Zero-access (15m), <3 POIs (15m), and low accessibility score flags",
    defaultOpacity: 0.85,
    legend: [
      { label: "Zero 15m Access", color: "#b91c1c" },
      { label: "Low Accessibility Score", color: "#ea580c" },
      { label: "< 3 POIs (15m)", color: "#f59e0b" },
      { label: "Adequate Mapped Access", color: "#0d9488" },
    ],
  },
  {
    layerName: "pois",
    label: "Essential POIs",
    shortNote: "Categorized OSM destinations (filterable by category)",
    defaultOpacity: 0.9,
    legend: POI_CATEGORIES.map((c) => ({ label: c.label, color: c.color })),
  },
  {
    layerName: "origins",
    label: "250m Origin Grid",
    shortNote: "All 250m grid centroids; valid ones are snapped to the pedestrian network",
    defaultOpacity: 0.8,
    legend: [
      { label: "Valid — connected to pedestrian network (snapped)", color: "#0284c7" },
      { label: "Unsnapped — not connected to network (excluded)", color: "#94a3b8" },
    ],
    legendNote:
      "Every 250m grid centroid is shown. Gray (unsnapped) points remain part of the study grid but are excluded from network-based accessibility and walkability calculations.",
  },
  {
    layerName: "isochrones",
    label: "Walking Isochrones (5/10/15m)",
    shortNote: "Large polygon layer (~24–34 MB); opt-in lazy load",
    isHeavyOptIn: true,
    defaultOpacity: 0.28,
    legend: [
      { label: "5-minute network corridor", color: "#0f766e" },
      { label: "10-minute network corridor", color: "#0284c7" },
      { label: "15-minute network corridor", color: "#6366f1" },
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

function fmtStr(val: unknown): string {
  if (val === null || val === undefined || val === "") return "Unavailable";
  return String(val);
}

function fmtNum(val: unknown, decimals = 2, suffix = ""): string {
  if (typeof val !== "number" || !Number.isFinite(val)) return "Unavailable";
  return formatMetric(val, { decimals, suffix });
}

function fmtPop(val: unknown): string {
  if (typeof val !== "number" || !Number.isFinite(val)) return "Unavailable";
  return formatPopulation(val);
}

export function formatFeatureProperties(
  layerName: string,
  props: Record<string, unknown>
): FormattedPropertyRow[] {
  switch (layerName) {
    case "walkability":
      return [
        { label: "Origin ID", value: fmtStr(props.origin_id) },
        { label: "Origin Status", value: fmtStr(props.origin_status) },
        { label: "Walkability Score", value: fmtNum(props.walkability_score, 2, " / 100") },
        { label: "Classification", value: fmtStr(props.walkability_class) },
        { label: "Score Completeness", value: fmtStr(props.score_completeness) },
        { label: "Accessibility Dimension", value: fmtNum(props.accessibility_score, 2) },
        { label: "Connectivity Dimension", value: fmtNum(props.connectivity_score, 2) },
        { label: "Service Diversity Dimension", value: fmtNum(props.service_diversity_score, 2) },
        { label: "Network Density Dimension", value: fmtNum(props.network_density_score, 2) },
        { label: "Data Confidence", value: fmtStr(props.data_confidence) },
      ];
    case "accessibility":
      return [
        { label: "Origin ID", value: fmtStr(props.origin_id) },
        { label: "Origin Status", value: fmtStr(props.origin_status) },
        { label: "Reachable POIs (5m)", value: fmtNum(props.reachable_total_5m, 0) },
        { label: "Reachable POIs (10m)", value: fmtNum(props.reachable_total_10m, 0) },
        { label: "Reachable POIs (15m)", value: fmtNum(props.reachable_total_15m, 0) },
        { label: "Nearest Healthcare (min)", value: fmtNum(props.nearest_healthcare_time_min, 2) },
        { label: "Nearest Education (min)", value: fmtNum(props.nearest_education_time_min, 2) },
        { label: "Nearest Grocery (min)", value: fmtNum(props.nearest_grocery_time_min, 2) },
      ];
    case "population":
      return [
        { label: "Origin ID", value: fmtStr(props.origin_id) },
        { label: "Origin Status", value: fmtStr(props.origin_status) },
        { label: "Allocated Population (2020)", value: fmtPop(props.allocated_population) },
        { label: "Walkability Score", value: fmtNum(props.walkability_score, 2) },
        { label: "Reachable POIs (15m)", value: fmtNum(props.reachable_total_15m, 0) },
      ];
    case "underserved":
      return [
        { label: "Origin ID", value: fmtStr(props.origin_id) },
        { label: "Allocated Population (2020)", value: fmtPop(props.allocated_population) },
        { label: "Reachable POIs (15m)", value: fmtNum(props.reachable_total_15m, 0) },
        { label: "Zero Access (15m)", value: fmtStr(props.is_zero_access_15m) },
        { label: "Below 3 POIs (15m)", value: fmtStr(props.is_below_3_pois_15m) },
        { label: "Low Accessibility Score", value: fmtStr(props.is_low_acc_score) },
      ];
    case "pois":
      return [
        { label: "Name", value: fmtStr(props.name ?? props["name:en"] ?? props["name:ar"]) },
        { label: "Category", value: fmtStr(props.category) },
        { label: "Subcategory", value: fmtStr(props.subcategory) },
        { label: "OSM UID", value: fmtStr(props.osm_uid) },
        { label: "Duplicate Candidate", value: fmtStr(props.duplicate_candidate) },
      ];
    case "origins":
      return [
        { label: "Origin ID", value: fmtStr(props.origin_id) },
        { label: "Status", value: fmtStr(props.status) },
        { label: "Snap Distance (m)", value: fmtNum(props.snap_distance_m, 2, " m") },
        { label: "Method", value: fmtStr(props.method) },
      ];
    case "isochrones":
      return [
        { label: "Origin ID", value: fmtStr(props.origin_id) },
        { label: "Threshold", value: fmtNum(props.threshold_min, 0, " min") },
        { label: "Corridor Area", value: fmtNum(props.area_sqkm, 4, " km²") },
      ];
    default:
      return Object.entries(props)
        .slice(0, 8)
        .map(([k, v]) => ({ label: k, value: fmtStr(v) }));
  }
}
