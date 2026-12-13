/**
 * Minimal, dependency-free point-in-polygon helpers for the map pages.
 * Coordinates are EPSG:4326 [lon, lat], matching the served GeoJSON.
 */

import type {
  GeoJsonFeatureCollection,
  GeoJsonGeometry,
  GeoJsonPosition,
} from "@/types";

const EPSILON = 1e-9;

function ringContains(ring: GeoJsonPosition[], lon: number, lat: number): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0];
    const yi = ring[i][1];
    const xj = ring[j][0];
    const yj = ring[j][1];
    if (yi > lat !== yj > lat) {
      const xCross = ((xj - xi) * (lat - yi)) / (yj - yi) + xi;
      if (lon < xCross) inside = !inside;
    }
  }
  return inside;
}

function onRing(ring: GeoJsonPosition[], lon: number, lat: number): boolean {
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const x1 = ring[i][0];
    const y1 = ring[i][1];
    const x2 = ring[j][0];
    const y2 = ring[j][1];
    const cross = (x2 - x1) * (lat - y1) - (y2 - y1) * (lon - x1);
    const scale = Math.max(1, Math.abs(x2 - x1) + Math.abs(y2 - y1));
    if (Math.abs(cross) > EPSILON * scale) continue;
    if (
      Math.min(x1, x2) - EPSILON <= lon &&
      lon <= Math.max(x1, x2) + EPSILON &&
      Math.min(y1, y2) - EPSILON <= lat &&
      lat <= Math.max(y1, y2) + EPSILON
    ) {
      return true;
    }
  }
  return false;
}

function polygonContains(rings: GeoJsonPosition[][], lon: number, lat: number): boolean {
  if (rings.length === 0) return false;
  const outer = rings[0];
  if (!ringContains(outer, lon, lat) && !onRing(outer, lon, lat)) return false;
  for (const hole of rings.slice(1)) {
    if (ringContains(hole, lon, lat) && !onRing(hole, lon, lat)) return false;
  }
  return true;
}

export function geometryContains(
  geometry: GeoJsonGeometry | null,
  lon: number,
  lat: number
): boolean {
  if (!geometry) return false;
  switch (geometry.type) {
    case "Polygon":
      return polygonContains(geometry.coordinates, lon, lat);
    case "MultiPolygon":
      return geometry.coordinates.some((polygon) => polygonContains(polygon, lon, lat));
    case "GeometryCollection":
      return geometry.geometries.some((child) => geometryContains(child, lon, lat));
    default:
      return false;
  }
}

export function pointInGeoJson(
  lon: number,
  lat: number,
  collection: GeoJsonFeatureCollection | undefined
): boolean {
  if (!collection) return false;
  return collection.features.some((feature) => geometryContains(feature.geometry, lon, lat));
}
