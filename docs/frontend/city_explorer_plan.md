# Phase 7.3 — MapLibre Interactive Mapping Implementation Plan

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt  
**Scope:** `/city-explorer` interactive MapLibre GL JS experience + Phase 7.2 minor audit remediations

---

## 1. Verified Spatial Layers & Properties

All 8 layers exposed by `/api/v1/areas/{area_id}/layers` and `/layers/{layer_name}` (`EPSG:4326`):

1. **`boundary`** (`Polygon`): `study_area_id`, `name`, `arabic_name`, `governorate`, `admin_definition`, `source_pcodes`, `area_sqkm` — auto-loaded first to fit viewport bounds.
2. **`walkability`** (`Point`): `origin_id`, `origin_status`, `walkability_score`, `walkability_class` (`Very High`, `High`, `Moderate`, `Low`, `Very Low`, `Incomplete`), `accessibility_score`, `connectivity_score`, `service_diversity_score`, `network_density_score`, `score_completeness`, `data_confidence`.
3. **`accessibility`** (`Point`): `origin_id`, `origin_status`, `reachable_total_5m`, `reachable_total_10m`, `reachable_total_15m`, `nearest_*_time_min`.
4. **`population`** (`Point`): `origin_id`, `origin_status`, `allocated_population`, `walkability_score`, `reachable_total_15m`.
5. **`underserved`** (`Point`): `origin_id`, `origin_status`, `allocated_population`, `reachable_total_15m`, `is_zero_access_15m`, `is_below_3_pois_15m`, `is_low_acc_score`.
6. **`origins`** (`Point`): `origin_id`, `snapped_node_id`, `snap_distance_m`, `method`, `status`.
7. **`pois`** (`Point`): `osm_uid`, `category` (`education`, `grocery`, `healthcare`, `parks_recreation`, `public_transport`), `subcategory`, `name`, `name:en`, `name:ar`, `duplicate_candidate`.
8. **`isochrones`** (`Polygon`, 23.7–34.0 MB): `study_area_id`, `origin_id`, `threshold_min` (`5`, `10`, `15`), `area_sqkm`, `is_multipolygon` — strictly opt-in lazy-loaded.

---

## 2. Architecture & Component Plan

- `frontend/config/env.ts` & `.env.example`: add `NEXT_PUBLIC_MAP_STYLE_URL` (optional; defaults to an inline MapLibre raster style using `https://tile.openstreetmap.org/{z}/{x}/{y}.png` with `© OpenStreetMap contributors` attribution, requiring no API key).
- `frontend/lib/map/layerSpecs.ts`: verified layer definitions, data-driven MapLibre expressions (null-safe), legend entries, and curated feature-inspector property formatters (preserving `null` as `Unavailable`).
- `frontend/hooks/useApiQueries.ts`: add `useAreaLayers(areaId)` and `useSpatialLayer(areaId, layerName, enabled)` using area/layer-scoped query keys and `AbortSignal` forwarding.
- `frontend/components/map/`: `WalkabilityMap.tsx` (client-only `next/dynamic(..., { ssr: false })` MapLibre canvas with zoom, fit-to-area, click inspection, basemap error handling, and clean unmount), `LayerControlPanel.tsx`, `MapLegend.tsx`, `FeatureInspectorPanel.tsx`.
- `frontend/features/city-explorer/CityExplorerClient.tsx` & `frontend/app/city-explorer/page.tsx`: full responsive City Explorer integrated with `useSelectedArea()`.
- **Phase 7.2 Minor Audit Fixes**: inline `Unavailable` badges in `WalkabilityDimensionsChart` and `CumulativeAccessibilityChart`, manual cache refresh button in `SiteHeader`, and `useSelectedArea` reset when navigating Back to a bare URL without `?area=`.
