# Phase 7.3 — MapLibre Interactive Mapping Implementation Report

**Status:** Implemented & Verified (uncommitted working tree)  
**Baseline Backend Commit:** `00e0406`

---

## 1. Executive Summary

Phase 7.3 delivers the interactive MapLibre GL JS spatial explorer at `/city-explorer`, integrated with the Phase 7.2 shared area-selection state, TanStack Query caching, and Phase 6/6.1 EPSG:4326 GeoJSON endpoints, alongside fixes for all three Phase 7.2 minor audit findings.

---

## 2. Implemented Architecture & Files

- **Environment & Basemap Configuration**:
  - `frontend/.env.example`, `frontend/config/env.ts`: Added `NEXT_PUBLIC_MAP_STYLE_URL` (optional; defaults to an inline MapLibre raster style using `https://tile.openstreetmap.org/{z}/{x}/{y}.png` with `© OpenStreetMap contributors` attribution, requiring no API key).
- **Spatial Specifications & Styling**:
  - `frontend/lib/map/layerSpecs.ts`: Verified layer catalog (`boundary`, `walkability`, `accessibility`, `population`, `underserved`, `origins`, `pois`, `isochrones`), `computeGeoJsonBounds()` (handling `Point`, `MultiPoint`, `LineString`, `MultiLineString`, `Polygon`, `MultiPolygon`, `GeometryCollection`), and `formatFeatureProperties()` preserving `null` as `Unavailable`.
  - `frontend/lib/map/paintExpressions.ts`: Data-driven MapLibre expressions (`getThematicCircleColor`, `getPoiCircleColor`, `getIsochroneFillColor`) separating `null` (`#94a3b8`) from `0`.
- **Map & Explorer Components**:
  - `frontend/components/map/WalkabilityMap.tsx`: Client-only MapLibre GL JS component (loaded via `next/dynamic(..., { ssr: false })`) with zoom/navigation controls, attribution control, `Fit to Area` button, basemap error banner separate from backend GeoJSON errors, stale-source clearing on area switches, and `map.remove()` cleanup.
  - `frontend/components/map/LayerControlPanel.tsx`, `MapLegend.tsx`, `FeatureInspectorPanel.tsx`.
  - `frontend/features/city-explorer/CityExplorerClient.tsx`, `frontend/app/city-explorer/page.tsx`.
- **Phase 7.2 Minor Audit Remediations**:
  - `WalkabilityDimensionsChart.tsx` & `CumulativeAccessibilityChart.tsx`: Visible inline `Unavailable` badges for `null` dimensions/bands without requiring hover.
  - `SiteHeader.tsx`: Manual `Refresh` button calling `queryClient.invalidateQueries()` with loading state, plus `/city-explorer` promoted from `Planned` and linked from `DashboardClient.tsx`.
  - `useSelectedArea.tsx`: Resets `fallbackAreaId` to `activeAreas[0]` when navigating Back to a bare URL without `?area=`.

---

## 3. Verification Results

- **TypeScript Typecheck** (`npm run typecheck`): **Passed** (0 errors).
- **Frontend Vitest Suite** (`npm test`): **15 passed** across 3 files (`api-and-query.test.ts` 6/6, `city-explorer.test.tsx` 5/5, `dashboard.test.tsx` 4/4).
- **Next.js Production Build** (`npm run build`): **Passed** (10/10 static routes compiled cleanly).
- **Backend Test Suite**: **21 passed in 2.79s** (unchanged).
- **Geospatial Phase 2–5 Regression Suite**: **33 passed in 7.77s** (unchanged).

---

## 4. Known Limitations & Deferred Work

- **Isochrone GeoJSON size (24–34 MB)**: Mitigated via strict opt-in lazy loading and threshold filtering (`5`/`10`/`15` min); server-side vector tiles or geometry simplification would require a future backend phase.
- **External basemap tiles**: Default OSM raster tiles require internet access; `NEXT_PUBLIC_MAP_STYLE_URL` allows pointing to a self-hosted style, and basemap failures do not block backend GeoJSON overlays.
- **Deferred**: Dedicated `/accessibility`, `/equity`, and `/reports` pages (Phase 7.4) and `/simulator` (future phase with backend scenario support).
