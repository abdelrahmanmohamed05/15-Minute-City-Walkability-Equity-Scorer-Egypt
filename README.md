# 15-Minute City Walkability & Equity Scorer – Egypt

An open urban-analytics project for measuring walking access to everyday needs in Egyptian cities, and for asking whether that access is distributed fairly.

**Current status: Phases 1–7.7 are implemented — including the FastAPI backend plus the complete Phase 7 frontend program (7.1–7.7: frontend implementation, documentation, and QA) — together with the Phase 7.8 Next.js 16 migration merged into main. This covers the executive dashboard, MapLibre City Explorer, Accessibility, Equity, and Reports pages. The Simulator remains planned. Final Integration QA: PASS WITH WARNINGS; the remaining Playwright intermittent timeout warnings still require CI or normal-hardware verification.**

| Phase | Scope | Status |
| --- | --- | --- |
| Phase 1 | Repository skeleton, FastAPI/Next.js/PostGIS/Docker setup | **Completed** |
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
- **Implemented (`backend/` FastAPI API — Phase 6)**:
  - Versioned `/api/v1/health`, `/api/v1/areas`, `/overview`, `/walkability`, `/accessibility`, `/equity`, and `EPSG:4326` `/layers/{layer_name}` GeoJSON endpoints backed by `DataService` (see [docs/phase6_api_documentation.md](docs/phase6_api_documentation.md)).
- **Implemented (`frontend/` — Phases 7.1–7.4)**:
  - Next.js frontend architecture, typed API client, shared area selection and URL state, health indicator, refresh controls, and executive dashboard.
  - MapLibre City Explorer with boundary, walkability, accessibility, population, underserved, origins, POI, and opt-in isochrone layers.
  - Accessibility, Equity, and Reports pages with documented data-quality, methodology, pending-area, and null-value caveats.
- **Planned**:
  - What-if scenario simulator for new facilities or network changes. No scenario outputs are fabricated.

## Technology stack

| Area | Choice |
| --- | --- |
| API | Python 3.11+, FastAPI, Pydantic, Uvicorn |
| Data access | SQLAlchemy, Alembic, PostgreSQL with PostGIS |
| Jobs | Redis, Celery |
| Interface | Next.js, React, TypeScript, Tailwind CSS |
| Spatial analysis (Phases 2–5 implemented) | GeoPandas, Shapely, OSMnx, NetworkX, Rasterio, Pandas, NumPy, SciPy, PyYAML, Matplotlib, Seaborn |
| Packaging | Docker Compose |

The API image uses Python 3.12. Local development can use any Python 3.11 or newer.

## Data sources

- **OpenStreetMap**: Streets, paths, and essential POIs (`© OpenStreetMap contributors`, ODbL 1.0).
- **Administrative boundaries**: `geoBoundaries` EGY ADM2 (`CC BY 4.0`) cross-referenced with HDX/OCHA COD-AB (`CC BY-IGO`).
- **Population (Phase 5, primary)**: WorldPop 2020 Constrained UN-Adjusted (`egy_ppp_2020_UNadj_constrained.tif`, ~100 m, `CC BY 4.0`, modeled estimates — not 2026 CAPMAS census counts). CAPMAS `qism`/`shiyakha` and GHSL GHS-POP cross-source validation remain pending.

Raw extracts belong under `data/raw` and are gitignored. See [data/README.md](data/README.md) and [docs/data_sources/phase2_data_sources.md](docs/data_sources/phase2_data_sources.md).

## Analysis methodology (Phases 2–5 implemented)

1. Collect OpenStreetMap extracts and verified ADM2 boundaries for each pilot area, storing raw extracts outside Git (Phase 2).
2. Filter pedestrian-eligible edges, apply travel-time weights, snap POIs via virtual edge-splitting, and generate `250 m` grid origins (Phase 3).
3. Compute 5-, 10-, and 15-minute shortest-path accessibility and network-derived walking isochrones (Phase 3; see [docs/phase3_methodology.md](docs/phase3_methodology.md)).
4. Combine Accessibility, Street Connectivity, Service Diversity, and Network Density into a `0–100` Walkability Score with data-quality and weight-sensitivity reporting (Phase 4; see [docs/phase4_methodology.md](docs/phase4_methodology.md)).
5. Allocate WorldPop 2020 population via area-weighted Voronoi catchments (preserving unassigned population) and compute population-weighted accessibility, Gini, standard Theil T, Atkinson, Lorenz curves, and underserved scenarios (Phase 5; see [docs/phase5_methodology.md](docs/phase5_methodology.md)).
6. Expose the processed Phase 2–5 results through the read-only FastAPI API and consume them in the Next.js frontend, dashboard, City Explorer, analytical pages, and reports (Phases 6–7.4).
7. *Planned*: Test facility and network scenarios through the future Simulator; no scenario endpoint is implemented yet.

## Architecture

```text
Browser  ->  Next.js frontend  ->  FastAPI  /api/v1
                                 ->  PostgreSQL + PostGIS
                                 ->  Redis + Celery
Geospatial package (future analysis)  ->  processed tables  ->  database
```

The frontend talks only to the HTTP API. Spatial algorithms stay in `geospatial/` so they can be developed and tested without the web application. Celery is configured for later jobs; no tasks are registered.

### Folder structure

