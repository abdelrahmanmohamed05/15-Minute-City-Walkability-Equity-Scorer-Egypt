# Phase 7.1 — Frontend Architecture & Implementation Plan

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt  
**Baseline Backend Commit:** `00e0406` (Phase 6 & 6.1 audited & passing; 21 backend tests, 33 geospatial tests)  
**Scope:** Strict Read-Only Architecture & Planning Document (no frontend code or dependencies modified)

---

## 1. Current Repository Assessment

### Backend Readiness (`backend/`)
- FastAPI `0.2.0` serves precomputed Phase 2–5 processed outputs through a read-only `DataService` (`backend/app/services/data_loader.py`) and OGC GeoPackage parser (`backend/app/services/gpkg_parser.py`).
- CORS is configured via `CORS_ORIGINS` (`http://localhost:3000` default in `backend/app/core/config.py`).
- Three active pilot areas (`nasr_city`, `heliopolis`, `obour_city`) have full Phase 2–5 outputs; `obour_city_nuca` is configured as `pending_boundary` and returns HTTP `409 AREA_PENDING`.
- **No scenario/what-if backend endpoint exists yet** (`Simulator` remains a planned future module).

### Existing Frontend Skeleton (`frontend/`)
- **Framework**: Next.js `^15.5.0`, React `^19.1.0`, React DOM `^19.1.0`, TypeScript `^5.8.0`, Tailwind CSS `^4.1.0` (`@tailwindcss/postcss`).
- **Existing App Router Pages**: `/`, `/dashboard`, `/city-explorer`, `/accessibility`, `/equity`, `/simulator`, `/reports` (currently placeholder views rendered via `components/layout/ModulePage.tsx` and `SiteHeader.tsx`).
- **Existing Modules**:
  - `frontend/config/env.ts`: reads `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`).
  - `frontend/config/modules.ts`: defines route metadata for the 6 modules.
  - `frontend/services/api.ts`: contains `apiUrl()` and `getHealth()` calling `GET /health`.
  - `frontend/types/index.ts`: defines `HealthResponse` (`status`, `service`, `version`, `environment`) and `ModuleDefinition`.
  - Empty `.gitkeep` placeholders in `frontend/features/`, `frontend/hooks/`, and `frontend/public/`.

---

## 2. Recommended Technology Stack

