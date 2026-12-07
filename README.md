# 15-Minute City Walkability & Equity Scorer – Egypt

An open urban-analytics project for measuring walking access to everyday needs in Egyptian cities, and for asking whether that access is distributed fairly.

**Current status: Phase 4 implemented (Walkability Scoring).**

| Phase | Scope | Status |
| --- | --- | --- |
| Phase 1 | Repository skeleton, FastAPI/Next.js/PostGIS/Docker setup | **Completed** |
| Phase 2 | Geospatial data collection, validation, physical road metrics & EDA (`nasr_city`, `heliopolis`, `obour_city`) | **Completed** |
| Phase 3 | Pedestrian network filtering, travel-time weighting, POI snapping, 250 m origins, 5/10/15-min Dijkstra accessibility & isochrones | **Completed** |
| Phase 4 | Origin-level & area-level composite Walkability Scoring, data quality/confidence & weight sensitivity analysis | **Implemented** |
| Phase 5 | Population-weighted spatial equity analysis | **Not Started** |
| Phase 6 | PostGIS persistence, versioned API routes & interactive frontend pages | **Planned** |
| Phase 7 | What-if facility & network scenario simulator | **Planned** |

## Overview

A 15-minute city is a place where people can reach daily destinations — schools, healthcare, food, parks, and transit — with a short walk. This repository currently implements the full geospatial pipeline from raw OSM & boundary ingestion (Phase 2) through pedestrian network routing & isochrones (Phase 3) to origin-level composite Walkability Scoring (Phase 4) across three Egyptian pilot areas (`nasr_city`, `heliopolis`, `obour_city`, with `obour_city_nuca` held as `pending_boundary`). Population-based equity analysis (Phase 5), API/frontend integration (Phase 6), and scenario simulation (Phase 7) are not yet implemented.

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
- **Not yet implemented (planned for Phases 5–7)**:
  - Population ingestion and spatial equity analysis (Phase 5).
  - PostGIS persistence, versioned API endpoints, background Celery jobs, and interactive frontend pages (Phase 6).
  - What-if scenario simulator for new facilities or network changes (Phase 7).

## Technology stack

| Area | Choice |
| --- | --- |
| API | Python 3.11+, FastAPI, Pydantic, Uvicorn |
| Data access | SQLAlchemy, Alembic, PostgreSQL with PostGIS |
| Jobs | Redis, Celery |
| Interface | Next.js, React, TypeScript, Tailwind CSS |
| Spatial analysis (Phases 2–4 implemented) | GeoPandas, Shapely, OSMnx, NetworkX, Pandas, NumPy, SciPy, PyYAML, Matplotlib, Seaborn |
| Packaging | Docker Compose |

The API image uses Python 3.12. Local development can use any Python 3.11 or newer.

## Data sources

- **OpenStreetMap**: Streets, paths, and essential POIs (`© OpenStreetMap contributors`, ODbL 1.0).
- **Administrative boundaries**: `geoBoundaries` EGY ADM2 (`CC BY 4.0`) cross-referenced with HDX/OCHA COD-AB (`CC BY-IGO`).
- **Population (Phase 5, pending)**: CAPMAS census products and/or gridded datasets (WorldPop `CC BY 4.0`, GHS-POP `CC BY 4.0`) — not yet ingested.

Raw extracts belong under `data/raw` and are gitignored. See [data/README.md](data/README.md) and [docs/data_sources/phase2_data_sources.md](docs/data_sources/phase2_data_sources.md).

## Analysis methodology (Phases 2–4 implemented)

1. Collect OpenStreetMap extracts and verified ADM2 boundaries for each pilot area, storing raw extracts outside Git (Phase 2).
2. Filter pedestrian-eligible edges, apply travel-time weights, snap POIs via virtual edge-splitting, and generate `250 m` grid origins (Phase 3).
3. Compute 5-, 10-, and 15-minute shortest-path accessibility and network-derived walking isochrones (Phase 3; see [docs/phase3_methodology.md](docs/phase3_methodology.md)).
4. Combine Accessibility, Street Connectivity, Service Diversity, and Network Density into a `0–100` Walkability Score with data-quality and weight-sensitivity reporting (Phase 4; see [docs/phase4_methodology.md](docs/phase4_methodology.md)).
5. *Planned (Phase 5+)*: Join scores to population layers for spatial equity analysis, persist to PostGIS, and test facility/network scenarios.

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
├── geospatial/       spatial pipelines (Phases 2–4 implemented; Phase 5+ planned)
│   ├── config/       study_areas.yaml, osm_tags.yaml, accessibility.yaml, walkability.yaml
│   ├── data_collection/  boundary verification & OSM collector
│   ├── preprocessing/    geometry/tag validation & physical road metrics
│   ├── network_analysis/ pedestrian access filter, validator & travel-time weights
│   ├── accessibility/    POI snapping, 250 m origins & Dijkstra accessibility
│   ├── isochrones/       network-corridor walking isochrones
│   ├── scoring/          normalization, 4 dimensions, composite, quality & sensitivity
│   └── visualization/    EDA & Phase 3/4 reporting
├── notebooks/        exploratory notebook folders
├── docs/             phase3_methodology.md, phase4_methodology.md, data_sources/, limitations/
├── scripts/          run_phase2_pipeline.py, run_phase3_pipeline.py, run_phase4_pipeline.py
├── tests/            test_phase2_pipeline.py, test_phase3_pipeline.py, test_phase4_pipeline.py
├── docker-compose.yml
├── .env.example
└── README.md
```

`frontend/Dockerfile` is included so Compose can build the interface. It is part of the container setup rather than application logic.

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

Open `http://localhost:3000`. The pages are placeholders. The npm scripts invoke the Next.js CLI through Node, so `npm run dev` and `npm run build` still work when the folder path contains `&`.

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
5. **Equity (Phase 5 — Not Started).** Join scores to population groups and describe gaps.
6. **Product surface (Phase 6 — Planned).** Persist results, expose them through versioned API routes, and replace the placeholder pages.
7. **Scenarios (Phase 7 — Planned).** Test simple changes to facilities or the network.

## Data limitations and considerations

- OpenStreetMap coverage in Egypt is uneven. Sidewalks, crossings, and destinations in informal areas are often missing, so a network built from it can overstate or understate walk access.
- Population figures may be too coarse to represent a neighborhood, and census geography may not match how residents name places.
- A single walking speed does not describe children, older adults, heat, or street quality.
- Boundary files from different publishers do not always agree.
- This project is not an official government dataset and does not certify that a neighborhood is a 15-minute city.

## Acknowledgments

The later analysis will depend on OpenStreetMap contributors, on public statistical agencies including CAPMAS where their data is used, and on the maintainers of PostGIS, FastAPI, Next.js, OSMnx, GeoPandas, and the other libraries listed above. Those libraries are dependencies of this project; they are not project sponsors.

## License & Data Attribution

- **Source Code**: Released under the MIT License. See [LICENSE](LICENSE).
- **OpenStreetMap Data**: `© OpenStreetMap contributors`, licensed under the [Open Database License (ODbL 1.0)](https://opendatacommons.org/licenses/odbl/1-0/). Not covered by the MIT License.
- **Administrative Boundaries**: `geoBoundaries` (`CC BY 4.0`) and HDX/OCHA COD-AB (`CC BY-IGO`).
- **External Population Datasets (Phase 5, pending)**: Subject to their respective source licenses (e.g., CAPMAS terms of use; WorldPop and GHS-POP under `CC BY 4.0`). See [docs/data_sources/phase2_data_sources.md](docs/data_sources/phase2_data_sources.md).
