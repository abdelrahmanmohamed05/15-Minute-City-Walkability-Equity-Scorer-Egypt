# 15-Minute City Walkability & Equity Scorer – Egypt

An open urban-analytics project for measuring walking access to everyday needs in Egyptian cities, and for asking whether that access is distributed fairly.

**Current status: Phases 1–8.7 are implemented — the geospatial pipeline, a read-only FastAPI backend, the Phase 7 frontend program (7.1–7.7) including the Phase 7.8 Next.js 16 migration, and the Phase 8 exploratory-ML program (8.0–8.7). The public interface is organised around Home, Explore the map, City insights, Compare cities, Neighborhood types, and About the data, plus a downloadable city summary. The API serves precomputed artifacts straight from `data/`: it is read-only and file-backed, with no database, message queue, or job runner. The Simulator remains planned.**

| Phase | Scope | Status |
| --- | --- | --- |
| Phase 1 | Repository skeleton, FastAPI/Next.js/Docker setup | **Completed** |
| Phase 2 | Geospatial data collection, validation, physical road metrics & EDA (`nasr_city`, `heliopolis`, `obour_city`) | **Completed** |
| Phase 3 | Pedestrian network filtering, travel-time weighting, POI snapping, 250 m origins, 5/10/15-min Dijkstra accessibility & isochrones | **Completed** |
| Phase 4 | Origin-level & area-level composite Walkability Scoring, data quality/confidence & weight sensitivity analysis | **Implemented** |
| Phase 5 | WorldPop 2020 allocation, population-weighted accessibility & spatial inequality (Gini, standard Theil T, Atkinson, Lorenz) | **Completed** (with documented limitations) |
| Phase 6 | FastAPI backend & Phase 2–5 processed data integration (`api/v1` endpoints & GeoJSON layers) | **Implemented** |
| Phase 7.1 | Frontend architecture and implementation plan | **Completed** |
| Phase 7.2 | Core frontend client, shared area state, and executive dashboard | **Implemented** |
| Phase 7.3 | MapLibre City Explorer and interactive spatial layers | **Implemented** |
| Phase 7.4 | Accessibility, Equity, and Reports pages | **Implemented** |
| Phase 7.5 | Documentation synchronization and pre-commit review | **Completed with warnings** |
| Phase 8.0–8.3 | ML readiness audit, feature matrix, feature-quality analysis, and spatial-gap validation | **Implemented** |
| Phase 8.4–8.6 | Exploratory clustering, spatial-fold validation, and stability-aware explainability | **Implemented** |
| Phase 8.7 | Supervised-feasibility assessment (target and leakage review) | **Implemented** |
| Simulator | What-if facility and network scenario simulation | **Planned / not implemented** |

## Overview

A 15-minute city is a place where people can reach daily destinations — schools, healthcare, food, parks, and transit — with a short walk. This repository currently implements the full geospatial pipeline from raw OSM & boundary ingestion (Phase 2), pedestrian network routing & isochrones (Phase 3), and origin-level composite Walkability Scoring (Phase 4) through population-based Spatial Equity Analysis (Phase 5) across three Egyptian pilot areas (`nasr_city`, `heliopolis`, `obour_city`, with `obour_city_nuca` held as `pending_boundary`).

Key limitations remain explicit: WorldPop 2020 counts are modeled estimates (not 2026 CAPMAS census counts), CAPMAS/GHSL cross-source validation has not been performed, Obour City analysis covers `EG1413` Qism only (with 19 mapped OSM POIs), and `obour_city_nuca` remains `pending_boundary`. The frontend and analytical pages are implemented, while the Simulator remains planned. Final Integration QA passed automated application checks with warnings because real browser, tile, and print-preview verification was unavailable in the initial QA environment; real browser/Playwright verification was subsequently performed during the Phase 7.8 Next.js 16 migration.

## Objectives

- Represent walking access to essential services for neighborhoods in Egyptian cities.
- Produce walkability scores that can be compared across neighborhoods.
- Compare access across population groups so equity is visible, not only citywide averages.
- Leave room for scenario tests, such as adding a facility or changing the walking network.
- Keep data preparation, analysis, the API, and the interface in separate packages.

## Implemented vs. planned features

