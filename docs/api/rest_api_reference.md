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
| `POST` | `/api/v1/areas/{area_id}/simulate` | In-memory what-if: before/after access estimate for 1–5 hypothetical services; nothing is stored |
| `GET` | `/api/v1/assistant/status` | Whether the optional city assistant is configured (`enabled`) |
| `POST` | `/api/v1/assistant/chat` | One answer about the served data, with a grounding check on every number (`503` when disabled) |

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

### `POST /api/v1/areas/{area_id}/simulate`

Estimates how access would change if 1–5 services were added. Valid categories are `healthcare`, `education`, `grocery`, `parks_recreation` and `public_transport`; each `lat`/`lon` must be finite and inside the area boundary. Requests with an unknown area, more than five facilities, an invalid category, extra fields or an outside-boundary point return `422`.

Rejections carry a stable `error_code` so the interface can show its own plain-language message instead of a generic failure:

| `error_code` | Meaning |
| --- | --- |
| `NO_FACILITIES` | The `facilities` list was empty. |
| `TOO_MANY_FACILITIES` | More than five facilities were sent. |
| `UNKNOWN_CATEGORY` | A `category` outside the five supported keys. |
| `INVALID_COORDINATES` | A `lat`/`lon` that is not a finite number. |
| `OUTSIDE_CITY` | A place outside the study-area boundary. |
| `INVALID_REQUEST` | Any other schema failure (wrong type, missing field, extra field); `detail` names the offending field. |
| `SIMULATION_DATA_UNAVAILABLE` | The served accessibility layers or config needed for the estimate are missing. |

```json
{
  "facilities": [
    { "category": "healthcare", "lat": 30.21, "lon": 31.46 }
  ]
}
```

Key response fields:

- `within_5_min`, `within_10_min`, `within_15_min`, `no_service_15_min`, `limited_access`: each `{ "before": {"residents", "pct"}, "after": {"residents", "pct"} }`, aggregated with the same allocated population the equity figures use.
- `by_category`: residents within 15 minutes before/after for each affected category, with `additional_residents` and a `hypothetical` flag.
- `affected_categories`, `hypothetical_categories`: categories whose access changed, and categories that had **no mapped services** in the area before the simulation (e.g. `public_transport` in `obour_city`), so the UI can present the result as a what-if.
- `beneficiaries`: GeoJSON `FeatureCollection` of origins whose access improved (`origin_id`, `residents`, `minutes_saved`, `minutes_before`, `minutes_after`, `category`), capped at 500 features.
- `method`: a plain note stating this is a straight-line-with-detour estimate, not a network route, plus any calibration warning for the area.
- `metadata`: detour factors and sample counts, per-category calibration error, valid/improved origin counts and the population base. Detour factors are diagnostic only and are not shown in the interface.

No value is fabricated: if the required accessibility layers or config are missing, the endpoint returns `422` instead of estimating. Method, assumptions and measured calibration error per area/category are in [`docs/simulator_method.md`](../simulator_method.md).

### `GET /api/v1/assistant/status`

```json
{ "enabled": true }
```

The assistant is optional. `enabled` is `true` only when `ASSISTANT_ENABLED=true` and a primary provider is configured (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`) in the repository-root `.env`. When it is `false`, the interface hides the chat panel and every other endpoint behaves exactly as before.

### `POST /api/v1/assistant/chat`

```json
{
  "area_id": "obour_city",
  "messages": [
    { "role": "user", "content": "How easy is it to buy food here?" }
  ]
}
```

```json
{ "answer": "Most homes can reach food shops within 15 minutes; about 66% of residents are within that walk." }
```

- `area_id` is optional; `messages` accepts only `user` and `assistant` roles, at most **10** messages, and at most **600** characters per user message. Any other role or field is rejected with `422`.
- The answer is produced through six read-only tools that wrap the existing services (city summary, access by category, fairness overview, neighbourhood groupings, a two-to-four city comparison and the what-if simulator) and can call no other data source.
- Every number in the answer is checked against the numbers those tools returned for that request (Western and Arabic-Indic digits, separators included, rounding and formatting tolerated). The 5/10/15-minute thresholds and list numbering are exempt. An ungrounded answer is retried once with a correction and then replaced by `I can't answer that reliably from the available data.`
- The response never names the provider, the model or the key, and never includes a stack trace. If every configured provider is rate-limited or unreachable the answer is `The assistant is busy, please try again in a minute`.
- Requests are limited per IP address (`ASSISTANT_RATE_LIMIT_PER_MIN`/`ASSISTANT_RATE_LIMIT_PER_DAY`, defaults `10`/`100`) and identical questions for the same area are cached briefly.

---

## 5. Error Responses

All errors use `ErrorResponse` (`error_code`, `message`, `detail`) and never expose internal filesystem paths or stack traces:

- **`404 AREA_NOT_FOUND`**: Unknown `area_id` (e.g., `/api/v1/areas/unknown_city/overview`).
- **`409 AREA_PENDING`**: Study area is `pending_boundary` (e.g., `/api/v1/areas/obour_city_nuca/overview`).
- **`404 LAYER_NOT_FOUND`**: Unknown or invalid `layer_name` (e.g., `/api/v1/areas/nasr_city/layers/invalid`).
- **`422`**: Request validation failure, including simulator requests with an invalid category, more than five facilities, unknown fields, or coordinates outside the area boundary. Simulator rejections use the stable codes listed under `POST /api/v1/areas/{area_id}/simulate`.
- **`503 DATASET_MISSING`**: Required processed output file is missing or unreadable on disk.

Assistant errors are plain-language and never echo message content:

| Status | `error_code` | Meaning |
| --- | --- | --- |
| `422` | `EMPTY_MESSAGE` | The last user message is blank. |
| `422` | `MESSAGE_TOO_LONG` | A user message exceeds 600 characters. |
| `422` | `INVALID_REQUEST` | Any other schema failure, including a `system` or `tool` role. |
| `429` | `ASSISTANT_RATE_LIMITED` | The per-IP minute or daily allowance is used up. |
| `503` | `ASSISTANT_DISABLED` | The assistant is not configured on this deployment. |
