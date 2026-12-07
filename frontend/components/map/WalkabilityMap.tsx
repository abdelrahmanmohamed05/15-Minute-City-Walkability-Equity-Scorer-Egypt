"use client";

import { Maximize2 } from "lucide-react";
import {
  AttributionControl,
  Map as MapLibreMap,
  NavigationControl,
  setWorkerUrl,
  type ErrorEvent,
  type GeoJSONSource,
  type MapMouseEvent,
  type MapSourceDataEvent,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useCallback, useEffect, useRef, useState } from "react";
import type { SelectedFeatureState } from "@/components/map/FeatureInspectorPanel";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { computeGeoJsonBounds, getMapStyle, type ThematicLayerName } from "@/lib/map/layerSpecs";
import {
  getIsochroneFillColor,
  getPoiCircleColor,
  getThematicCircleColor,
} from "@/lib/map/paintExpressions";
import type { GeoJsonFeatureCollection } from "@/types";

const MAPLIBRE_WORKER_URL = new URL(
  "maplibre-gl/dist/maplibre-gl-worker.mjs",
  import.meta.url
).toString();
setWorkerUrl(MAPLIBRE_WORKER_URL);

const EMPTY_FC: GeoJsonFeatureCollection = { type: "FeatureCollection", features: [] };
const OVERLAY_SOURCES = new Set(["boundary-src", "isochrones-src", "thematic-src", "pois-src"]);

function styleBasemapSourceIds(map: MapLibreMap): string[] {
  const sources = map.getStyle()?.sources ?? {};
  return Object.keys(sources).filter((id) => !OVERLAY_SOURCES.has(id));
}

function basemapSourcesReady(map: MapLibreMap): boolean {
  if (!map.isStyleLoaded()) return false;
  const sourceIds = styleBasemapSourceIds(map);
  if (sourceIds.length === 0) return true;
  return sourceIds.every((id) => {
    try {
      return map.isSourceLoaded(id);
    } catch {
      return false;
    }
  });
}

type Props = {
  areaId: string;
  boundaryData?: GeoJsonFeatureCollection;
  showBoundary: boolean;
  thematicLayer: ThematicLayerName | null;
  thematicData?: GeoJsonFeatureCollection;
  showPois: boolean;
  poisData?: GeoJsonFeatureCollection;
  selectedPoiCategories: string[];
  showIsochrones: boolean;
  isochronesData?: GeoJsonFeatureCollection;
  isochroneThreshold: 5 | 10 | 15;
  layerOpacity: number;
  onSelectFeature: (feature: SelectedFeatureState | null) => void;
};