- **Implemented (`geospatial/` + `scripts/`)**:
  - Verified administrative boundaries, OSM pedestrian networks, categorized POIs, validation & EDA reports (Phase 2).
  - Pedestrian access filtering, `4.8 km/h` travel-time weights, POI edge-splitting snapping, `250 m` grid origins, 5/10/15-minute Dijkstra accessibility, and network-corridor isochrones (Phase 3).
  - Four-dimension Walkability Scoring (`Accessibility` 40%, `Street Connectivity` 20%, `Service Diversity` 20%, `Network Density` 20%), separate pedestrian infrastructure diagnostic, data-quality/confidence reporting, and 6-scenario sensitivity analysis (Phase 4).
  - WorldPop 2020 Constrained (~100 m) validation, area-weighted Voronoi population allocation (with unassigned population preserved), population-weighted accessibility & coverage, and inequality metrics: Gini, standard population-weighted Theil T, Atkinson ($\epsilon = 0.5$), Lorenz curve, Bottom/Top 20% gaps, and multi-scenario underserved population identification (Phase 5).
- **Implemented (`backend/` FastAPI API — Phase 6 and Phase 8)**:
  - Versioned `/api/v1/health`, `/api/v1/areas`, `/overview`, `/walkability`, `/accessibility`, `/equity`, and `EPSG:4326` `/layers/{layer_name}` GeoJSON endpoints backed by `DataService` (see [docs/api/rest_api_reference.md](docs/api/rest_api_reference.md)).
  - Read-only ML endpoints backed by manifest-validated artifact bundles: `/api/v1/areas/{area_id}/ml/availability|clusters|explainability|validation` (profiles `dimension_level` and `indicator_level`) and the project-level `/api/v1/ml/supervised-feasibility`.
  - The service is file-backed: every response is read from precomputed artifacts under `data/` (JSON summaries, GeoJSON, GeoPackages read through `sqlite3`). There is no database, queue, or migration step.
- **Implemented (`frontend/` — Phases 7.1–7.4 and later presentation work)**:
  - Next.js App Router interface with a shared city selector and URL state: Home, Explore the map, City insights, Compare cities, Neighborhood types, About the data, and a downloadable city summary.
  - MapLibre map with walkability, accessibility, population, underserved, origins, POI, and opt-in isochrone layers joined on `origin_id`.
  - Plain-language guidance throughout: an "About this data" disclosure driven by API warning codes, friendly city names, and neighbourhood-type descriptions derived from the clustering artifacts.
- **Planned**:
  - What-if scenario simulator for new facilities or network changes. No scenario outputs are fabricated.

## Technology stack

| Area | Choice |
| --- | --- |
| API | Python 3.11+, FastAPI, Pydantic, Uvicorn |
| Data access | Read-only artifacts on disk: JSON summaries, GeoJSON, and GeoPackages (read through the standard-library `sqlite3`) |
| Interface | Next.js, React, TypeScript, Tailwind CSS |
| Spatial analysis (Phases 2–5 implemented) | GeoPandas, Shapely, OSMnx, NetworkX, Rasterio, Pandas, NumPy, SciPy, scikit-learn, PyYAML, Matplotlib |
| Packaging | Docker Compose (two services: API and interface) |

The API image uses Python 3.12. Local development can use any Python 3.11 or newer.

## Data sources

- **OpenStreetMap**: Streets, paths, and essential POIs (`© OpenStreetMap contributors`, ODbL 1.0).
- **Administrative boundaries**: `geoBoundaries` EGY ADM2 (`CC BY 4.0`) cross-referenced with HDX/OCHA COD-AB (`CC BY-IGO`).
- **Population (Phase 5, primary)**: WorldPop 2020 Constrained UN-Adjusted (`egy_ppp_2020_UNadj_constrained.tif`, ~100 m, `CC BY 4.0`, modeled estimates — not 2026 CAPMAS census counts). CAPMAS `qism`/`shiyakha` and GHSL GHS-POP cross-source validation remain pending.

Raw extracts belong under `data/raw` and are gitignored. The boundary reference extract and the clipped population rasters ship in `data/external/` and `data/interim/`. See [data/README.md](data/README.md) and [docs/methodology/data_sources.md](docs/methodology/data_sources.md).

