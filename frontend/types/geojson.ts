/** Typed GeoJSON contracts for Phase 6/6.1 EPSG:4326 spatial layer responses. */

export type GeoJsonPosition = [number, number] | [number, number, number];

export type GeoJsonGeometry =
  | { type: "Point"; coordinates: GeoJsonPosition }
  | { type: "MultiPoint"; coordinates: GeoJsonPosition[] }
  | { type: "LineString"; coordinates: GeoJsonPosition[] }
  | { type: "MultiLineString"; coordinates: GeoJsonPosition[][] }
  | { type: "Polygon"; coordinates: GeoJsonPosition[][] }
  | { type: "MultiPolygon"; coordinates: GeoJsonPosition[][][] }
  | { type: "GeometryCollection"; geometries: GeoJsonGeometry[] };

export type GeoJsonFeature<P extends Record<string, unknown> = Record<string, unknown>> = {
  type: "Feature";
  geometry: GeoJsonGeometry | null;
  properties: P;
};

export type GeoJsonFeatureCollection<P extends Record<string, unknown> = Record<string, unknown>> = {
  type: "FeatureCollection";
  crs?: {
    type: string;
    properties: { name: string };
  };
  features: GeoJsonFeature<P>[];
};