| Layer | Choice | Reasoning |
| --- | --- | --- |
| **Framework & Language** | Next.js `15.5` (App Router) + React `19` + TypeScript `5.8` | Already installed in `frontend/package.json`; enables clean route separation (`/dashboard`, `/city-explorer`, `/accessibility`, `/equity`, `/reports`) and strict API contract typing. |
| **Styling & UI Primitives** | Tailwind CSS `v4` + **shadcn/ui** | Tailwind v4 is already configured; shadcn/ui provides accessible, zero-runtime-lock-in components (Select, Tabs, Card, Badge, Alert, Tooltip, Table) tailored for analytical dashboards. |
| **Server-State & Caching** | **TanStack Query (`@tanstack/react-query`)** | Precomputed Phase 2–5 responses are immutable per session. React Query provides automatic caching, request deduplication across widgets, `AbortSignal` cancellation on area switch, and clean loading/error states. |
| **Interactive Web Mapping** | **MapLibre GL JS (`maplibre-gl`)** | Measured `isochrones` GeoJSON payloads reach **23.7–34.0 MB** (420–750 complex polygons) and point layers reach **1,785 features**. WebGL vector rendering handles this smoothly without SVG/DOM lag (unlike Leaflet's default SVG renderer), supports `fitBounds`, data-driven styling, and crisp layer toggling. |
| **Data Visualization** | **Recharts** | Declarative React charting for 5/10/15-min cumulative accessibility bars, 4-dimension walkability radar/bar breakdowns, and cross-city comparison charts. *(Note: verify React 19 peer dependency compatibility during Phase 7.2 install.)* |

---

## 3. Proposed Folder Structure

Building directly on the existing `frontend/` layout:

```text
frontend/
├── app/
│   ├── layout.tsx                   # Root layout + QueryProvider + SiteHeader
│   ├── page.tsx                     # Landing summary / redirect to /dashboard
│   ├── dashboard/page.tsx           # Executive overview + area comparison + warnings
│   ├── city-explorer/page.tsx       # Full-height MapLibre explorer + layer/POI controls
│   ├── accessibility/page.tsx       # 5/10/15-min & category reachability + snapping stats
│   ├── equity/page.tsx              # Population allocation, Gini, Theil T, underserved scenarios
│   ├── reports/page.tsx             # Methodology caveats, data sources, JSON/summary export
│   └── simulator/page.tsx           # Explicit "Planned (Future Phase)" placeholder
├── components/
│   ├── layout/                      # SiteHeader, AreaSelector, DataQualityBanner, QueryProvider
│   ├── ui/                          # shadcn/ui primitives (card, badge, select, alert, skeleton...)
│   ├── charts/                      # CumulativeAccessChart, DimensionBreakdownChart, EquityComparisonChart
│   └── map/                         # WalkabilityMap (dynamic ssr:false), LayerControlPanel, MapLegend
├── features/
│   ├── areas/                       # Area-level composite views & comparison table
│   └── layers/                      # Layer metadata, style specs, & color ramp definitions
├── hooks/
│   ├── useAreas.ts                  # useHealth, useAreas, useAreaOverview
│   ├── useAreaAnalytics.ts          # useWalkability, useAccessibility, useEquity
│   └── useSpatialLayer.ts           # Lazy GeoJSON fetching with AbortSignal & cache keys
├── services/
│   └── api.ts                       # Typed fetch client + ApiError parsing backend ErrorResponse
├── types/
│   ├── index.ts                     # Re-exports
│   ├── api.ts                       # Exact TypeScript mirrors of Pydantic schemas
│   └── geojson.ts                   # GeoJSON FeatureCollection & layer property types
└── config/
    ├── env.ts                       # NEXT_PUBLIC_API_URL
    └── modules.ts                   # Navigation modules
```

---

## 4. Complete API Integration Contract

**Base URL:** `env.apiUrl` (default `http://localhost:8000`).  
**Pagination:** **Not supported** on any endpoint (all responses return complete area summaries or full `FeatureCollection` layers).  
**Standard Error Payload (`ErrorResponse`)**: `{ error_code: string, message: string, detail: string | null }` returned on `404` (`AREA_NOT_FOUND`, `LAYER_NOT_FOUND`), `409` (`AREA_PENDING`), `503` (`DATASET_MISSING`), and `500` (`INTERNAL_ERROR`).

| Method | URL | Params | Response Schema & Key Fields | Frontend Usage |
| --- | --- | --- | --- | --- |
| `GET` | `/health` & `/api/v1/health` | — | `HealthResponse`: `status`, `service`, `version`, `environment`, `datasets_accessible`, `active_areas_ready[]`, `missing_datasets[]` | Top-bar API readiness indicator & degraded-state banner |
| `GET` | `/api/v1/areas` | — | `AreaListResponse`: `count`, `areas: AreaSummary[]` (`area_id`, `name`, `arabic_name`, `governorate`, `admin_definition`, `source_pcodes`, `boundary_status`, `is_active`, `area_sqkm`, `data_availability`) | Global study area selector; disables/badges `obour_city_nuca` (`is_active: false`) |
| `GET` | `/api/v1/areas/{area_id}/overview` | `area_id` | `AreaOverviewResponse`: `area`, `walkability` summary, `accessibility` summary, `population` summary, `equity` summary, `available_layers[]`, `warnings[]` | Primary `/dashboard` payload + cross-city comparison |
| `GET` | `/api/v1/areas/{area_id}/walkability` | `area_id` | `WalkabilityResponse`: `total_origins`, `complete_score_origins`, `incomplete_score_origins`, `score_completeness_pct`, `mean_walkability_score`, `median_walkability_score`, `std_walkability_score`, `min/max`, `dimension_averages`, `classification_distribution`, `dimension_weights`, `infrastructure_excluded_from_composite`, `infrastructure_diagnostic`, `warnings[]` | Walkability KPI cards, 4-dimension chart, infrastructure diagnostic caveat |
| `GET` | `/api/v1/areas/{area_id}/accessibility` | `area_id` | `AccessibilityResponse`: `walking_speed_kmh`, `thresholds_min`, `total_origins`, `valid_origins`, `origins_with_no_reachable_services`, `avg_reachable_pois_cumulative` (`5m`, `10m`, `15m`), `by_category`, `sensitivity_excluding_duplicate_candidates`, `poi_snapping_summary`, `warnings[]` | `/accessibility` 5/10/15-min charts, category table, snapping quality |
| `GET` | `/api/v1/areas/{area_id}/equity` | `area_id` | `EquityResponse`: `population_source`, `population_reference_year`, `total_boundary_population`, `valid_allocated_population`, `unassigned_population`, `unassigned_population_pct`, `population_weighted_walkability_score`, `unweighted_origin_walkability_score`, `score_population_coverage_pct`, `population_weighted_accessibility_score`, `population_weighted_reachable_pois`, `population_coverage`, `gini_accessibility_score`, `gini_reachable_pois_15m`, `standard_theil_t`, `theil_positive_access_only`, `zero_access_population`, `zero_access_population_pct`, `low_accessibility_population`, `low_accessibility_population_pct`, `atkinson_eps_0_5`, `atkinson_eps_1_0`, `quantile_gap_accessibility_20pct`, `underserved_scenarios`, `warnings[]` | `/equity` Lorenz/inequality cards, population coverage, underserved breakdown |
| `GET` | `/api/v1/areas/{area_id}/layers` | `area_id` | `SpatialLayerListResponse`: `area_id`, `layers: SpatialLayerMetadata[]` (`layer_name`, `description`, `geometry_type`, `crs`, `feature_count` [populated for `.gpkg`, `null` for `.geojson`], `available`) | Populates map layer switcher & feature counts |
| `GET` | `/api/v1/areas/{area_id}/layers/{layer_name}` | `area_id`, `layer_name` | `EPSG:4326` GeoJSON `FeatureCollection` (`boundary`, `pois`, `origins`, `accessibility`, `isochrones`, `walkability`, `population`, `underserved`) | Lazy-loaded into MapLibre GL JS sources |

---

## 5. Dashboard Component Breakdown

1. **Global Top Bar (`SiteHeader` + `AreaSelector`)**:
   - Lists all 4 areas from `GET /api/v1/areas`.
   - `obour_city_nuca` is clearly labeled **"Pending Boundary"** (`is_active: false`) and cannot be queried for analytics, preventing `409` errors during normal navigation (while gracefully handling direct URL access to `?area=obour_city_nuca` with a clear `409` notice).
2. **Data Quality & Limitation Banner (`DataQualityBanner`)**:
   - Renders `warnings[]` (`severity`: `high` -> red alert, `warning` -> amber, `info` -> slate) directly from the API.
   - Highlights Obour City's `EG1413` Qism scope (`19 POIs, 3/5 categories`), missing OSM sidewalk/surface tags (`infrastructure_excluded_from_composite: true`), and WorldPop 2020 modeled population caveats.
3. **Executive Overview (`/dashboard`)**:
   - **KPI Strip**: Mean/Median Walkability Score (`0–100`), Score Completeness (`complete_score_origins / total_origins`), 15-min Avg Reachable POIs, Population-Weighted Walkability, and Gini Accessibility Score.
   - **Walkability Dimensions & Infrastructure Diagnostic**: 4-bar chart (`accessibility` 40%, `connectivity` 20%, `service_diversity` 20%, `network_density` 20%) + separate Infrastructure Coverage diagnostic card (`sidewalk_observed_pct`, `surface_observed_pct`).
   - **5/10/15-Minute Accessibility Panel**: Cumulative reachable POI chart (`5m`, `10m`, `15m`) + category breakdown (`healthcare`, `education`, `grocery`, `parks_recreation`, `public_transport`) preserving `null` median times as `"No reachable service"`.
   - **Equity & Inequality Panel**: Displays `valid_allocated_population` vs `unassigned_population`, `zero_access_population_pct`, `gini_accessibility_score`, `atkinson_eps_0_5`, and **side-by-side** cards for **`standard_theil_t`** (full population, `0 ln(0) = 0`) and **`theil_positive_access_only`** (conditional `v_i > 0` diagnostic) with explicit explanatory tooltips.
   - **Study-Area Comparison Table**: Fetches `/overview` for active areas (`nasr_city`, `heliopolis`, `obour_city`) to compare scores, completeness, 15m access, Gini, and standard Theil T side by side.

---

## 6. Map Implementation Strategy (`/city-explorer` & Embedded Overview Map)

### Observed Spatial Layer Inventory & Payload Sizes (`EPSG:4326`)

| Layer Name | Geometry | `nasr_city` | `heliopolis` | `obour_city` | Loading Strategy |
| --- | --- | --- | --- | --- | --- |
| `boundary` | Polygon | 1 f / 29.3 KB | 1 f / 19.0 KB | 1 f / 1.4 KB | **Auto-load** on area change; triggers `map.fitBounds()` |
| `walkability` | Point | 1,454 f / 969.6 KB | 147 f / 99.6 KB | 279 f / 177.6 KB | **Default active thematic layer**; `null` scores styled distinctly (muted gray) from `0` |
| `accessibility` | Point | 1,454 f / 1.60 MB | 147 f / 162.6 KB | 279 f / 305.8 KB | **Lazy-load** when selected |
| `population` | Point | 1,454 f / 1.94 MB | 147 f / 197.5 KB | 279 f / 370.4 KB | **Lazy-load** when selected |
| `underserved` | Point | 1,454 f / 706.6 KB | 147 f / 71.3 KB | 279 f / 135.2 KB | **Lazy-load** when selected |
| `origins` | Point | 1,454 f / 392.6 KB | 147 f / 39.3 KB | 279 f / 75.4 KB | **Lazy-load** when toggled |
| `pois` | Point | 1,785 f / 1.03 MB | 253 f / 150.8 KB | 19 f / 11.3 KB | **Lazy-load** + client-side category filter (`healthcare`, `education`, `grocery`, `parks_recreation`, `public_transport`) |
| `isochrones` | Polygon | 750 f / **30.86 MB** | 420 f / **23.71 MB** | 651 f / **34.03 MB** | **Explicit opt-in toggle only** with size warning & progress spinner |

### Map Interaction & Integrity Rules
- Loaded via `next/dynamic(..., { ssr: false })` because MapLibre GL JS requires browser WebGL/DOM APIs.
- **Null vs Zero Styling**: MapLibre expressions (`["==", ["get", "walkability_score"], null]`) must render incomplete/null origins in neutral gray (`#94a3b8`) rather than `0` (red), matching the conservative incomplete-data policy.
- **Area Switching**: Clears active non-boundary GeoJSON sources or replaces data atomically via `source.setData()`, aborts in-flight fetches (`AbortController`), and re-fits bounds to the new `boundary`.
- **Dynamic Legend**: Updates automatically based on the active thematic layer (`walkability_score` 0–100 bands, `reachable_15m` counts, `allocated_pop`, `underserved` flags, or POI categories).

---

## 7. Data-Flow Architecture

1. `services/api.ts` wraps `fetch()` with base URL `env.apiUrl`, parses `ErrorResponse` JSON into a typed `ApiError(status, errorCode, message, detail)`, and passes `AbortSignal`.
2. `QueryProvider` configures React Query with `staleTime: Infinity` (precomputed datasets) and `retry: false` on `404`/`409` errors.
3. URL query state (`?area=nasr_city`) or a shared React context synchronizes the selected `area_id` across `/dashboard`, `/city-explorer`, `/accessibility`, and `/equity`.
4. Components render explicit **Loading** (`Skeleton`), **Pending (`409`)**, **Dataset Unavailable (`503`)**, and **Empty/Null** (`"N/A"` / `"No reachable service"`) states without ever substituting `0` or mock numbers.

---

## 8. Performance Considerations

- **Never preload all 8 layers**: Eagerly fetching all layers for `nasr_city` would transfer ~37 MB per area switch. Only `boundary` (~29 KB) + one active thematic layer (~1 MB) should load by default.
- **Isochrones Guardrail**: `isochrones` (`23.7–34.0 MB`) must be opt-in, cached per `area_id` once fetched, and optionally filtered by `threshold_min` (`5`, `10`, `15`) on the MapLibre layer expression (`["==", ["get", "threshold_min"], 15]`).
- **WebGL Rendering**: Using MapLibre GL JS avoids creating thousands of DOM `<path>`/`<circle>` elements.

---

## 9. Implementation Sequence (Phase 7.2 Onward)

- **Phase 7.2 — Core Client, State, & Executive Dashboard**: Install `lucide-react`, `@tanstack/react-query`, `recharts`, `maplibre-gl`, and shadcn/ui primitives; implement `types/api.ts`, `services/api.ts`, `hooks/`, `AreaSelector`, `DataQualityBanner`, and `/dashboard` (including cross-area comparison).
- **Phase 7.3 — Interactive Map & Layer Controls**: Build `WalkabilityMap` (MapLibre GL JS), `LayerControlPanel`, `MapLegend`, POI category filters, and lazy-loaded `isochrones` toggle on `/city-explorer`.
- **Phase 7.4 — Specialized Analytics & Reports Pages**: Implement `/accessibility`, `/equity` (Gini, `standard_theil_t` vs `theil_positive_access_only`, Atkinson, quantile gaps, underserved scenarios), and `/reports` (downloadable summary JSON + methodology caveats). Keep `/simulator` clearly marked as planned until a backend scenario endpoint is built.
- **Phase 7.5 — Verification & Polish**: Add TypeScript typecheck (`tsc --noEmit`), component/API-mocking tests, responsive layout checks, and `next build` verification.

---

## 10. Risks and Unresolved Decisions

| Risk / Decision | Impact | Mitigation |
| --- | --- | --- |
| **`isochrones` 23.7–34.0 MB GeoJSON payloads** | Slow initial transfer on slow connections | Opt-in toggle, gzip compression on backend/proxy if deployed, and future vector-tile or simplified-geometry option |
| **React 19 peer dependency compatibility** | `recharts` or older UI libs may warn on `react@^19.1.0` | Verify clean install/build in Phase 7.2 before committing to a charting library |
| **Basemap tile dependency** | Offline/restricted environments may block external vector/raster tiles | Configure a clean fallback (e.g., OSM raster tiles or blank light canvas with boundary + network/origin overlays) via env/config |
| **`/simulator` route has no backend endpoint** | Users clicking Simulator expect interactivity | Keep `/simulator` explicitly labeled as **Planned (Future Phase)** with no fabricated simulation outputs |