The artifacts the web application serves — `data/processed/{boundaries,pois,origins,accessibility,isochrones,walkability,population,equity}` and the ML bundle in `data/processed/ml/{manifests,clusters,validation,explainability,feasibility}` — are the only files kept under `data/processed/` (206 files, ~103 MB) and are tracked in Git, so a fresh clone runs the interface without re-running the pipeline. Pipeline intermediates (`roads/`, `pedestrian_networks/`, `snapped_pois/`, the ML feature matrix, `ml/feature_quality` and `ml/spatial_validation*`) are not kept and come back by re-running the pipeline; raw inputs stay local and gitignored. A per-path breakdown of what the API reads is in [data/README.md](data/README.md).

## Analysis methodology (Phases 2–5 implemented)

1. Collect OpenStreetMap extracts and verified ADM2 boundaries for each pilot area, storing raw extracts outside Git (Phase 2).
2. Filter pedestrian-eligible edges, apply travel-time weights, snap POIs via virtual edge-splitting, and generate `250 m` grid origins (Phase 3).
3. Compute 5-, 10-, and 15-minute shortest-path accessibility and network-derived walking isochrones (Phase 3; see [docs/methodology/accessibility_and_isochrones.md](docs/methodology/accessibility_and_isochrones.md)).
4. Combine Accessibility, Street Connectivity, Service Diversity, and Network Density into a `0–100` Walkability Score with data-quality and weight-sensitivity reporting (Phase 4; see [docs/methodology/walkability_scoring.md](docs/methodology/walkability_scoring.md)).
5. Allocate WorldPop 2020 population via area-weighted Voronoi catchments (preserving unassigned population) and compute population-weighted accessibility, Gini, standard Theil T, Atkinson, Lorenz curves, and underserved scenarios (Phase 5; see [docs/methodology/equity_analysis.md](docs/methodology/equity_analysis.md)).
6. Expose the processed Phase 2–5 results through the read-only FastAPI API and consume them in the Next.js frontend, dashboard, City Explorer, analytical pages, and reports (Phases 6–7.4).
7. *Planned*: Test facility and network scenarios through the future Simulator; no scenario endpoint is implemented yet.

## Architecture

```text
Browser  ->  Next.js frontend  ->  FastAPI  /api/v1  ->  data/ (read-only artifacts on disk)
scripts/ ->  geospatial pipeline  ->  data/processed/**  ->  served as-is by the API
```

The frontend talks only to the HTTP API. The API is read-only and file-backed: each request reads precomputed Phase 3–8 artifacts from `data/`, so there is no database, message queue, or background worker to provision or migrate. Spatial algorithms stay in `geospatial/` so they can be developed and tested without the web application.

### Folder structure

```text
├── backend/          FastAPI app (read-only, file-backed) + API image
│   └── app/
│       ├── api/v1/endpoints/   health, areas, ml
│       ├── core/               settings and logging
│       ├── schemas/            request/response models
│       └── services/           data_loader, gpkg_parser, ML artifact services
├── frontend/         Next.js App Router interface
│   ├── app/          home, city explorer, city insights, compare cities, neighbourhood types, about the data, reports
│   ├── components/   layout, map, charts and UI primitives
│   ├── features/     page-level client components
│   └── hooks/, lib/, services/, types/, config/
├── data/             what the API serves (tracked) + input extracts
│   ├── processed/    per-area layers and ML bundles read by the API
│   ├── external/     geoBoundaries ADM2 extract + ADM workbook (tracked)
│   ├── interim/      population clipped to each boundary (tracked)
│   ├── raw/          OSM, WorldPop and boundary downloads (local only)
│   └── reports/      accessibility/, walkability/, equity/, api/, ml/, eda/, validation/, quality/, cross_area/, logs/, figures/
├── geospatial/       spatial pipelines (Phases 2–5 and 8.0–8.7)
│   ├── config/       study_areas.yaml, osm_tags.yaml, accessibility.yaml, walkability.yaml, equity.yaml
│   ├── data_collection/  boundary verification & OSM collector
│   ├── preprocessing/    geometry/tag validation & physical road metrics
│   ├── network_analysis/ pedestrian access filter, validator & travel-time weights
│   ├── accessibility/    POI snapping, 250 m origins & Dijkstra accessibility
│   ├── isochrones/       network-corridor walking isochrones
│   ├── scoring/          normalization, 4 dimensions, composite, quality & sensitivity
│   ├── equity/           population validation, Voronoi allocation, inequality & underserved analysis
│   ├── clustering/       feature matrix, clustering, validation, explainability & feasibility
│   └── visualization/    EDA & accessibility/walkability reporting
├── docs/             all written documentation, grouped by topic
│   ├── methodology/  Phase 2 data sources and Phase 3–5 methodology
│   ├── limitations/  Phase 2 data limitations
│   ├── api/          Phase 6 API reference
│   ├── frontend/     Phase 7 plans and implementation reports
│   └── ml/           Phase 8 readiness, clustering and feasibility notes
├── scripts/          run_data_preparation, run_accessibility, run_walkability, run_equity, run_feature_matrix, run_feature_quality, run_spatial_validation, run_clustering, run_clustering_validation, run_explainability
├── tests/            pytest suites per pipeline stage and ML analysis
├── docker-compose.yml
├── .env.example
└── README.md
```

