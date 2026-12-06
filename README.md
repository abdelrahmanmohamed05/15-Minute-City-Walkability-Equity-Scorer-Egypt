# 15-Minute City Walkability & Equity Scorer – Egypt

An open urban-analytics project for measuring walking access to everyday needs in Egyptian cities, and for asking whether that access is distributed fairly.

**Current status: Phase 3 completed (Pedestrian Network & Accessibility Analysis).** Phases 1–3 are implemented and tested for three pilot study areas (`nasr_city`, `heliopolis`, `obour_city`): geospatial data collection & EDA (Phase 2), pedestrian network validation/weighting, POI snapping, 250 m grid origin generation, 5/10/15-minute shortest-path accessibility, and network-based walking isochrones (Phase 3). Composite walkability scoring, population equity analysis, what-if simulations, and interactive dashboard analytics belong to later phases and are not yet implemented.

## Overview

A 15-minute city is a place where people can reach daily destinations — schools, healthcare, food, parks, and transit — with a short walk. This project will eventually estimate that condition for Egyptian neighborhoods and compare results across population groups.

The first milestone is a modular codebase that can hold a FastAPI service, a Next.js interface, a PostGIS database, and a separate geospatial analysis package. Later milestones will add data and methods. Nothing in the current tree calculates a score or downloads a dataset.

## Objectives

- Represent walking access to essential services for neighborhoods in Egyptian cities.
- Produce walkability scores that can be compared across neighborhoods.
- Compare access across population groups so equity is visible, not only citywide averages.
- Leave room for scenario tests, such as adding a facility or changing the walking network.
- Keep data preparation, analysis, the API, and the interface in separate packages.

## Planned features

These features are intended for later phases. They are not available in this repository yet.

- City explorer for neighborhoods, services, and walk sheds.
- Accessibility measures for daily destinations within 5, 10, and 15 minutes on foot.
- Composite walkability scores and an equity comparison.
- A scenario simulator for new facilities or network changes.
- Report export for scores and methodological notes.
- Background jobs for long-running spatial work.

## Technology stack

| Area | Choice |
| --- | --- |
| API | Python 3.11+, FastAPI, Pydantic, Uvicorn |
| Data access | SQLAlchemy, Alembic, PostgreSQL with PostGIS |
| Jobs | Redis, Celery |
| Interface | Next.js, React, TypeScript, Tailwind CSS |
| Spatial analysis (declared, not implemented) | GeoPandas, Shapely, OSMnx, NetworkX, Pandas, NumPy, SciPy, scikit-learn |
| Packaging | Docker Compose |

The API image uses Python 3.12. Local development can use any Python 3.11 or newer.

## Data sources

No source files are included. Later work is expected to draw on:

- OpenStreetMap, for streets, paths, and points of interest.
- Population data from CAPMAS census products or gridded datasets such as WorldPop, once licensing and resolution are reviewed.
- Administrative or neighborhood boundaries from official releases, geoBoundaries, or Humanitarian Data Exchange extracts.
- Optional transit feeds where a city publishes GTFS.

Raw extracts belong under `data/raw` and are gitignored. See [data/README.md](data/README.md).

## Proposed analysis methodology

The method below is a plan for later implementation. It is not running in this repository.

1. Collect an OpenStreetMap extract and a population layer for a study city, and store the originals outside Git.
2. Build a walking network and snap essential destinations to that network.
3. Generate 5-, 10-, and 15-minute walk isochrones from neighborhood reference points.
4. Measure how many destinations, and which categories, fall inside each walk time.
5. Combine those measures into a walkability score with documented weights.
6. Compare scores across population groups and summarize gaps.
7. Optionally cluster neighborhoods with similar access profiles, and test simple facility or network scenarios.

Weights, destination categories, and walking-speed assumptions will be written down in `docs/methodology` before any score is published.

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
├── data/             gitignored inputs and outputs, plus this layout
├── geospatial/       placeholder analysis packages
├── notebooks/        empty folders for later exploration
├── docs/             empty folders for architecture, method, database, API, sources, limits
├── scripts/
├── tests/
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

1. **Skeleton (Phase 1).** Repository layout, API health check, placeholder pages, Compose, and Alembic setup.
2. **Data inventory & EDA (Phase 2 — completed).** Verified boundaries, OSM pedestrian networks & categorized POIs, validation, and EDA for `nasr_city`, `heliopolis`, and `obour_city` (`obour_city_nuca` pending).
3. **Walking network, accessibility & isochrones (Phase 3 — completed).** Pedestrian access filtering, 4.8 km/h travel-time weights, POI edge-splitting snapping, 250 m origins, 5/10/15-minute Dijkstra accessibility, and network isochrones (`docs/phase3_methodology.md`).
4. **Walkability scoring (Phase 4 — planned).** Documented composite walkability scores.
5. **Equity (Phase 5 — planned).** Join scores to population groups and describe gaps.
6. **Product surface (Phase 6 — planned).** Persist results, expose them through versioned API routes, and replace the placeholder pages.
7. **Scenarios (Phase 7 — planned).** Test simple changes to facilities or the network.

## Data limitations and considerations

- OpenStreetMap coverage in Egypt is uneven. Sidewalks, crossings, and destinations in informal areas are often missing, so a network built from it can overstate or understate walk access.
- Population figures may be too coarse to represent a neighborhood, and census geography may not match how residents name places.
- A single walking speed does not describe children, older adults, heat, or street quality.
- Boundary files from different publishers do not always agree.
- This project is not an official government dataset and does not certify that a neighborhood is a 15-minute city.

## Acknowledgments

The later analysis will depend on OpenStreetMap contributors, on public statistical agencies including CAPMAS where their data is used, and on the maintainers of PostGIS, FastAPI, Next.js, OSMnx, GeoPandas, and the other libraries listed above. Those libraries are dependencies of this project; they are not project sponsors.

## License

Released under the MIT License. See [LICENSE](LICENSE).