export function WalkabilityMap({
  areaId,
  boundaryData,
  showBoundary,
  thematicLayer,
  thematicData,
  showPois,
  poisData,
  selectedPoiCategories,
  showIsochrones,
  isochronesData,
  isochroneThreshold,
  layerOpacity,
  onSelectFeature,
}: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const [basemapError, setBasemapError] = useState<string | null>(null);

  const thematicLayerRef = useRef(thematicLayer);
  thematicLayerRef.current = thematicLayer;
  const onSelectRef = useRef(onSelectFeature);
  onSelectRef.current = onSelectFeature;

  const fitToBoundary = useCallback(() => {
    const map = mapRef.current;
    if (!map || !boundaryData) return;
    const bounds = computeGeoJsonBounds(boundaryData);
    if (bounds) {
      map.fitBounds(bounds, { padding: 36, duration: 500 });
    }
  }, [boundaryData]);

  // Initialize MapLibre instance once on client mount
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new MapLibreMap({
      container: containerRef.current,
      style: getMapStyle(),
      center: [31.33, 30.08],
      zoom: 11,
      attributionControl: false,
    });

    map.addControl(new NavigationControl({ showCompass: true }), "top-right");
    map.addControl(new AttributionControl({ compact: true }), "bottom-right");

    let basemapFailurePending = false;

    const handleBasemapError = (evt: ErrorEvent & { sourceId?: string }) => {
      if (evt.sourceId && OVERLAY_SOURCES.has(evt.sourceId)) {
        return;
      }
      basemapFailurePending = true;
      setBasemapError(evt.error?.message ?? "Basemap tiles or style failed to load.");
    };

    const recoverBasemapIfReady = (evt?: { sourceId?: string }) => {
      if (!basemapFailurePending) return;
      if (evt?.sourceId && OVERLAY_SOURCES.has(evt.sourceId)) return;
      if (!basemapSourcesReady(map)) return;
      basemapFailurePending = false;
      setBasemapError(null);
    };

    const handleSourceData = (evt: MapSourceDataEvent) => {
      recoverBasemapIfReady(evt);
    };
    const handleStyleOrIdle = () => {
      recoverBasemapIfReady();
    };

    const interactiveLayers = ["pois-circles", "thematic-circles", "thematic-fill", "isochrones-fill"];
    const handleMapClick = (e: MapMouseEvent) => {
      const features = map.queryRenderedFeatures(e.point, {
        layers: interactiveLayers.filter((id) => Boolean(map.getLayer(id))),
      });
      if (!features || features.length === 0) {
        onSelectRef.current(null);
        return;
      }
      const top = features[0];
      const lid = top.layer.id;
      let resolvedLayer: string = lid;
      if (lid === "pois-circles") resolvedLayer = "pois";
      else if (lid === "isochrones-fill") resolvedLayer = "isochrones";
      else if (lid.startsWith("thematic-") && thematicLayerRef.current) {
        resolvedLayer = thematicLayerRef.current;
      }
      onSelectRef.current({
        layerName: resolvedLayer,
        properties: (top.properties ?? {}) as Record<string, unknown>,
      });
    };
    const handleMouseEnter = () => {
      map.getCanvas().style.cursor = "pointer";
    };
    const handleMouseLeave = () => {
      map.getCanvas().style.cursor = "";
    };

    map.on("error", handleBasemapError);
    map.on("sourcedata", handleSourceData);
    map.on("styledata", handleStyleOrIdle);
    map.on("idle", handleStyleOrIdle);

    const handleLoad = () => {
      map.addSource("boundary-src", { type: "geojson", data: EMPTY_FC as never });
      map.addSource("isochrones-src", { type: "geojson", data: EMPTY_FC as never });
      map.addSource("thematic-src", { type: "geojson", data: EMPTY_FC as never });
      map.addSource("pois-src", { type: "geojson", data: EMPTY_FC as never });

      map.addLayer({
        id: "isochrones-fill",
        type: "fill",
        source: "isochrones-src",
        paint: {
          "fill-color": getIsochroneFillColor(),
          "fill-opacity": 0.28,
        },
      });

      map.addLayer({
        id: "boundary-fill",
        type: "fill",
        source: "boundary-src",
        paint: {
          "fill-color": "#0f766e",
          "fill-opacity": 0.05,
        },
      });

      map.addLayer({
        id: "boundary-line",
        type: "line",
        source: "boundary-src",
        paint: {
          "line-color": "#0f766e",
          "line-width": 2.5,
        },
      });

      // Support Point/Circle and Polygon/LineString geometries if any thematic layer uses them
      map.addLayer({
        id: "thematic-fill",
        type: "fill",
        source: "thematic-src",
        filter: ["match", ["geometry-type"], ["Polygon", "MultiPolygon"], true, false],
        paint: {
          "fill-color": "#0f766e",
          "fill-opacity": 0.35,
        },
      });

      map.addLayer({
        id: "thematic-line",
        type: "line",
        source: "thematic-src",
        filter: ["match", ["geometry-type"], ["LineString", "MultiLineString"], true, false],
        paint: {
          "line-color": "#0f766e",
          "line-width": 2,
        },
      });

      map.addLayer({
        id: "thematic-circles",
        type: "circle",
        source: "thematic-src",
        filter: ["match", ["geometry-type"], ["Point", "MultiPoint"], true, false],
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, 3.5, 14, 6.5],
          "circle-color": "#0f766e",
          "circle-opacity": 0.85,
          "circle-stroke-width": 1,
          "circle-stroke-color": "#ffffff",
        },
      });

      map.addLayer({
        id: "pois-circles",
        type: "circle",
        source: "pois-src",
        minzoom: 11,
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, 3, 15, 6],
          "circle-color": getPoiCircleColor(),
          "circle-opacity": 0.9,
          "circle-stroke-width": 1,
          "circle-stroke-color": "#ffffff",
        },
      });

      for (const lid of interactiveLayers) {
        map.on("mouseenter", lid, handleMouseEnter);
        map.on("mouseleave", lid, handleMouseLeave);
      }

      setMapReady(true);
    };

    mapRef.current = map;
    map.on("click", handleMapClick);
    map.on("load", handleLoad);
    return () => {
      map.off("click", handleMapClick);
      map.off("load", handleLoad);
      for (const lid of interactiveLayers) {
        map.off("mouseenter", lid, handleMouseEnter);
        map.off("mouseleave", lid, handleMouseLeave);
      }
      map.off("error", handleBasemapError);
      map.off("sourcedata", handleSourceData);
      map.off("styledata", handleStyleOrIdle);
      map.off("idle", handleStyleOrIdle);
      map.remove();
      mapRef.current = null;
      setMapReady(false);
    };
  }, []);

  // Update boundary source visibility without re-fitting viewport on toggle
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const src = map.getSource("boundary-src") as GeoJSONSource | undefined;
    if (!src) return;
    src.setData((showBoundary && boundaryData ? boundaryData : EMPTY_FC) as never);
  }, [boundaryData, showBoundary, mapReady]);

  // Fit viewport only when areaId or boundaryData changes
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !boundaryData) return;
    const bounds = computeGeoJsonBounds(boundaryData);
    if (bounds) {
      map.fitBounds(bounds, { padding: 36, duration: 500 });
    }
  }, [areaId, boundaryData, mapReady]);

  // Update thematic origin layer source & data-driven styling
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const src = map.getSource("thematic-src") as GeoJSONSource | undefined;
    if (!src) return;
    if (!thematicLayer || !thematicData) {
      src.setData(EMPTY_FC as never);
      return;
    }
    src.setData(thematicData as never);
    map.setPaintProperty(
      "thematic-circles",
      "circle-color",
      getThematicCircleColor(thematicLayer) as never
    );
    map.setPaintProperty("thematic-circles", "circle-opacity", layerOpacity);
    map.setPaintProperty("thematic-fill", "fill-opacity", Math.min(layerOpacity, 0.5));
  }, [thematicLayer, thematicData, layerOpacity, mapReady]);

  // Update POIs overlay & category filter
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const src = map.getSource("pois-src") as GeoJSONSource | undefined;
    if (!src) return;
    if (!showPois || !poisData) {
      src.setData(EMPTY_FC as never);
      return;
    }
    src.setData(poisData as never);
    map.setFilter(
      "pois-circles",
      ["in", ["get", "category"], ["literal", selectedPoiCategories]] as never
    );
    map.setPaintProperty("pois-circles", "circle-opacity", layerOpacity);
  }, [showPois, poisData, selectedPoiCategories, layerOpacity, mapReady]);

  // Update opt-in Isochrones overlay & threshold filter
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const src = map.getSource("isochrones-src") as GeoJSONSource | undefined;
    if (!src) return;
    if (!showIsochrones || !isochronesData) {
      src.setData(EMPTY_FC as never);
      return;
    }
    src.setData(isochronesData as never);
    map.setFilter("isochrones-fill", ["==", ["get", "threshold_min"], isochroneThreshold] as never);
    map.setPaintProperty("isochrones-fill", "fill-opacity", Math.min(layerOpacity, 0.4));
  }, [showIsochrones, isochronesData, isochroneThreshold, layerOpacity, mapReady]);

  return (
    <div className="relative h-[520px] w-full overflow-hidden rounded-xl border border-stone-200 bg-stone-100 lg:h-[640px]">
      <div ref={containerRef} className="h-full w-full" aria-label="Interactive study area map" />

      {boundaryData && (
        <button
          type="button"
          onClick={fitToBoundary}
          aria-label="Fit map to study area boundary"
          className="absolute left-3 top-3 z-10 inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white/95 px-2.5 py-1.5 text-xs font-medium text-stone-800 shadow-xs hover:bg-white"
        >
          <Maximize2 className="h-3.5 w-3.5 text-teal-700" />
          Fit to Area
        </button>
      )}

      {basemapError && (
        <div className="absolute bottom-3 left-3 right-14 z-10">
          <Alert variant="warning" className="bg-white/95 py-2">
            <AlertTitle className="text-xs">Basemap Tiles Unavailable</AlertTitle>
            <AlertDescription className="text-[11px]">
              External basemap style/tiles could not be loaded ({basemapError}). Verified backend
              GeoJSON layers remain active.
            </AlertDescription>
          </Alert>
        </div>
      )}
    </div>
  );
}