`frontend/Dockerfile` is included so Compose can build the implemented interface. It is part of the container setup rather than application logic.

## Installation and setup

Requirements:

- Python 3.11 or newer
- Node.js 20 or newer
- Git

Docker is optional and is covered in the next section.

```bash
git clone https://github.com/abdelrahmanmohamed05/15-Minute-City-Walkability-Equity-Scorer-Egypt.git
cd 15-Minute-City-Walkability-Equity-Scorer-Egypt
```

Copy the example environment file and edit the placeholders. Do not commit `.env`.

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

The backend reads only `PROJECT_NAME`, `ENVIRONMENT`, `LOG_LEVEL`, and `CORS_ORIGINS` from the environment; there are no database or queue credentials to configure. The frontend defaults to `http://localhost:8000`. To override it, copy `frontend/.env.example` to `frontend/.env.local`.

### API

```bash
cd backend
python -m venv .venv
```

Windows:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

macOS or Linux:

```bash
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/health` and `http://127.0.0.1:8000/docs`. The API has no migrations and no database: it reads the processed artifacts under `data/` directly, so a checkout that already contains the Phase 3–5 and Phase 8 outputs needs nothing else.

### Interface

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. The navigation is Home, Explore the map (`/city-explorer`), City insights (`/city-insights`), Compare cities (`/compare-cities`), Neighborhood types (`/neighborhood-types`), and About the data (`/about-the-data`); the downloadable summary lives at `/reports`. The legacy URLs `/dashboard`, `/accessibility`, `/equity`, and `/ml-insights` redirect to their new equivalents, and `/simulator` remains an explicit planned placeholder. The npm scripts invoke the Next.js CLI through Node, so `npm run dev` and `npm run build` still work when the folder path contains `&`.

## Docker

Compose defines two services: the file-backed API and the Next.js interface. There is no database container and no queue container, so nothing needs to be provisioned, seeded, or migrated.

From the repository root, after copying `.env.example` to `.env`:

```bash
docker compose config
docker compose up --build
```

Default published ports are API `8000` and the interface `3000`. The interface waits until the API reports healthy, and both mount their runtime inputs read-only: `./data` and `./geospatial/config` for the API. The interface image bakes `NEXT_PUBLIC_API_URL` in at build time; change that variable and rebuild the frontend service if the public API address changes.

## Development roadmap

1. **Skeleton (Phase 1 — Completed).** Repository layout, API health check, placeholder pages, and Compose setup. The database and Alembic scaffolding added here was removed once the API was confirmed to be file-backed.
2. **Data inventory & EDA (Phase 2 — Completed).** Verified boundaries, OSM pedestrian networks & categorized POIs, validation, and EDA for `nasr_city`, `heliopolis`, and `obour_city` (`obour_city_nuca` pending).
3. **Walking network, accessibility & isochrones (Phase 3 — Completed).** Pedestrian access filtering, 4.8 km/h travel-time weights, POI edge-splitting snapping, 250 m origins, 5/10/15-minute Dijkstra accessibility, and network isochrones ([docs/methodology/accessibility_and_isochrones.md](docs/methodology/accessibility_and_isochrones.md)).
4. **Walkability scoring (Phase 4 — Implemented).** Four-dimension composite Walkability Score, infrastructure diagnostic, data-quality/confidence reporting, and sensitivity analysis ([docs/methodology/walkability_scoring.md](docs/methodology/walkability_scoring.md)).
5. **Equity (Phase 5 — Completed with documented limitations).** WorldPop 2020 allocation, population-weighted accessibility, and spatial inequality metrics ([docs/methodology/equity_analysis.md](docs/methodology/equity_analysis.md)).
6. **Product surface (Phase 6 — Implemented).** Expose processed results through versioned API routes and integrate the read-only data service.
7. **Frontend architecture and dashboard (Phase 7.1–7.2 — Implemented).** Build the Next.js client, shared area state, executive dashboard, charts, and API health/refresh controls.
8. **City Explorer (Phase 7.3 — Implemented).** Add MapLibre layers, feature inspection, POI filtering, boundary navigation, and opt-in isochrones.
9. **Analytical pages (Phase 7.4 — Implemented).** Add Accessibility, Equity, and Reports pages with cross-area comparison and print support.
10. **Documentation and pre-commit review (Phase 7.5 — Completed with warnings).** Synchronize project status and preserve known QA limitations.
11. **Scenarios (Simulator — Planned).** Test simple changes to facilities or the network after a backend scenario endpoint exists.
12. **ML readiness and feature engineering (Phase 8.0–8.3 — Implemented).** Feature matrix, feature-quality analysis, spatial-gap validation, and the consolidated audits under `docs/ml/`.
13. **Clustering, validation, explainability and feasibility (Phase 8.4–8.7 — Implemented).** Exploratory clustering, spatial-fold validation, stability-aware explainability, and the supervised-feasibility assessment, exposed read-only through `/api/v1/areas/{area_id}/ml/*` and `/api/v1/ml/supervised-feasibility`.

