# Phase 6 — Backend API & Data Integration Documentation

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt  
**API Version:** `0.2.0`  
**Base URL (Local):** `http://127.0.0.1:8000`  
**Versioned Prefix:** `/api/v1`  
**Interactive OpenAPI Docs:** `http://127.0.0.1:8000/docs`

---

## 1. Architecture Overview

The FastAPI backend (`backend/app/`) exposes precomputed Phase 2–5 geospatial outputs stored under `data/processed/` and `geospatial/config/study_areas.yaml` through a centralized, read-only `DataService` (`backend/app/services/data_loader.py`).

- **No pipeline reruns at request time:** All spatial computations remain in `geospatial/` and `scripts/`.
- **Strict EPSG:4326 GeoJSON output:** Point/Polygon `.geojson` files and `.gpkg` layers are served as valid `EPSG:4326` GeoJSON `FeatureCollection` objects. The GeoPackage parser (`backend/app/services/gpkg_parser.py`) parses OGC GeoPackage Binary headers (endianness, envelope indicators `0–4`, empty-geometry flag), 2D and Z/M/ZM WKB (`Point`, `MultiPoint`, `LineString`, `MultiLineString`, `Polygon`, `MultiPolygon`, `GeometryCollection`), preserves SQL NULL and empty geometries as GeoJSON `"geometry": null`, and rejects malformed/unsupported geometries with `503 DATASET_MISSING`.
- **Layer `feature_count` metadata:** `GET /api/v1/areas/{area_id}/layers` populates exact `feature_count` for `.gpkg` layers via `SELECT COUNT(*)`, while `.geojson` layers report `feature_count: null` to avoid loading large polygon GeoJSON files into memory on metadata requests.
- **No internal path or stack trace leakage:** Missing files, unknown areas, pending areas, and invalid layer names map cleanly to structured `ErrorResponse` JSON payloads.
- **Transparent caveats:** Responses include structured `warnings` (`DataQualityWarning`) surfacing infrastructure tag sparsity, Obour City `EG1413` Qism scope (19 mapped POIs), WorldPop 2020 modeled estimates, unassigned boundary population, and the distinction between `standard_theil_t` and `theil_positive_access_only`.

---

## 2. Running Locally

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Running the Phase 6 API test suite:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

---

## 3. Endpoint Reference

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | Root liveness & dataset accessibility check (compatible with frontend health check) |
| `GET` | `/api/v1/health` | Versioned liveness & processed-dataset accessibility check |
| `GET` | `/api/v1/areas` | List all configured Egyptian study areas (`active` and `pending_boundary`) |
| `GET` | `/api/v1/areas/{area_id}/overview` | Unified Phase 3–5 overview, dataset coverage, available layers, sparse categories, and warnings |
| `GET` | `/api/v1/areas/{area_id}/walkability` | Phase 4 composite walkability score, 4 dimensions, completeness, and diagnostics |
| `GET` | `/api/v1/areas/{area_id}/accessibility` | Phase 3 5/10/15-min cumulative counts, category metrics, and POI snapping stats |
| `GET` | `/api/v1/areas/{area_id}/equity` | Phase 5 population-weighted walkability/accessibility, Gini, Theil T, Atkinson, and underserved scenarios |
| `GET` | `/api/v1/areas/{area_id}/layers` | List available spatial layers (`boundary`, `pois`, `origins`, `accessibility`, `isochrones`, `walkability`, `population`, `underserved`) |
| `GET` | `/api/v1/areas/{area_id}/layers/{layer_name}` | Return `EPSG:4326` GeoJSON `FeatureCollection` for the requested layer |

---

## 4. Example Requests & Responses

### `GET /api/v1/health`

```json
{
  "status": "ok",
  "service": "15-Minute City Walkability & Equity Scorer – Egypt",
  "version": "0.2.0",
  "environment": "development",
  "datasets_accessible": true,
  "active_areas_ready": ["nasr_city", "heliopolis", "obour_city"],
  "missing_datasets": []
}
```

### `GET /api/v1/areas`

Returns all 4 configured study areas (`nasr_city`, `heliopolis`, `obour_city`, and `obour_city_nuca` with `boundary_status: "pending_boundary"` and `is_active: false`).

### `GET /api/v1/areas/nasr_city/equity` (Key Fields)

- `population_source`: `"WorldPop 2020 Constrained UN-Adjusted"` (`population_reference_year: 2020`)
- `total_boundary_population`, `valid_allocated_population`, `unassigned_population`, `unassigned_population_pct`
- `population_weighted_walkability_score`, `unweighted_origin_walkability_score`
- `gini_accessibility_score`, `gini_reachable_pois_15m`
- `standard_theil_t`: Standard population-weighted Theil T across all valid observations including zero-access population (`0 * ln(0) = 0`).
- `theil_positive_access_only`: Conditional diagnostic Theil T computed strictly over positive-access observations (`v_i > 0`).
- `zero_access_population`, `zero_access_population_pct`
- `atkinson_eps_0_5`, `atkinson_eps_1_0`
- `quantile_gap_accessibility_20pct`, `underserved_scenarios`, `warnings`

### `GET /api/v1/areas/{area_id}/overview` (Key Fields)

- `area`, `walkability`, `accessibility`, `population`, `equity`, `available_layers`, `warnings`
- `sparse_categories`: service categories with **zero mapped POIs** for the area, derived read-only from the served accessibility summary and the served POI snapping report (e.g. `["public_transport"]` for `obour_city`).
  - No served value is modified: the accessibility figures for a sparse category remain as computed.
  - A category missing from the snapping report counts as zero mapped POIs. If the snapping report itself is unavailable, the list is empty, because missing evidence is never reported as a zero count.

---

## 5. Error Responses

All errors use `ErrorResponse` (`error_code`, `message`, `detail`) and never expose internal filesystem paths or stack traces:

- **`404 AREA_NOT_FOUND`**: Unknown `area_id` (e.g., `/api/v1/areas/unknown_city/overview`).
- **`409 AREA_PENDING`**: Study area is `pending_boundary` (e.g., `/api/v1/areas/obour_city_nuca/overview`).
- **`404 LAYER_NOT_FOUND`**: Unknown or invalid `layer_name` (e.g., `/api/v1/areas/nasr_city/layers/invalid`).
- **`503 DATASET_MISSING`**: Required processed output file is missing or unreadable on disk.
