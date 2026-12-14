# 15-Minute City Walkability & Equity Scorer – Egypt

An open urban-analytics project that measures how much of daily life a person can reach on foot in Egyptian cities — schools, clinics, groceries, parks and public transport — and asks whether that access is spread fairly across the people who live there.

The repository contains the full working system: a geospatial pipeline that turns OpenStreetMap and population data into walkability scores, a read-only API that serves those results, and a web interface for exploring them.

**Three pilot areas:** Nasr City (`nasr_city`), Heliopolis (`heliopolis`) and Obour City (`obour_city`). A fourth area, `obour_city_nuca`, is registered but waits on an official boundary.

> This is an independent research project, not an official government dataset. It does not certify that a neighbourhood is a "15-minute city".

---

## Contents

- [What the project does](#what-the-project-does)
- [What you can see in the interface](#what-you-can-see-in-the-interface)
- [How the walkability score is built](#how-the-walkability-score-is-built)
- [How equity is measured](#how-equity-is-measured)
- [The exploratory ML work](#the-exploratory-ml-work)
- [Architecture](#architecture)
- [Repository layout](#repository-layout)
- [Quick start](#quick-start)
- [Docker](#docker)
- [API](#api)
- [Data in this repository](#data-in-this-repository)
- [Data sources](#data-sources)
- [Tests](#tests)
- [Limitations](#limitations)
- [Roadmap](#roadmap)
- [Documentation](#documentation)
- [License & data attribution](#license--data-attribution)

---

## What the project does

A 15-minute city is a place where daily destinations are a short walk away. To measure that, the pipeline answers four questions for every point in a study area:

1. **What can you reach?** — how many services of each category fall inside a 5-, 10- and 15-minute walk along the real pedestrian network.
2. **How good is the walking environment?** — street connectivity, the mix of services, and the density of the street network around that point.
3. **How walkable is it overall?** — a single `0–100` score plus a confidence rating that says how much data the score rests on.
4. **Who is left behind?** — whether the people living in low-scoring places are systematically different from the rest, using population-weighted inequality measures.

Everything is computed once, stored as files under `data/`, and served as-is. There is no database, no message queue and no background worker: a fresh clone already contains every artifact the interface needs.

## What you can see in the interface

| Page | Route | What it shows |
| --- | --- | --- |
| Home | `/` | City picker, walkability grade, plain-language summary |
| Explore the map | `/city-explorer` | MapLibre map with walkability, accessibility, population, underserved, origins, POI and opt-in isochrone layers |
| City insights | `/city-insights` | Area-level scores, dimension breakdown, data-quality warnings |
| What if? | `/simulator` | Drop up to five hypothetical services on the map and see who could reach one on foot |
| Compare cities | `/compare-cities` | The three pilot areas side by side |
| Neighbourhood types | `/neighborhood-types` | Neighbourhood archetypes derived from the clustering work |
| About the data | `/about-the-data` | Sources, coverage and caveats, driven by API warning codes |
| City summary | `/reports` | Downloadable, print-friendly summary |

Old URLs (`/dashboard`, `/accessibility`, `/equity`, `/ml-insights`) redirect to their current equivalents. The simulator on `/simulator` is an estimate: it walks straight lines to the new places with an allowance for real streets, and it changes access figures only — never the walkability or equity scores.

A floating **Ask about your city** panel answers questions about the city you are viewing. It is optional and switched off unless an API key is configured — see [City assistant](#city-assistant-optional).

## How the walkability score is built

1. **Boundaries and raw data.** Verify the administrative boundary of each study area against published sources, then collect the OSM street network and points of interest inside it.
2. **Pedestrian network.** Keep only edges a pedestrian may legally use, and convert length to walking time at `4.8 km/h`. POIs are snapped onto the network by splitting the nearest edge, so a destination sits on the graph rather than beside it.
3. **Origins and accessibility.** Lay a `250 m` grid of origins over the area and run shortest-path searches from each one. The result is the number of reachable services per category at 5, 10 and 15 minutes, plus network-corridor walking isochrones.
4. **Walkability score.** Four dimensions are normalised and combined into a `0–100` score:

   | Dimension | Weight | Meaning |
   | --- | --- | --- |
   | Accessibility | 40% | Weighted reachable services within 15 minutes |
   | Street connectivity | 20% | Local network redundancy (intersection density, dead-end penalty) |
   | Service diversity | 20% | Balance of service categories reachable |
   | Network density | 20% | Length of walkable network per area |

   Each origin also receives a completeness flag and a confidence level, and the score is re-run under six alternative weightings so a ranking never depends on one arbitrary choice of weights.

5. **Population and equity.** Allocate WorldPop 2020 population (~100 m raster) to origins through area-weighted Voronoi catchments, keeping any population that cannot be assigned visible as `unassigned_population` instead of dropping it.

The written methodology for each step lives in [`docs/methodology/`](docs/methodology/).

## How equity is measured

With population allocated to origins, the pipeline reports:

- population-weighted accessibility and service coverage,
- the **Gini** coefficient and a standard population-weighted **Theil T** (with zero-access observations included, and a separate positive-access-only variant as a diagnostic),
- **Atkinson** index at $\epsilon = 0.5$,
- a **Lorenz curve**, and the gap between the bottom and top 20% of the population,
- several **underserved-population scenarios**, each reported rather than reduced to a single headline number.

`null` means "not measured" throughout. Missing values are never replaced with zero.

## The exploratory ML work

Alongside the deterministic scoring, the project includes an exploratory machine-learning programme kept deliberately separate from the published score:

- a leakage-audited feature matrix (dimension-level and indicator-level profiles),
- feature-quality and spatial-gap analysis, including how much results shift when the study area is partitioned spatially rather than randomly,
- `k`-means clustering with spatial-fold validation and stability checks,
- stability-aware explainability of the clusters,
- a supervised-feasibility assessment that names the target it would predict and the leakage it would introduce.

None of this feeds back into the walkability or equity numbers. It is exposed read-only so the results can be inspected, and the honest verdict — including what is not yet defensible — is recorded in [`docs/ml/`](docs/ml/).

## Architecture

```text
Browser  →  Next.js interface  →  FastAPI  /api/v1  →  data/ (precomputed artifacts on disk)
scripts/ →  geospatial pipeline  →  data/processed/  →  served as-is by the API
```

The interface talks only to the HTTP API. The API only reads files. Spatial algorithms stay in `geospatial/` so they can be developed and tested without the web application, and the interface can be pointed at any deployment through `NEXT_PUBLIC_API_URL`.

| Layer | Choice |
| --- | --- |
| Interface | Next.js App Router, React, TypeScript, Tailwind CSS, MapLibre GL JS, React Query |
| API | Python 3.11+, FastAPI, Pydantic, Uvicorn |
| Data access | Read-only artifacts: JSON summaries, GeoJSON, GeoPackages read through the standard-library `sqlite3` |
| Spatial analysis | GeoPandas, Shapely, OSMnx, NetworkX, Rasterio, Pandas, NumPy, SciPy, scikit-learn, PyYAML, Matplotlib |
| Packaging | Docker Compose with two services (API and interface) |

## Repository layout

```text
├── backend/          FastAPI application (read-only, file-backed) + API image
│   └── app/
│       ├── api/v1/endpoints/   health, areas, simulator, ml, assistant
│       ├── core/               settings and logging
│       ├── schemas/            request/response models
│       └── services/           data loader, GeoPackage reader, ML artifact services
├── frontend/         Next.js App Router interface
│   ├── app/          home, city explorer, insights, compare, neighbourhood types, about, reports
│   ├── components/   layout, map, charts and UI primitives
│   ├── features/     page-level client components
│   └── hooks/, lib/, services/, types/, config/
├── data/             tracked artifacts the API serves + local input extracts
│   ├── processed/    per-area layers and ML bundles read by the API
│   ├── external/     boundary reference extract + ADM workbook (tracked)
│   ├── interim/      population clipped to each boundary (tracked)
│   ├── raw/          OSM, WorldPop and boundary downloads (local only)
│   └── reports/      accessibility/, walkability/, equity/, api/, ml/, eda/, validation/,
│                     quality/, cross_area/, logs/, figures/
├── geospatial/       analysis package
│   ├── config/           study_areas.yaml, osm_tags.yaml, accessibility.yaml,
│   │                     walkability.yaml, equity.yaml
│   ├── data_collection/  boundary verification & OSM collector
│   ├── preprocessing/    geometry/tag validation & physical road metrics
│   ├── network_analysis/ pedestrian access filter, validator & travel-time weights
│   ├── accessibility/    POI snapping, 250 m origins & shortest-path accessibility
│   ├── isochrones/       network-corridor walking isochrones
│   ├── scoring/          normalisation, four dimensions, composite, quality & sensitivity
│   ├── equity/           population validation, Voronoi allocation, inequality & underserved
│   ├── clustering/       feature matrix, clustering, validation, explainability & feasibility
│   └── visualization/    EDA and accessibility/walkability reporting
├── docs/             written documentation, grouped by topic
│   ├── methodology/  data sources, accessibility & isochrones, scoring, equity
│   ├── limitations/  what the data cannot support
│   ├── api/          REST API reference
│   ├── frontend/     architecture plans and implementation reports
│   └── ml/           readiness, feature matrix, clustering, explainability, feasibility
├── scripts/          run_data_preparation, run_accessibility, run_walkability, run_equity,
│                     run_feature_matrix, run_feature_quality, run_spatial_validation,
│                     run_clustering, run_clustering_validation, run_explainability
├── tests/            pytest suites per pipeline stage and per ML analysis
├── docker-compose.yml
├── .env.example
└── README.md
```

## Quick start

You need **Python 3.11+**, **Node.js 20+** and **Git**. Docker is optional.

```bash
git clone https://github.com/abdelrahmanmohamed05/15-Minute-City-Walkability-Equity-Scorer-Egypt.git
cd 15-Minute-City-Walkability-Equity-Scorer-Egypt
```

### 1. Configure

```bash
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
```

The API reads only `PROJECT_NAME`, `ENVIRONMENT`, `LOG_LEVEL` and `CORS_ORIGINS`; there are no credentials to fill in. The optional city assistant adds a few more variables, documented in [City assistant](#city-assistant-optional). Never commit `.env`.

### 2. Start the API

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

macOS / Linux:

```bash
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Check `http://127.0.0.1:8000/health` and the interactive docs at `http://127.0.0.1:8000/docs`. There is no database to create and no migration to run: the API reads the artifacts already committed under `data/`.

### 3. Start the interface

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. It calls `http://localhost:8000` by default; to point it elsewhere, copy `frontend/.env.example` to `frontend/.env.local` and change `NEXT_PUBLIC_API_URL`.

### Re-running the analysis (optional)

The analysis is already computed and committed, so this step is only needed if you change configuration, add an area, or want fresh numbers. It requires the heavier geospatial stack:

```bash
cd geospatial
python -m venv .venv
.\.venv\Scripts\Activate.ps1            # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
cd ..
python scripts/run_data_preparation.py --area all
python scripts/run_accessibility.py --area all
python scripts/run_walkability.py --area all
python scripts/run_equity.py --area all
```

Raw OSM and WorldPop extracts are not committed; the pipeline reads them from `data/raw/` and fails with a clear message when a required input is missing. The ML scripts (`run_feature_matrix.py` … `run_explainability.py`) can be run afterwards in that order. Each script logs into `data/reports/`.

## Docker

Compose defines two services — the file-backed API and the Next.js interface — and nothing else, so there is nothing to provision or seed.

```bash
cp .env.example .env
docker compose config
docker compose up --build
```

| Service | URL | Notes |
| --- | --- | --- |
| API | `http://localhost:8000` | Mounts `./data` and `./geospatial/config` read-only |
| Interface | `http://localhost:3000` | Waits for the API health check; `NEXT_PUBLIC_API_URL` is baked in at build time |

Changing the public API address means rebuilding the interface service. The API image uses Python 3.12.

## API

All routes are `GET` requests under `/api/v1`, except one in-memory estimate. Full request/response schemas are in [`docs/api/rest_api_reference.md`](docs/api/rest_api_reference.md).

| Route | Returns |
| --- | --- |
| `/health` (also at the root, outside `/api/v1`) | Liveness check |
| `/areas` | Study areas with boundary summaries |
| `/areas/{area_id}/overview` | Headline indicators, data-quality warnings, snapping report |
| `/areas/{area_id}/walkability` | Score distribution, dimensions, confidence, sensitivity |
| `/areas/{area_id}/accessibility` | Reachability by category at 5/10/15 minutes |
| `/areas/{area_id}/equity` | Population-weighted access and inequality metrics |
| `/areas/{area_id}/layers` | Available spatial layers |
| `/areas/{area_id}/layers/{layer_name}` | GeoJSON (EPSG:4326) for `accessibility`, `boundary`, `isochrones`, `origins`, `pois`, `population`, `underserved`, `walkability` |
| `/areas/{area_id}/ml/availability` | Which ML bundles exist for the area, with integrity status |
| `/areas/{area_id}/ml/clusters` | Cluster assignments for `dimension_level` and `indicator_level` profiles |
| `/areas/{area_id}/ml/validation` | Spatial-fold validation and stability results |
| `/areas/{area_id}/ml/explainability` | Cluster explanations |
| `/ml/supervised-feasibility` | Project-level supervised-feasibility verdict |
| `POST /areas/{area_id}/simulate` | Before/after access estimate for up to five hypothetical services (nothing is stored) |
| `/assistant/status` | Whether the optional city assistant is configured |
| `POST /assistant/chat` | One answer about the served data, with a grounding check on every number |

Every response is produced from files under `data/`; the API holds no state and writes nothing. The simulator computes in memory from the same committed layers, and its method, assumptions and measured calibration error are written up in [`docs/simulator_method.md`](docs/simulator_method.md).

## City assistant (optional)

The floating **Ask about your city** panel is off by default. It stays hidden until both a provider key and `ASSISTANT_ENABLED=true` are present, and every other page works exactly as before when it is off.

**How to enable it.** Put the settings in the repository-root `.env` (never in `frontend/`, never with a `NEXT_PUBLIC_` prefix):

```ini
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-120b
LLM_API_KEY=
LLM_FALLBACK_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_FALLBACK_MODEL=gemini-3.5-flash-lite
LLM_FALLBACK_API_KEY=
```

The client speaks the OpenAI-compatible Chat Completions API with tool calling, so any provider that exposes that contract can be used as the primary or the fallback. The key is read by the backend only and is never sent to the browser; the browser only ever sees an answer string.

**What it can answer.** Six read-only tools wrap the existing services: a city overview, access by kind of service, fairness of access, neighbourhood groupings, a two-to-four city comparison, and the what-if simulator. Nothing new is computed. If a question needs something the tools do not hold, the assistant says it does not have that information.

**Why you can trust the numbers.** After every answer the backend extracts every number from the text — Western and Arabic-Indic digits, separators included — and checks it against the numbers the tools returned for that request, allowing only rounding and formatting. An answer with an ungrounded number is retried once with a correction, and if it still fails the visitor gets *"I can't answer that reliably from the available data"* instead. Only the 5/10/15-minute thresholds, the "out of 100" score scale, and list numbering are exempt.

**When a provider is busy.** A rate-limited, timed-out or server-error call is retried once after a short pause, then the fallback provider is tried with the same grounding check. If both fail the visitor sees *"The assistant is busy, please try again in a minute"*. Provider names, models, keys and stack traces never appear in a response.

**Free tiers and privacy.** Free tiers are small: the default limits are 10 questions per minute and 100 per day per visitor. Questions are sent to the AI provider; the backend strips the conversation to the last few turns, sends only the numbers the tools returned, sends no personal data, and logs a single line per request with no question text. The interface states this next to the box.

`python scripts/assistant_smoke_test.py` runs ten fixed questions — five in English and five in Arabic, including a sparse category, a two-city comparison, a what-if, an unrelated question and a prompt-injection attempt — against a live local API and prints each answer, whether the grounding check accepted it and which provider tier answered. It starts its own server, spaces the requests to stay inside the free tier (`--spacing`), and stops when one provider keeps returning rate limits. `--primary-only` and `--fallback-only` exercise one provider at a time, and `--base-url`/`--no-start` point it at a server you started yourself. It is a manual tool, not part of the test suite, and it never reads or prints the keys.


## Data in this repository

Only the artifacts the interface actually reads are committed, so the clone runs without re-running the pipeline:

| Path | Contents | Tracked |
| --- | --- | --- |
| `data/processed/boundaries`, `pois`, `origins` | Area boundaries, POIs, `250 m` origins | yes |
| `data/processed/accessibility`, `isochrones` | Reachability tables and isochrones | yes |
| `data/processed/walkability`, `population`, `equity` | Scores, allocated population, underserved areas | yes |
| `data/processed/ml/{manifests,clusters,validation,explainability,feasibility}` | ML bundles with checksums | yes |
| `data/external`, `data/interim` | Boundary reference extract, ADM workbook, clipped population rasters | yes |
| `data/reports/` | Reports, audits, logs and figures | yes |
| `data/raw/` | OSM and WorldPop downloads, original boundary downloads | no — local only |

That is **206 processed artifact files (~103 MB)**, **90 report files** and **5 input files (~12.5 MB)**. Pipeline intermediates the interface never reads — road graphs, pedestrian networks, snapped POIs, the raw feature matrix — are not kept and come back by re-running the pipeline. [`data/README.md`](data/README.md) lists exactly which file each endpoint reads.

## Data sources

| Input | Source | Licence |
| --- | --- | --- |
| Streets, paths and POIs | OpenStreetMap | ODbL 1.0 |
| Administrative boundaries | geoBoundaries EGY ADM2, cross-checked with HDX/OCHA COD-AB | CC BY 4.0 / CC BY-IGO |
| Population | WorldPop 2020 Constrained UN-Adjusted (`egy_ppp_2020_UNadj_constrained.tif`, ~100 m) | CC BY 4.0 |

WorldPop counts are **modelled estimates, not 2026 CAPMAS census counts**. Cross-source validation against CAPMAS `qism`/`shiyakha` tables and GHSL GHS-POP has not been performed and is stated as a limitation everywhere it matters. Details: [`docs/methodology/data_sources.md`](docs/methodology/data_sources.md).

## Tests

```bash
# geospatial pipeline and ML analyses (needs geospatial/requirements.txt)
python -m pytest tests

# API
cd backend && python -m pytest

# interface
cd frontend && npm run lint && npm run typecheck && npm run test && npm run build
```

Current state: **442 geospatial/analysis tests passing (4 skipped)**, **44 API tests passing**, **40 interface tests passing**, lint/typecheck/production build clean, and every endpoint and spatial layer verified against the committed data.

## Limitations

- OpenStreetMap coverage in Egypt is uneven. Missing sidewalks, crossings and destinations can overstate or understate walk access, and a missing tag is never treated as confirmed absence.
- WorldPop estimates are coarse relative to how neighbourhoods are experienced, and census geography does not always match how residents name places.
- One walking speed cannot describe children, older adults, heat or street quality.
- Boundaries published by different agencies do not always agree; one of the four registered areas still has no usable boundary.
- Population that cannot be assigned to a walkable origin stays visible as `unassigned_population` and is excluded from valid-population denominators rather than being redistributed silently.
- `null` always means "not measured". No metric is filled with zero; the Atkinson index at $\epsilon = 1.0$ stays null where it is mathematically undefined.
- External map tiles and print preview were not visually verified in every environment.

The full list, with the reasoning behind each, is in [`docs/limitations/data_limitations.md`](docs/limitations/data_limitations.md).

## Roadmap

- **Scenario simulator** — v1 is live at `/simulator` for adding hypothetical services and reading the access impact. It is a straight-line-with-detour estimate and does not recompute walkability; network-routed scenarios remain future work.
- **Census cross-validation** — compare WorldPop allocations against CAPMAS `qism`/`shiyakha` counts once the tables are available.
- **Boundary completion** — bring `obour_city_nuca` into the analysis when an official boundary is published.
- **More areas** — the pipeline is configuration-driven; a new area is a boundary, a study-area entry and a run.

## Documentation

| Folder | Contents |
| --- | --- |
| [`docs/methodology/`](docs/methodology/) | How each analytical step is computed |
| [`docs/limitations/`](docs/limitations/) | What the data cannot support |
| [`docs/api/`](docs/api/) | Endpoint-by-endpoint API reference |
| [`docs/simulator_method.md`](docs/simulator_method.md) | How the what-if simulator estimates impact, with calibration error per city and category |
| [`docs/frontend/`](docs/frontend/) | Interface architecture and delivery reports |
| [`docs/ml/`](docs/ml/) | Exploratory ML: features, clustering, explainability, feasibility |

Start at [`docs/README.md`](docs/README.md) for a reading order.

## License & data attribution

- **Source code** — MIT. See [LICENSE](LICENSE).
- **OpenStreetMap data** — `© OpenStreetMap contributors`, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Not covered by the MIT licence.
- **Boundaries** — geoBoundaries (CC BY 4.0) and HDX/OCHA COD-AB (CC BY-IGO).
- **Population** — WorldPop and GHS-POP (CC BY 4.0); CAPMAS data under its own terms where used.

The MIT licence covers the code only, not the external geospatial or statistical datasets it processes. Dependencies such as FastAPI, Next.js, OSMnx, GeoPandas and MapLibre are not project sponsors.