## Data limitations and considerations

- OpenStreetMap coverage in Egypt is uneven. Sidewalks, crossings, and destinations in informal areas are often missing, so a network built from it can overstate or understate walk access.
- Population figures may be too coarse to represent a neighborhood, and census geography may not match how residents name places.
- A single walking speed does not describe children, older adults, heat, or street quality.
- Boundary files from different publishers do not always agree.
- Missing OSM tags are not interpreted as confirmed absence; OSM completeness remains a material limitation.
- Phase 5 uses population-weighted indicators with WorldPop 2020 modeled estimates. Population assigned to invalid or unsnapped origins remains `unassigned_population` and is excluded from valid allocated-population denominators.
- Null values represent unavailable or undefined measurements and are not substituted with numerical zero. Standard Theil includes zero-access observations, while positive-access-only Theil is a separate conditional diagnostic. Atkinson epsilon `1.0` remains nullable where the backend defines it as undefined.
- This project is not an official government dataset and does not certify that a neighborhood is a 15-minute city.

## Final Integration QA Status

Final Integration QA verdict: **PASS WITH WARNINGS**.

- Automated frontend checks passed: ESLint, TypeScript typecheck, 19 frontend tests, and the production build.
- Backend tests passed: 28 tests against the file-backed API; the backend emitted one dependency deprecation warning.
- Real Playwright/browser testing was later performed during the Phase 7.8 Next.js 16 migration; two environment-bound specs timed out only under this sandbox (no console errors) while the rest passed (see [docs/frontend/nextjs16_migration.md](docs/frontend/nextjs16_migration.md)).
- External OpenStreetMap tile rendering was not browser-verified.
- Browser print-preview behavior was not visually inspected.
- Geospatial Phase 2–5 regression tests could not run in the original Phase 7.4 QA environment because `geopandas` was unavailable. **Historical limitation — now resolved:** `geopandas` is currently available in the `geospatial/.venv` environment, and the suite runs there (**33 tests passed**, current verification).
- Deployment has not been performed.
- `obour_city_nuca` remains pending because its boundary is not available.

## Acknowledgments

The later analysis will depend on OpenStreetMap contributors, on public statistical agencies including CAPMAS where their data is used, and on the maintainers of PostGIS, FastAPI, Next.js, OSMnx, GeoPandas, and the other libraries listed above. Those libraries are dependencies of this project; they are not project sponsors.

## License & Data Attribution

- **Source Code**: Released under the MIT License. See [LICENSE](LICENSE).
- **OpenStreetMap Data**: `© OpenStreetMap contributors`, licensed under the [Open Database License (ODbL 1.0)](https://opendatacommons.org/licenses/odbl/1-0/). Not covered by the MIT License.
- **Administrative Boundaries**: `geoBoundaries` (`CC BY 4.0`) and HDX/OCHA COD-AB (`CC BY-IGO`).
- **External Population Datasets (Phase 5, pending)**: Subject to their respective source licenses (e.g., CAPMAS terms of use; WorldPop and GHS-POP under `CC BY 4.0`). See [docs/methodology/data_sources.md](docs/methodology/data_sources.md).