```text
├── backend/          FastAPI app, Alembic, API image
│   └── app/
│       ├── api/v1/endpoints/
│       ├── core/     settings and logging
│       ├── db/       engine, session, declarative base
│       ├── models/   schemas, services, repositories
│       ├── tasks/    Celery application
│       ├── middleware/
│       └── utils/
├── frontend/         Next.js App Router interface
│   ├── app/          dashboard, city explorer, accessibility, equity, simulator, reports
│   ├── components/   features, hooks, services, types, lib, config
│   └── public/
├── data/             gitignored raw/processed datasets + generated reports
├── geospatial/       spatial pipelines (Phases 2–5 implemented; Phase 6+ planned)
│   ├── config/       study_areas.yaml, osm_tags.yaml, accessibility.yaml, walkability.yaml, equity.yaml
│   ├── data_collection/  boundary verification & OSM collector
│   ├── preprocessing/    geometry/tag validation & physical road metrics
│   ├── network_analysis/ pedestrian access filter, validator & travel-time weights
│   ├── accessibility/    POI snapping, 250 m origins & Dijkstra accessibility
│   ├── isochrones/       network-corridor walking isochrones
│   ├── scoring/          normalization, 4 dimensions, composite, quality & sensitivity
│   ├── equity/           population validation, Voronoi allocation, inequality & underserved analysis
│   └── visualization/    EDA & Phase 3/4 reporting
├── notebooks/        exploratory notebook folders
├── docs/             phase3_methodology.md, phase4_methodology.md, phase5_methodology.md, data_sources/, limitations/
├── scripts/          run_phase2_pipeline.py, run_phase3_pipeline.py, run_phase4_pipeline.py, run_phase5_pipeline.py
├── tests/            test_phase2_pipeline.py, test_phase3_pipeline.py, test_phase4_pipeline.py, test_phase5_pipeline.py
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

When the API runs on the host machine, point `DATABASE_URL` at `localhost` instead of the Compose hostname `db`. The frontend defaults to `http://localhost:8000`. To override it, copy `frontend/.env.example` to `frontend/.env.local`.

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

Open `http://127.0.0.1:8000/health` and `http://127.0.0.1:8000/docs`. Alembic is initialized and currently has no revisions:

```bash
alembic heads
```

### Interface

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. The implemented routes include `/dashboard`, `/city-explorer`, `/accessibility`, `/equity`, and `/reports`; `/simulator` remains an explicit planned placeholder. The npm scripts invoke the Next.js CLI through Node, so `npm run dev` and `npm run build` still work when the folder path contains `&`.

## Docker

Compose defines PostGIS, Redis, the API, and the Next.js app. Database files persist in the `postgres_data` volume. Redis append-only data persists in `redis_data`.

From the repository root, after copying `.env.example` to `.env`:

```bash
docker compose config
docker compose up --build
```

Default published ports are PostgreSQL `5432`, Redis `6379`, API `8000`, and the interface `3000`. The API waits until Postgres and Redis report healthy. The interface image bakes `NEXT_PUBLIC_API_URL` in at build time; change that variable and rebuild the frontend service if the public API address changes.

The database password in `.env.example` is a placeholder. Replace it before using the stack for anything beyond a local experiment.

## Development roadmap

1. **Skeleton (Phase 1 — Completed).** Repository layout, API health check, placeholder pages, Compose, and Alembic setup.
2. **Data inventory & EDA (Phase 2 — Completed).** Verified boundaries, OSM pedestrian networks & categorized POIs, validation, and EDA for `nasr_city`, `heliopolis`, and `obour_city` (`obour_city_nuca` pending).
3. **Walking network, accessibility & isochrones (Phase 3 — Completed).** Pedestrian access filtering, 4.8 km/h travel-time weights, POI edge-splitting snapping, 250 m origins, 5/10/15-minute Dijkstra accessibility, and network isochrones ([docs/phase3_methodology.md](docs/phase3_methodology.md)).
4. **Walkability scoring (Phase 4 — Implemented).** Four-dimension composite Walkability Score, infrastructure diagnostic, data-quality/confidence reporting, and sensitivity analysis ([docs/phase4_methodology.md](docs/phase4_methodology.md)).
5. **Equity (Phase 5 — Completed with documented limitations).** WorldPop 2020 allocation, population-weighted accessibility, and spatial inequality metrics ([docs/phase5_methodology.md](docs/phase5_methodology.md)).
6. **Product surface (Phase 6 — Implemented).** Expose processed results through versioned API routes and integrate the read-only data service.
7. **Frontend architecture and dashboard (Phase 7.1–7.2 — Implemented).** Build the Next.js client, shared area state, executive dashboard, charts, and API health/refresh controls.
8. **City Explorer (Phase 7.3 — Implemented).** Add MapLibre layers, feature inspection, POI filtering, boundary navigation, and opt-in isochrones.
9. **Analytical pages (Phase 7.4 — Implemented).** Add Accessibility, Equity, and Reports pages with cross-area comparison and print support.
10. **Documentation and pre-commit review (Phase 7.5 — Completed with warnings).** Synchronize project status and preserve known QA limitations.
11. **Scenarios (Simulator — Planned).** Test simple changes to facilities or the network after a backend scenario endpoint exists.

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

- Automated frontend checks passed: TypeScript typecheck, 18 frontend tests, and the production build.
- Backend tests passed: 21 tests; the backend emitted one dependency deprecation warning.
- Real Playwright/browser testing was later performed during the Phase 7.8 Next.js 16 migration; two environment-bound specs timed out only under this sandbox (no console errors) while the rest passed (see [docs/phase7/phase7_8_next16_migration_report.md](docs/phase7/phase7_8_next16_migration_report.md)).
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
- **External Population Datasets (Phase 5, pending)**: Subject to their respective source licenses (e.g., CAPMAS terms of use; WorldPop and GHS-POP under `CC BY 4.0`). See [docs/data_sources/phase2_data_sources.md](docs/data_sources/phase2_data_sources.md).
