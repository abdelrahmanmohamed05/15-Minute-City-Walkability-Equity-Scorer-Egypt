import type { CircleLayerSpecification, ExpressionSpecification, FillLayerSpecification } from "maplibre-gl";
import type { ThematicLayerName } from "@/lib/map/layerSpecs";

export function getThematicCircleColor(layerName: ThematicLayerName): ExpressionSpecification {
  switch (layerName) {
    case "walkability":
      return [
        "case",
        ["==", ["get", "walkability_score"], null],
        "#94a3b8",
        [
          "step",
          ["get", "walkability_score"],
          "#dc2626",
          20,
          "#f97316",
          40,
          "#eab308",
          60,
          "#0d9488",
          80,
          "#065f46",
        ],
      ];
    case "accessibility":
      return [
        "case",
        ["==", ["get", "reachable_total_15m"], null],
        "#94a3b8",
        ["==", ["get", "reachable_total_15m"], 0],
        "#dc2626",
        [
          "step",
          ["get", "reachable_total_15m"],
          "#f97316",
          10,
          "#f59e0b",
          20,
          "#14b8a6",
          40,
          "#0f766e",
        ],
      ];
    case "population":
      return [
        "case",
        ["==", ["get", "allocated_population"], null],
        "#94a3b8",
        ["==", ["get", "allocated_population"], 0],
        "#e2e8f0",
        [
          "step",
          ["get", "allocated_population"],
          "#a5b4fc",
          200,
          "#6366f1",
          500,
          "#4338ca",
          1000,
          "#312e81",
        ],
      ];
    case "underserved":
      return [
        "case",
        ["==", ["get", "is_zero_access_15m"], true],
        "#b91c1c",
        ["==", ["get", "is_low_acc_score"], true],
        "#ea580c",
        ["==", ["get", "is_below_3_pois_15m"], true],
        "#f59e0b",
        "#0d9488",
      ];
    case "neighborhood_type":
      // Each neighbourhood type carries its own colour computed in the client.
      return ["coalesce", ["get", "color"], "#94a3b8"] as unknown as ExpressionSpecification;
    case "origins":
      return [
        "case",
        ["==", ["get", "status"], "valid"],
        "#0284c7",
        "#94a3b8",
      ];
    default:
      return ["literal", "#0f766e"] as unknown as ExpressionSpecification;
  }
}

export function getPoiCircleColor(): ExpressionSpecification {
  return [
    "match",
    ["get", "category"],
    "healthcare",
    "#dc2626",
    "education",
    "#2563eb",
    "grocery",
    "#16a34a",
    "parks_recreation",
    "#059669",
    "public_transport",
    "#7c3aed",
    "#475569",
  ];
}

export function getIsochroneFillColor(): ExpressionSpecification {
  return [
    "match",
    ["get", "threshold_min"],
    5,
    "#0f766e",
    10,
    "#0284c7",
    15,
    "#6366f1",
    "#64748b",
  ];
}

export type CirclePaint = NonNullable<CircleLayerSpecification["paint"]>;
export type FillPaint = NonNullable<FillLayerSpecification["paint"]>;
