# Phase 8.0 — Machine Learning Readiness & Data Feasibility Audit

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt
**Repository:** `https://github.com/abdelrahmanmohamed05/15-Minute-City-Walkability-Equity-Scorer-Egypt.git`
**Phase type:** Read-only technical and scientific audit
**Target branch:** `main`
**Working branch created:** `feat/phase8-machine-learning`
**Audit date (local):** 2026-12-08
**Method:** Direct inspection of the repository working tree, configuration files, processed datasets (via read-only GeoPackage/GeoJSON/CSV/JSON reads), and existing code. No datasets, weights, formulas, or application code were modified.

---

## 1. Executive Summary

This audit evaluates whether the existing Egypt 15-Minute City project can support a scientifically defensible Machine Learning (ML) integration across three scopes requested: **Unsupervised Clustering**, **Supervised Prediction**, and **Explainable ML**, using existing project datasets and independently sourced external datasets.

**Headline findings (all grounded in repository evidence):**

- The project contains a mature, well-documented **Phase 2–5 geospatial pipeline** producing origin-level (250 m grid) analytical outputs for three verified study areas: `heliopolis` (140 valid origins), `nasr_city` (1 045 valid origins), `obour_city` (217 valid origins). A fourth configuration, `obour_city_nuca`, is `pending_boundary` and is **not** an available study area.
- The **walkability composite** is a deterministic weighted sum of four dimension scores (`W = 0.40·A + 0.20·C + 0.20·D + 0.20·N`) computed from the project's own indicators under a reference-threshold capped-ratio normalization. The composite is between **0.76 and 0.97** Pearson-correlated with its own `accessibility_score` component per area. **There is no independent, externally observed target variable in the repository.**
- Therefore **Supervised Prediction is classified `NOT YET SCIENTIFICALLY FEASIBLE — VALID TARGET REQUIRED`**. Training a model to predict `W` from its own components would be formula reconstruction, not independent predictive validation.
- **Unsupervised Clustering is classified `READY WITH DATA REQUIREMENTS`**: origin-level features exist and are largely complete for valid origins, but feature redundancy/circularity must be handled (exclude the composite and avoid double-counting dimension scores with their sub-indicators), scaling is required, and very strong spatial autocorrelation (Moran's I 0.55–0.85) mandates spatially aware validation.
- **Explainable ML is classified `READY WITH DATA REQUIREMENTS`**: permutation importance and cluster profiling are feasible with the installed stack (`scikit-learn 1.9.1`); SHAP and UMAP are **not installed** and would require a dependency decision.
- The single largest scientific risk is **OSM completeness bias**, most severe in `obour_city` (19 mapped POIs across 3/5 categories; accessibility dimension mean 8.26/100). Any ML result for `obour_city` must be treated as low-confidence.
- No external datasets were downloaded or integrated. External sources are assessed as **candidates only**, distinguished from sources already consumed by the scoring pipeline (OSM, geoBoundaries, HDX/CAPMAS COD-AB, WorldPop).

**Overall readiness verdict: `READY WITH DATA REQUIREMENTS`** — clustering and explainable ML can proceed on existing data after mandated feature-hygiene and validation design; supervised prediction is **blocked** pending an independent observed target.

---

## 2. Git Preflight

Commands were executed read-only from the repository root, with `C:\Program Files\Git\cmd` prepended to `PATH` (Windows PowerShell).

| Check | Command | Result |
|---|---|---|
| Working tree (start) | `git status --short --branch` | On `chore/phase7.9.1-repository-hygiene`; clean working tree, no untracked files |
| Fetch remote | `git fetch origin` | Succeeded |
| Phase 7.9.1 merge present in `origin/main` | inspection of `origin/main` | `origin/main` = `4f1a736` — *"Merge pull request #2 from abdelrahmanmohamed05/chore/phase7.9.1-repository-hygiene"*, which contains `ab0d184` (*"chore(repo): untrack reproducible OSMnx cache and correct stale docs"*) → **Phase 7.9.1 hygiene merge is present** |
| Local `main` fast-forward safety | `git merge-base --is-ancestor main origin/main` (exit 0) and `git log --oneline origin/main..main` (empty) | Local `main` (`8c8f9be`) is a strict ancestor of `origin/main`; **no local-only commits**; fast-forward is safe |
| Synchronize `main` | `git checkout main` then `git merge --ff-only origin/main` | Fast-forwarded `8c8f9be..4f1a736` (74 files changed, consistent with the hygiene commit) |
| Create working branch | `git checkout -b feat/phase8-machine-learning` | Created at `4f1a736` |
| Final state | `git status --short --branch` | `## feat/phase8-machine-learning`; `main` = `4f1a736` = `origin/main`; working tree clean |

**Git state verdict:** unambiguous and safe. No user changes were discarded or overwritten. No push, PR, or merge was performed. Branch **`feat/phase8-machine-learning`** now exists locally at `4f1a736`.

---

## 3. Repository and Dataset Inventory

All figures below were read directly from the working tree (record counts via GeoPackage/GeoJSON readers; schemas via field lists). Nothing is inferred for unseen files. Storage CRS is **EPSG:4326** for all spatial layers; metric CRS for analysis is **EPSG:32636** (`study_areas.yaml`).

### 3.1 GeoPackage / GeoJSON / CSV datasets (processed + raw + interim)

| File path | Format | Geometry | CRS | Spatial coverage | Temporal | Records | Key fields | Missingness | ML suitability | Limitations |
|---|---|---|---|---|---|---|---|---|---|---|
| `data/processed/boundaries/{area}.gpkg` / `.geojson` | GPKG/GeoJSON | Polygon | EPSG:4326 | per area | retrieval 2026-12-06 | 1 each | `study_area_id, name, arabic_name, governorate, country, admin_level, admin_definition, boundary_source, source_pcodes, area_sqkm` | none | spatial unit definition / masking | single polygon per area; `obour_city` has null OSM IoU |
| `data/raw/boundaries/{area}_raw.gpkg` | GPKG | Polygon | EPSG:4326 | per area | 2026-12-06 | `nasr_city_raw` = 2; others 1 | `shapeName, shapeISO, shapeID, shapeGroup, shapeType, study_area_id` | none | provenance | `nasr_city_raw` = 2 ADM2 units (EG0126+EG0127) |
| `data/raw/boundaries/{area}_osm_comparison.geojson` | GeoJSON | Polygon | EPSG:4326 | heliopolis, nasr_city | live 2026-12-06 | 1 each | bbox*, `place_id, osm_type, osm_id, …, display_name` | none | boundary QA only | no `obour_city` comparison (no OSM polygon match) |
| `data/external/geoboundaries/geoBoundaries-EGY-ADM2.geojson` | GeoJSON | Polygon/MultiPolygon | EPSG:4326 | Egypt (ADM2) | v6 | **365** | `shapeName, shapeISO, shapeID, shapeGroup, shapeType` | none | external admin features/joins | ADM2 granularity only |
| `data/external/egy_admin_boundaries.xlsx` | XLSX | non-spatial | — | Egypt ADM0–ADM3 | v01 (2017-04-21) | not parsed in this phase | P-codes, Arabic names, `area_sqkm` | unknown (not parsed) | reference/joins | source of P-codes; not read in this audit |
| `data/processed/origins/{area}_origins.gpkg` | GPKG | Point | EPSG:4326 | per area | 250 m grid | he 147 / na 1454 / ob 279 | `origin_id, orig_lon, orig_lat, snapped_node_id, snap_distance_m, method, status` | `snapped_node_id` null = unsnapped (he 7 / na 409 / ob 62) | **primary ML unit** | grid resolution 250 m (config) |
| `data/processed/accessibility/{area}_accessibility.gpkg` / `.csv` | GPKG/CSV | Point | EPSG:4326 | per area | Phase 3 | he 147 / na 1454 / ob 279 | 33 fields: `reachable_{cat}_{5,10,15}m`, `nearest_{cat}_time_min`, `nearest_{cat}_dist_m` | `nearest_*` heavily null (see §5) | **rich feature source** | `nearest_*` null where unreachable |
| `data/processed/pois/{area}_pois.gpkg` / `.geojson` | GPKG/GeoJSON | Point | EPSG:4326 | per area | OSM live | he 253 / na 1785 / ob 19 | 22 fields incl. `category, subcategory, amenity, healthcare, shop, name*` | high tag/name missingness | POI diversity inputs | `obour_city` severe under-coverage (19) |
| `data/processed/snapped_pois/{area}_snapped_pois.gpkg` | GPKG | Point | EPSG:4326 | per area | Phase 3 | he 253 / na 1785 / ob 19 | 31 fields incl. `snapped_node_id, snapped_edge_id, snap_distance_m, snap_status, is_suspicious_snap` | `snap_status` flags | routing provenance | — |
| `data/processed/isochrones/{area}_isochrones.gpkg` / `.geojson` | GPKG/GeoJSON | Polygon | EPSG:4326 | per area | Phase 3 | he 420 / na 750 / ob 651 | `study_area_id, origin_id, threshold_min, area_sqkm, is_multipolygon` | none | polygon-level spatial features | nasr sampled (250/1045 origins) |
| `data/processed/population/{area}_population_grid.gpkg` | GPKG | Polygon/MultiPolygon | EPSG:4326 | per area | WorldPop 2020 | he 1360 / na 9073 / ob 1737 | `cell_id, raw_cell_pop, area_fraction, population, cell_area_sqkm, pop_density_per_sqkm` | `pop_density_per_sqkm` nulls in nasr (3, prior phase note) | raster-equivalent grid | 2020 modeled, not census |
| `data/interim/population/{area}_population_clipped.gpkg` | GPKG | Polygon/MultiPolygon | EPSG:4326 | per area | WorldPop 2020 | same as grid | same 6 fields | — | intermediate | pre-allocation clip |
| `data/processed/population/{area}_population_by_origin.gpkg` / `_allocation.csv` | GPKG/CSV | Point | EPSG:4326 | per area | Phase 5 | he 147 / na 1454 / ob 279 | **41 fields**: accessibility + dimension scores + `walkability_score, walkability_class, score_completeness, allocated_population` | dimension scores null for unsnapped origins | **primary ML table** | mixes features + derived outputs (redundancy) |
| `data/processed/walkability/{area}_walkability_scores.gpkg` / `.csv` | GPKG/CSV | Point | EPSG:4326 | per area | Phase 4 | he 147 / na 1454 / ob 279 | 16 fields incl. `data_confidence, *_score ×4, walkability_score, walkability_class, score_completeness, missing_dimensions, active_weights` | `walkability_score` null for incomplete origins | scores for analysis | **composite = derived target-like, not observed** |
| `data/processed/walkability/{area}_indicator_values.csv` | CSV | non-spatial | — | per area | Phase 4 | he 147 / na 1454 / ob 279 | 17 fields: `acc_band_{5,10,15}m_score`, `local_real_nodes, local_intersections_3plus, intersection_density_per_sqkm, three_way_plus_pct, non_dead_end_pct, local_physical_length_km, local_network_density_km_per_sqkm, active_categories_15m` + 4 dimension scores | dimension/indicator nulls = unsnapped origins (he 7 / na 409 / ob 62); `active_categories_15m` never null | **best source for clustering inputs** | sub-indicators collinear with dimension scores |
| `data/processed/walkability/{area}_dimension_scores.csv` | CSV | non-spatial | — | per area | Phase 4 | he 147 / na 1454 / ob 279 | `origin_id, origin_status, accessibility_score, connectivity_score, service_diversity_score, network_density_score` | as above | clustering inputs | each = deterministic function of sub-indicators |
| `data/processed/walkability/{area}_sensitivity_analysis.csv` | CSV | non-spatial | — | per area | Phase 4 | 6 rows each | scenario weights + score stats + Spearman vs baseline | none | robustness evidence | 6 fixed scenarios |
| `data/processed/equity/{area}_underserved_population.gpkg` | GPKG | Point | EPSG:4326 | per area | Phase 5 | he 147 / na 1454 / ob 279 | 15 fields incl. `allocated_population, is_zero_access_15m, is_below_3_pois_15m, is_low_acc_score` | — | **label-like flags (derived, not observed)** | flags are rule-derived, not ground truth |
| `data/processed/equity/{area}_population_weighted_accessibility.csv` | CSV | non-spatial | — | per area | Phase 5 | he 147 / na 1454 / ob 279 | 12 fields | — | equity features | derived |
| `data/processed/equity/{area}_lorenz_curve.csv` | CSV | non-spatial | — | per area | Phase 5 | he 141 / na 990 / ob 209 | `cum_pop_share, cum_access_share, value_sorted` | none | inequality curve | excludes zero-pop origins |
| `data/processed/roads/{area}_roads.gpkg` | GPKG | Point (nodes) + LineString (edges) | EPSG:4326 | per area | OSM live | nodes he 3137 / na 23413 / ob 3694; edges he 9100 / na 64946 / ob 11270 | node: `osmid,y,x,highway,(crossing[,traffic_signals])`; edge: `u,v,key,osmid,highway,…,length,length_m` | many edge tags missing | **network connectivity features** | directed edges; tag sparsity |
| `data/raw/osm/{area}/roads/{area}_roads_raw.gpkg` | GPKG | Point + LineString | EPSG:4326 | per area | OSM live | nodes he 3137 / na 23413 / ob 3694; edges he 9100 / na 64944 / ob 11270 | raw node/edge attributes (5/15–18 fields) | — | provenance | pre-pedestrian-filter |
| `data/raw/osm/{area}/pois/{area}_pois_raw.gpkg` | GPKG | Unknown (mixed) | EPSG:4326 | per area | OSM live | he 254 / na 1791 / ob 19 | very wide: he 84, na 147, ob 19 tag columns | extreme sparsity across tag columns | raw tag provenance | tag matrix too sparse for direct use |
| `data/processed/pedestrian_networks/{area}_pedestrian.graphml` + `_snapped.graphml` | GraphML | graph | EPSG:4326 | per area | Phase 3 | edges he 9100 / na 64946 / ob 11270 | OSMnx graph | — | graph ML / topology | large files (nasr snapped ≈46 MB) |

**GraphML analysis graph files** (12 total): `data/processed/pedestrian_networks/{area}_pedestrian{,_snapped}.graphml` and `data/processed/roads/{area}_walk.graphml` for each area.

**Temporal coverage note:** All spatial datasets are either OSM live extracts (retrieved 2026-12-06/07), WorldPop reference year **2020**, or HDX/CAPMAS COD-AB v01 (2017-04-21). No pedestrian-count, travel-survey, or observational datasets exist in the repository.

### 3.2 Existing summaries / metadata / reports (JSON, MD, CSV)

- Per-area JSON: `accessibility_summary`, `isochrone_summary`, boundary `_metadata`, `equity_metrics`, `equity_summary`, `population_summary`, `data_quality`, `walkability_summary`, `pedestrian_meta`, `population_validation`.
- Cross-area: `data/reports/cross_area/cross_area_comparison.csv/.md`, `data/reports/walkability/cross_area_walkability_summary.csv/.md`, `data/reports/walkability/{area}_walkability_report.json/.md`, `{area}_sensitivity_report.md`.
- Phase 5: `{area}_equity_report.md`, `{area}_population_allocation_report.md`, `{area}_data_quality_report.md`, `equity_analysis.md`, `independent_audit.md`, `population_source_assessment.md`, `theil_correction_report.md`.
- Figures: `data/reports/figures/{area}_{network,poi,poi_categories,summary_charts}*.png` (+ `cross_area_comparison.png`).
- Pre-remediation copies were archived and later discarded; only the current (post-remediation) artifacts remain under `data/reports/`.

### 3.3 Python dependencies and environment configuration

`geospatial/requirements.txt` (declared): `geopandas>=1.0.0`, `shapely>=2.0.0`, `osmnx>=2.0.0`, `networkx>=3.2`, `pandas>=2.2`, `numpy>=1.26`, `scipy>=1.12`, `scikit-learn>=1.4`, `pyyaml>=6.0`, `pyogrio>=0.9`, `openpyxl>=3.1`, `matplotlib>=3.8`, `seaborn>=0.13`, `requests>=2.31`, `rasterio>=1.3.0`, `pytest>=8.0`.

**Installed versions (read from `geospatial/.venv`, Python 3.13.5):**

| Package | Version | Package | Version |
|---|---|---|---|
| numpy | 2.5.5 | seaborn | 0.13.2 |
| pandas | 3.1.2 | rasterio | 1.5.2 |
| scipy | 1.18.1 | pyogrio | 0.13.0 |
| **scikit-learn** | **1.9.1** | libpysal | **NOT INSTALLED** |
| geopandas | 1.2.1 | esda | **NOT INSTALLED** |
| shapely | 2.2.0 | shap | **NOT INSTALLED** |
| networkx | 3.7 | xgboost | **NOT INSTALLED** |
| osmnx | 2.2.0 | matplotlib | 3.11.2 |

**Implication:** `scikit-learn` (K-Means, GMM, DBSCAN, Ridge, RandomForest, HistGradientBoosting, permutation importance, PCA) is available. Spatial-statistics libraries (`libpysal`, `esda`) and `shap`, `xgboost` are **not** installed. No dependency was added or removed.

### 3.4 Configuration files (inspect-only)

- `geospatial/config/study_areas.yaml` — 4 areas; `obour_city_nuca` is `collection_status: "pending_boundary"`, `source_file: ""`, no verified polygon. Defaults: country Egypt, storage EPSG:4326, metric EPSG:32636.
- `geospatial/config/walkability.yaml` — dimension weights `accessibility 0.40 / connectivity 0.20 / service_diversity 0.20 / network_density 0.20`; accessibility time bands 5 m=0.20, 10 m=0.30, 15 m=0.50; category targets (healthcare 2, education 2, grocery 3, parks_recreation 2, public_transport 3); connectivity reference thresholds (intersection density 120/km², three-way+ 85%, non-dead-end 90%); service diversity `threshold_min: 15` over 5 eligible categories; network density `reference_threshold_km_per_sqkm: 25.0`; `missing_data_policy: "conservative_incomplete"`; 6 sensitivity scenarios.
- `geospatial/config/accessibility.yaml`, `geospatial/config/equity.yaml`, `geospatial/config/osm_tags.yaml` — walking speeds (4.8/3.0/5.5 km/h), thresholds [5,10,15], Dijkstra cutoff 15 min, origin grid 250 m, isochrone method `network_edge_buffer` (35 m), WorldPop source definition, allocation method `voronoi_area_weighted`, inequality parameters.

---

## 4. Study Area Coverage

The distinction between **`obour_city` (`EG1413`)** and **`obour_city_nuca`** is preserved exactly as configured.

| Attribute | `nasr_city` (`EG0126`+`EG0127`) | `heliopolis` (`EG0128`) | `obour_city` (`EG1413`) | `obour_city_nuca` |
|---|---|---|---|---|
| Status | verified | verified | verified | **`pending_boundary` — NOT available** |
| Governorate | Cairo | Cairo | Qalyubia | (undefined) |
| Area (km²) | 90.996 | 9.1545 | 16.9299 | — |
| HDX reference area (km²) | 91.0131 | 9.1559 | 16.934 | — |
| OSM IoU vs geoBoundaries | 0.6934 | 0.9094 | **null** (no OSM polygon matched) | — |
| Total origins | 1 454 | 147 | 279 | — |
| Valid/network origins | 1 045 (71.87%) | 140 (95.24%) | 217 (77.78%) | — |
| Complete-score origins | 1 045 | 140 | 217 | — |
| Mapped POIs | 1 785 | 253 | **19** | — |
| POI category coverage | 5/5 | 5/5 | **3/5** (no education, no public_transport) | — |
| Population source | WorldPop 2020 | WorldPop 2020 | WorldPop 2020 | — |
| Allocated population | 624 115.83 | 126 177.86 | 53 548.52 | — |
| Unassigned population % | 6.33% | 4.21% | 10.29% | — |
| Mean walkability (valid) | 53.29 | 74.72 | 40.80 | — |
| Mean accessibility dimension | 32.13 | 64.21 | 8.26 | — |
| Isochrone sampling | **sampled** 250/1045 | full | full | — |
| Confidence (repo-stated) | Moderate-High (OSM gaps) | Moderate-High (OSM gaps) | **Low (sparse OSM POIs)** | — |

**Feature coverage differences:**
- `obour_city` has **zero reachable** `education` and `public_transport` POIs across all 279 origins (accessibility summary: `pct_origins_with_access` = 0.0 for both). Its `nearest_education_*` and `nearest_public_transport_*` fields are **100% null**.
- `nasr_city` has 409 origins (28.1%) with null dimension scores (unsnapped to network) and 232 origins with no reachable services.
- `heliopolis` is the most complete (only 7 unsnapped origins) but the smallest (140 valid origins).

**Spatial resolution:** 250 m origin grid (`accessibility.yaml: origins.grid_spacing_m = 250.0`); isochrone edge buffer 35 m; population raster ≈100 m.

**Sampling bias to preserve:** `nasr_city` isochrones were generated from a **deterministic 250-of-1045 sample** (documented in `nasr_city_isochrone_summary.json` and `nasr_city_data_quality.json`), so isochrone-derived features are not complete for nasr_city. `obour_city`'s very low POI density is an **OSM completeness artifact** and must **not** be interpreted as proof that services do not exist in the real world (the `obour_city_data_quality.json` warning says exactly this).

---

## 5. Feature Availability Matrix

Candidate origin-level features (from `{area}_indicator_values.csv`, `{area}_population_by_origin.gpkg`, and accessibility layers), with per-area availability. "Complete" = non-null for valid (`origin_status == valid`) origins.

| Feature | Type | heliopolis | nasr_city | obour_city | Notes |
|---|---|---|---|---|---|
| `acc_band_5m_score`, `acc_band_10m_score`, `acc_band_15m_score` | continuous 0–100 | complete (7 null) | complete (409 null) | complete (62 null) | accessibility sub-indicators |
| `accessibility_score` | continuous 0–100 | complete | complete | complete | dimension score = weighted acc bands |
| `local_real_nodes` | count | complete | complete | complete | network size in 500 m buffer |
| `local_intersections_3plus` | count | complete | complete | complete | connectivity sub-indicator |
| `intersection_density_per_sqkm` | continuous | complete | complete | complete | connectivity sub-indicator |
| `three_way_plus_pct` | % | complete | complete | complete | connectivity sub-indicator |
| `non_dead_end_pct` | % | complete | complete | complete | connectivity sub-indicator |
| `local_physical_length_km` | km | complete | complete | complete | network density sub-indicator |
| `local_network_density_km_per_sqkm` | km/km² | complete | complete | complete | network density sub-indicator |
| `connectivity_score` | continuous 0–100 | complete | complete | complete | dimension score |
| `network_density_score` | continuous 0–100 | complete | complete | complete | dimension score |
| `active_categories_15m` | integer 0–5 | **complete (never null)** | complete | complete | service diversity driver |
| `service_diversity_score` | continuous 0–100 | complete | complete | complete | dimension score |
| `reachable_total_{5,10,15}m` | count | complete | complete | complete | POI reachability |
| `reachable_{cat}_{5,10,15}m` (5 cats) | count | complete | complete | complete (zeros) | category reachability |
| `nearest_{cat}_time_min` / `_dist_m` (5 cats) | continuous | 18–43 null | 717–1080 null | 139–279 null | null ⇔ unreachable |
| `allocated_population` | count | complete | complete | complete | 56/0/9 zeros per area |
| `snap_distance_m` | m | complete (7 null) | complete (409 null) | complete (62 null) | snapping QA |
| `walkability_score` | continuous 0–100 | 7 null | 409 null | 62 null | **derived composite — not a feature** |
| `walkability_class` | categorical | always set (incl. "Incomplete") | always set | always set | derived label |
| isochrone `area_sqkm` (5/10/15 m) | continuous | full | **sampled** | full | polygon feature |
| POI category counts / diversity | count | complete | complete | **sparse (3/5)** | OSM-derived |

**Missing-data policy in force:** `conservative_incomplete` — missing dimensions yield a NaN composite and class "Incomplete"; values are **not** imputed to zero. Any ML preprocessing must respect this: it must **not** silently convert "Incomplete" origins into zeros.

---

## 6. Clustering Feasibility

**Verdict: `READY WITH DATA REQUIREMENTS`.**

**Evidence that clustering is feasible:**
- A single tidy origin-level feature table exists per area (`{area}_indicator_values.csv`, `{area}_population_by_origin.gpkg`) with consistent schemas across the three areas (identical 17-column indicator schema and 41-column allocation schema), enabling pooling or per-area modelling.
- Feature distributions show real spread, not degenerate constants (e.g., per-area dimension averages differ substantially: accessibility 64.21/32.13/8.26; network_density 77.88/77.87/81.09; connectivity 97.19/90.79/96.56).

**Feature-hygiene requirements (must be enforced before clustering):**
1. **Exclude the composite** `walkability_score` (and `walkability_class`) — it is a linear combination of the dimension scores and creates circular, trivially-ranked clusters.
2. **Avoid double-counting.** Sub-indicators are near-perfectly collinear with their own dimension score in several cases, so including both the sub-indicator and its parent dimension score injects redundant variance. Example: for `nasr_city`, `walkability_score` is `+0.93` correlated with `accessibility_score` and `+0.86` with `service_diversity_score`; across all areas the composite is 0.76–0.97 correlated with `accessibility_score` (see §7). Practically: choose **either** the four dimension scores **or** the raw sub-indicators as the clustering backbone, not both.
3. **Drop leaky/derived flags** `is_zero_access_15m`, `is_below_3_pois_15m`, `is_low_acc_score` when clustering — they are rule-based derivatives of the same accessibility signal.
4. **Scaling is mandatory.** Features are on mixed units (% vs counts vs km/km² vs 0–100 scores) and wide ranges (e.g., `local_real_nodes` vs `non_dead_end_pct`). Standardize (z-score) or use min-max; distances in K-Means/GMM/DBSCAN are metric-sensitive.
5. **Spatial dependence is very strong** (see §10): Moran's I on `walkability_score` = **nasr 0.852**, **obour 0.688**, **heliopolis 0.550** (kNN k=8). Clusters will therefore tend to be spatially contiguous; this is expected but must not be over-interpreted as a purely "aspatial" typology.

**Candidate model suitability:**

| Model | Suitability | Rationale (evidence-based) |
|---|---|---|
| **K-Means** | **Recommended (baseline)** | Continuous, largely-complete feature table (1 045 / 140 / 217 valid rows); spherical, equal-variance assumption is a real limitation; requires k selection via Silhouette/Calinski–Harabasz/Davies–Bouldin. |
| **Gaussian Mixture Models** | **Recommended (alternative)** | Allows elliptical, unequal-variance clusters and soft assignment; appropriate given continuous, non-binary features; can model the "Incomplete" origins probabilistically if handled deliberately. |
| **DBSCAN** | **Caution / conditional** | Density-based; **must not be run on geographic coordinates** (it would simply re-derive urban geography). On feature space it is sensitive to scaling and offers no meaningful k; treat only as a robustness check. |

**Aggregation guidance:** cluster at the **origin level** (primary analytical unit). Neighborhood/aggregate clustering is only meaningful if a defensible neighborhood partition is defined — none exists in the repository (boundaries are a single polygon per area), so origin-level is the scientifically honest default. Exclude the unsnapped origins (7/409/62) or model them explicitly; do not treat their nulls as zeros.

**Features to exclude (circular/redundant):** `walkability_score`, `walkability_class`, `score_completeness` as a feature (it is a data-quality descriptor), `missing_dimensions`, `active_weights`, and the three `is_*` equity flags.

---

## 7. Supervised Prediction Feasibility

**Verdict: `NOT YET SCIENTIFICALLY FEASIBLE — VALID TARGET REQUIRED`.**

**No independent, externally observed target variable exists in the repository.** A systematic search of all processed datasets, raw data, summaries, and reports found:
- No pedestrian counts or observed footfall.
- No independently measured walkability, accessibility, or urban-quality index.
- No travel survey, household survey, or mobility observations.
- No observed outcome variables of any kind.

**The only "score" outputs are formula-derived.** The composite is:

`W = 0.40·A + 0.20·C + 0.20·D + 0.20·N`

where A = accessibility, C = connectivity, D = service diversity, N = network density dimension scores (`walkability.yaml`), each itself a deterministic capped-ratio aggregation of sub-indicators under reference thresholds. Empirical correlations confirm the composite carries almost no information beyond its components:

| Area | corr(W, A) | corr(W, C) | corr(W, D) | corr(W, N) | n |
|---|---|---|---|---|---|
| heliopolis | **+0.968** | +0.612 | +0.918 | +0.892 | 140 |
| nasr_city | **+0.932** | +0.710 | +0.864 | +0.806 | 1 045 |
| obour_city | +0.764 | +0.688 | +0.772 | **+0.849** | 217 |

Because `W` is an exact weighted sum of A, C, D, N, **any supervised model trained to predict `W` from its own component features is performing formula reconstruction**, not independent predictive validation. Reporting its R² as evidence of "predicting real-world walkability" would be scientifically invalid.

**Other candidate targets examined and rejected as non-independent:**
- `walkability_class` — discretized `W`; same circularity.
- `is_zero_access_15m` / `is_below_3_pois_15m` / `is_low_acc_score` — rule-derived from the same accessibility signal; predicting them from accessibility features is again reconstruction.
- `allocated_population` — this is an **input** (WorldPop-derived), not an outcome; predicting it from accessibility would be reversed causality and is not a walkability target.

**What would be required to make supervised prediction feasible (not present today):**
1. An **independently observed** pedestrian walkability or footfall measure with defensible spatial alignment to the 250 m origin grid (e.g., audited pedestrian counts, a validated external walkability index, or observed access outcomes).
2. Temporal alignment (observation year comparable to the OSM extract / WorldPop 2020).
3. A licence permitting research use and redistribution of derived features.

Until such a target is acquired and aligned, supervised prediction remains **blocked**. Per the phase constraints, no synthetic labels, no fabricated ground truth, and no relabelling of formula outputs as observed reality will be created.

---

## 8. Explainability Strategy

**Verdict: `READY WITH DATA REQUIREMENTS`.**

Explainability must describe **model behavior**, not establish causation. Appropriate methods given the installed stack:

| Task | Method | Availability | Notes |
|---|---|---|---|
| Clustering | **Cluster profiling** (per-cluster feature means/medians, distributions vs global) | ready | Primary interpretability for K-Means/GMM. |
| Clustering | **PCA** for 2-D visualization of cluster separation | ready (`sklearn`) | Report explained variance; do not over-interpret loadings as causes. |
| Clustering | **UMAP** for non-linear embedding | **NOT installed** | Optional; requires dependency approval. |
| Any model | **Permutation importance** | ready (`sklearn.inspection.permutation_importance`) | Must be computed on spatially held-out data, not on training rows. |
| Any model | **SHAP** (global/local) | **NOT installed** | Optional; requires dependency approval; heavier compute. |
| Any model | **Feature-level explanations** (coefficients / partial dependence / ICE) | partially ready | Partial dependence available via `sklearn`. |

**Requirements:**
- Explanations must be produced on **validation folds**, not the fitting data, to avoid optimistic attribution.
- For clustering, explainability is **descriptive profiling**, not causal claims about the drivers of walkability.
- No SHAP/UMAP results may be reported until those libraries are deliberately added and version-pinned.

---

## 9. External Data Source Assessment

**No external datasets were downloaded or integrated in this phase.** The table below distinguishes (a) sources **already consumed** by the current scoring pipeline from (b) **candidate independent** sources. Availability of candidates is **not asserted** — each would require separate verification before use.

| Source | Dataset | Publisher | Geo coverage | Temporal | Resolution | Licence (as documented) | Access method | Relevant variables | Limitations | Compatibility | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| OpenStreetMap | Roads, POIs, admin polygons | OSM contributors | Global | Live (2026-12-06) | vector | ODbL 1.0 | Overpass/OSMnx (cached) | network, POI categories | **completeness bias** (severe in obour_city) | already native | **Already used** |
| geoBoundaries | EGY ADM2 v6 | geoBoundaries | Egypt | v6 | vector | CC BY 4.0 | file | admin polygons | ADM2 granularity | already native | **Already used** |
| HDX / OCHA COD-AB (+ CAPMAS alignment) | Egypt ADM0–ADM3 | OCHA/CAPMAS | Egypt | v01 (2017-04-21) | vector + P-codes | CC BY-IGO | file (XLSX) | names, P-codes, reference areas | no sub-district census table stored | already native | **Already used** |
| WorldPop | Egypt 2020 Constrained UN-Adj (BSGM, 100 m) | WorldPop (Univ. of Southampton) | Egypt | 2020 | ~100 m | CC BY 4.0 | file (GeoTIFF) + API metadata | population counts (modeled) | **modeled, not census** | already native | **Already used** |
| CAPMAS | District (`qism`/`shiyakha`) census tables | CAPMAS | Egypt | ~2017 | sub-district | government terms (verify) | **not present** | population, households | `README_GAP.md` states no census table is stored | would replace/augment WorldPop | **Candidate — NOT verified/held** |
| GHSL | GHS-POP / built-up (R2023-class) | European Commission JRC | Global | multi-epoch | ~100 m / 1 km | verify (open licence) | download/API | population, built-up, settlement | epoch/definition mismatch to WorldPop 2020 | alternative population source | **Candidate — NOT verified** |
| Sentinel-2 / Sentinel-1 derived indicators | NDVI, imperviousness, built-up proxies | ESA / Copernicus | Global | 2015→ | 10–20 m | Copernicus terms (verify) | download/API | greenness, impervious surface | heavy preprocessing; scene/cloud handling | new feature layer | **Candidate — NOT verified** |
| Official transit datasets (CTA/Cairo Metro, BRT) | GTFS / stop locations | operator (verify) | Cairo metro area | varies | vector | verify | verify | transit stops/frequency | licence/availability unknown | augments `public_transport` | **Candidate — NOT verified** |

**Key scientific caveat:** sources *already used* by the pipeline (OSM, geoBoundaries, HDX/CAPMAS COD-AB, WorldPop) are **not independent** of the current walkability/equity outputs. Using them again to build a "target" would reproduce existing inputs, not provide external validation. Only genuinely independent observation data (e.g., audited pedestrian counts, independent quality-of-life surveys, or verified household/transport microdata) can serve as an external validation signal — and none is currently held.

---

## 10. Leakage and Validation Risks

Concrete risk register, each tied to repository evidence:

| # | Risk | Evidence | Severity | Mitigation |
|---|---|---|---|---|
| R1 | **Target leakage** | Any target built from `W`, dimension scores, or `is_*` flags is a deterministic function of the same features (`walkability.yaml`; correlations 0.76–0.97) | Critical | No supervised target without an independent observation (see §7). |
| R2 | **Feature leakage / circularity** | `walkability_score` = exact weighted mean of A,C,D,N; sub-indicators near-collinear with parents | High | Exclude composite & derived flags; avoid parent+child duplication. |
| R3 | **Spatial autocorrelation** | Moran's I (kNN k=8): nasr 0.852, obour 0.688, heliopolis 0.550 (on `walkability_score`) | High | Spatially blocked validation; do **not** use random splits. |
| R4 | **Train/test spatial contamination** | 250 m origin grid with strong local dependence ⇒ random splits leak across folds | High | **Spatial block cross-validation**; contiguous-block or buffered grouping. |
| R5 | **Temporal mismatch** | OSM live (2026) vs WorldPop **2020** vs HDX 2017 vs isochrone/network snapshots | Medium | Document alignment; treat cross-year joins as approximation. |
| R6 | **Class imbalance (if classification)** | `walkability_class` nasr: Incomplete 409, High 306, Moderate 278, Low 217, Very High 142, Very Low 102; obour has only 4 classes (112/100/62/5) | Medium | Stratify; report per-class metrics; small classes unstable. |
| R7 | **Small sample size** | heliopolis 140 valid origins; obour 217; nasr 1 045. Only **3 areas** total ⇒ at most 3 leave-one-area-out folds | High | Treat heliopolis/obour as small-n; report uncertainty; avoid high-capacity models. |
| R8 | **Geographic transferability** | areal means differ hugely (walkability 74.72/53.29/40.80; accessibility 64.21/32.13/8.26); different governorates & urban form | High | Test transfer explicitly via **leave-one-area-out**; expect failure to generalize. |
| R9 | **OSM completeness bias** | obour_city: 19 POIs, 3/5 categories, accessibility mean 8.26; source warning states scores may under-represent reality | Critical (obour) | Report data-quality warnings with every result; never equate missing with non-existent. |
| R10 | **Population uncertainty** | WorldPop 2020 is **modeled** (RF dasymetric), not census; unassigned 4.21%/6.33%/10.29%; 56 zeros (nasr) | Medium–High | Propagate uncertainty; do not over-weight population-derived targets. |
| R11 | **Reproducibility** | Deterministic pipelines + configs exist; but isochrones sampled for nasr; no model-artifact versioning yet | Medium | Pin configs/versions; hash inputs; version models & preprocessors. |
| R12 | **Validation hygiene** | No held-out protocol defined for ML | High | Never tune and report on the same data; separate tune/validate/report partitions. |

**Recommended validation strategy (in priority order):**
1. **Spatial block cross-validation** (contiguous spatial blocks; buffered to prevent adjacency leakage) for any within-area model.
2. **Leave-one-area-out** (LOAO) across `heliopolis`/`nasr_city`/`obour_city` to test geographic transferability — with the explicit expectation that 3 folds is a weak test.
3. **Independent external validation** — only possible if an external observation dataset is acquired; currently unavailable.
4. **Random train/test splitting must not be used** for spatial prediction.

---

## 11. Recommended ML Architecture

**No directories were created and no application code was modified.** This section describes a minimal, evidence-aligned target design that reuses existing scaffolding.

**Existing scaffolding observed (do not duplicate):**
- `geospatial/` packages: `accessibility/`, `clustering/` (**placeholder `__init__.py`** — genuinely planned), `config/`, `data_collection/`, `equity/`, `isochrones/`, `network_analysis/`, `preprocessing/`, `scoring/`, `utils/`, `visualization/`.
- Pipeline entrypoints: `scripts/run_phase{2,3,4,5}_pipeline.py`; tests `tests/test_phase{2,3,4,5}_pipeline.py`.
- Backend: `backend/app/api/v1/router.py` (includes `health`, `areas`), `endpoints/`, `services/{data_loader,gpkg_parser}.py`, `schemas/{areas,common}.py`, `core/config.py` (`DATA_DIR`, `STUDY_AREAS_CONFIG`, `WALKABILITY_CONFIG`), `db/`, `models/`, `repositories/`, `tasks/celery_app.py`.
- Frontend: Next.js app-router pages + `features/*Client.tsx`, `hooks/useApiQueries.ts`, `services/api.ts` (typed fetch to `/api/v1/...`), `lib/map/*`.

**Proposed responsibilities (evaluate, not implement):**

| Component | Layer | Responsibility |
|---|---|---|
| `geospatial/clustering/` (exists as placeholder) | geospatial pipeline | Feature assembly for clustering, scaling, k selection, cluster assignment output. |
| `geospatial/ml/` *(proposed)* | geospatial pipeline | Supervised training/eval **only if** an independent target exists; otherwise remains empty. |
| `geospatial/models/` *(proposed)* or `geospatial/ml/models.py` | geospatial pipeline | Model definitions & hyper-parameter search spaces. |
| `geospatial/evaluation/` *(proposed)* | geospatial pipeline | Spatial block CV, LOAO, metrics (Silhouette, DB, CH, MAE/RMSE/R²). |
| `scripts/run_phase8_pipeline.py` *(proposed)* | pipeline entrypoint | Orchestration consistent with existing `run_phaseN_pipeline.py` pattern. |
| `backend/app/services/ml/` *(proposed)* | backend | **Read-only** serving of precomputed ML artifacts (mirrors `data_loader.py` read-only pattern). |
| `backend/app/api/v1/` (exists) | backend | New versioned endpoint(s) under `/api/v1/areas/{area_id}/…` for ML results. |

**Design principles grounded in the existing code:**
- **ML is an additive analytical layer, not a replacement.** The Phase 3–5 outputs, configs, weights, and `LAYER_SPECS` remain authoritative and unchanged. ML outputs must live in **separate files/columns** (e.g., `{area}_cluster_assignments.gpkg`) and must never overwrite walkability/equity outputs.
- **Backend stays read-only.** `DataService` reads processed artifacts directly; ML serving should follow the same pattern (precomputed artifacts on disk, no live model inference in the request path unless later justified).
- **API stays versioned and consistent.** Extend the existing `/api/v1` router and the `areas` prefix; mirror the existing response/error schema conventions (`AreaNotFoundError`, `DatasetMissingError`, 404/409/503).
- **Frontend consumes via the existing typed client** (`services/api.ts` + `hooks/useApiQueries.ts`); ML results surface as additional layers/panels, consistent with the map `layerSpecs`.
- **Artifact versioning:** version models + preprocessors together (a monotonically versioned bundle holding: feature list, scaler parameters, model parameters, training config hash, input dataset checksums, and library versions). Keep them out of the Python package (data dir or a `models/` artifact dir), and record the config hash of `walkability.yaml`/`accessibility.yaml`/`study_areas.yaml` used.
- **No unnecessary infrastructure:** no new database, queue, or service is required for a first clustering deliverable; reuse `Celery` only if a long-running job is introduced later.

---

## 12. Model Selection Matrix

### 12.1 Clustering

| Model | When appropriate | Key hyper-parameters | Advantages | Limitations | Evaluation |
|---|---|---|---|---|---|
| **K-Means** | Continuous, z-scaled features; roughly convex clusters expected | `k`, `n_init`, `init` | Simple, fast, deterministic with fixed seed | Assumes spherical/equal-variance; sensitive to scaling & outliers; forces every point into a cluster | Silhouette ↑, Calinski–Harabasz ↑, Davies–Bouldin ↓ |
| **Gaussian Mixture (GMM)** | Continuous features; allow elliptical, unequal-variance clusters; soft membership | `n_components`, `covariance_type`, `reg_covar` | Flexible covariance; probabilistic assignment; BIC/AIC for k | Assumes Gaussianity; can overfit small-n (heliopolis 140) | BIC/AIC; Silhouette (hard labels) |
| **DBSCAN** | Meaningful density structure in **feature space**; outliers expected | `eps`, `min_samples` | Finds arbitrary shapes; labels noise; no k | Very sensitive to scaling & `eps`; poor in high-dim; must not be run on raw coordinates | Silhouette (excl. noise), noise fraction, stability |

**Selection guidance:** start with **K-Means** and **GMM** (report both), choose `k` using multiple indices plus domain interpretability, and use **DBSCAN** only as a robustness/outlier check. Do not select a model because it is popular.

### 12.2 Regression — **conditional only** (requires an independent target; currently absent)

| Model | Role | Notes |
|---|---|---|
| **Dummy Regressor** | Mandatory baseline | Establishes naïve benchmark (mean/median). |
| **Ridge Regression** | Linear baseline | Interpretable; regularizes collinear features. |
| **Random Forest Regressor** | Non-linear baseline | Handles mixed scales; feature importance. |
| **HistGradientBoosting Regressor** | Strong tabular model | Available in `sklearn`; fast; robust to scaling. |
| **XGBoost** | Optional candidate | **Not installed**; would require dependency approval. |

> These rows are **provisional**. They must not be exercised until a valid independent target replaces the formula-derived composite.

### 12.3 Evaluation metrics — appropriateness and limitations

| Metric | Task | Appropriate when | Limitations |
|---|---|---|---|
| **Silhouette Score** | Clustering | Compact, separated clusters; comparable scaling | Biased toward convex clusters; penalized in high dimensions |
| **Davies–Bouldin Index** | Clustering | Comparing partitions | Lower is better; sensitive to scaling |
| **Calinski–Harabasz Index** | Clustering | Comparing `k` | Favours convex clusters; unbounded |
| **MAE** | Regression | Robust, unit-interpretable error | Less sensitive to large errors |
| **RMSE** | Regression | Penalize large errors | Scale-dependent; outlier-sensitive |
| **R²** | Regression | Relative fit; **must be reported on spatially held-out data** | Can be negative out-of-sample; misleading on small-n |
| **Spatial validation results** | Both | Mandatory for spatial prediction | Requires block/LOAO design; few folds (3 areas) ⇒ high variance |

**Absolute requirement:** tuning, validation, and final reporting must use **separate** data partitions. Random splitting is disallowed for spatial prediction (see §10).

---

## 13. Phase 8.1–8.9 Implementation Roadmap

Proposed, subject to review and approval. Each phase is scoped to be independently reviewable and to preserve the scientific baseline.

| Sub-phase | Objective | Primary inputs | Output (proposed, not created) | Guardrails |
|---|---|---|---|---|
| **8.1** | Feature-matrix construction & hygiene | `{area}_indicator_values.csv`, `{area}_population_by_origin.gpkg` | Feature spec doc + tidy feature table spec | Exclude composite & derived flags; document scaling |
| **8.2** | Data-quality & missingness audit for ML | Phase 4/5 data-quality JSONs | Missingness report per area | Respect `conservative_incomplete`; no zero-imputation |
| **8.3** | Spatial validation design | `origins.gpkg`, Moran's I evidence | Documented spatial block CV + LOAO scheme | No random splits |
| **8.4** | Unsupervised clustering (K-Means, GMM, DBSCAN) | 8.1 feature table | `{area}_cluster_assignments.*` (separate artifact) | Scale features; report ≥2 models |
| **8.5** | Cluster validation & profiling | 8.4 outputs | Silhouette/DB/CH + cluster profiles | Explainability = description, not causation |
| **8.6** | Explainability (permutation importance, PCA, profiling) | 8.4/8.5 | XAI report | Compute on held-out folds; SHAP/UMAP only if approved |
| **8.7** | Supervised prediction **gate** | External target (if acquired) | Decision doc: proceed or `BLOCKED` | Do not reconstruct `W` |
| **8.8** | External data acquisition (**only if approved**) | CAPMAS/GHSL/Sentinel/transit | Verified source assessment → integration | No download without explicit approval & licence check |
| **8.9** | Serving & documentation | 8.4–8.6 artifacts | Read-only API surface + docs | Backend read-only; versioned artifacts; baseline untouched |

---

## 14. Blockers and Missing Data

| # | Blocker / gap | Impacted task | Status | Required to unblock |
|---|---|---|---|---|
| B1 | **No independent observed target** | Supervised prediction | **Blocking** | Acquire an independent walkability/footfall/access-outcome dataset with spatial+temporal alignment |
| B2 | **`obour_city` OSM POI sparsity** (19 POIs, 3/5 categories) | Any obour ML result | **Blocking for obour confidence** | Additional POI data source or explicit low-confidence labelling |
| B3 | **`obour_city_nuca` boundary pending** | Any 4th study area | Deferred (by design) | Official GOPP/NUCA GIS boundary verification |
| B4 | **`nasr_city` isochrones sampled** (250/1045) | Isochrone-derived features | Known limitation | Full-isochrone regeneration if isochrone features are used |
| B5 | **Small-n areas** (heliopolis 140, obour 217) | Model stability | Known limitation | Careful CV; low-capacity models; uncertainty reporting |
| B6 | **SHAP / UMAP / xgboost not installed** | Optional XAI/model candidates | Deferred | Explicit dependency decision (no install performed here) |
| B7 | **No census microdata** (`README_GAP.md`) | Population-derived targets | Known gap | CAPMAS sub-district tables (licence verification) |
| B8 | **No ML artifact versioning scheme** | Reproducibility | Not yet implemented | Define model/preprocessor versioning before 8.9 |

---

## 15. Final Readiness Verdict

| Scope | Verdict | Basis |
|---|---|---|
| **Repository / Git readiness** | **READY** | Clean, synchronized `main` at `4f1a736`; safe branch `feat/phase8-machine-learning` created; no changes discarded. |
| **Unsupervised Clustering** | **READY WITH DATA REQUIREMENTS** | Origin-level features complete for valid origins; requires feature-hygiene (exclude composite/derived flags), scaling, and spatially-aware validation; limited by small-n areas and OSM bias. |
| **Supervised Prediction** | **NOT YET SCIENTIFICALLY FEASIBLE — VALID TARGET REQUIRED** | No independent observed target exists; the composite `W` is a deterministic function of its own components (corr 0.76–0.97), so any model of `W` would be formula reconstruction. |
| **Explainable ML** | **READY WITH DATA REQUIREMENTS** | Permutation importance + cluster profiling + PCA feasible with `scikit-learn 1.9.1`; SHAP/UMAP require dependency approval. |
| **External data (independent validation)** | **BLOCKED** | No independent observation dataset is held; candidate sources are unverified and not downloaded. |

**Overall Phase 8.0 verdict: `READY WITH DATA REQUIREMENTS`.**

The project can begin **unsupervised clustering** and **explainable ML** on existing data once feature hygiene and spatial validation design (Phase 8.1–8.6) are approved. **Supervised prediction must not proceed** until a valid independent target is acquired — it is currently `NOT YET SCIENTIFICALLY FEASIBLE — VALID TARGET REQUIRED`. The existing scientific baseline (weights, formulas, accessibility, population allocation, and all Phase 2–5 outputs) was preserved exactly; no models were trained, no clusters or predictions were generated, no external data was downloaded, and no datasets or application code were modified.

---

### Appendix A — Exact files inspected (read-only)

**Git/meta:** `.git` state via `git status/branch/log/fetch/merge-base`.

**Configuration:** `geospatial/config/study_areas.yaml`, `geospatial/config/walkability.yaml`, `geospatial/config/accessibility.yaml`, `geospatial/config/equity.yaml`, `geospatial/config/osm_tags.yaml`, `geospatial/config/loader.py`, `geospatial/requirements.txt`.

**Documentation:** `docs/methodology/accessibility_and_isochrones.md`, `docs/methodology/walkability_scoring.md`, `docs/methodology/equity_analysis.md`, `docs/methodology/data_sources.md`, `docs/api/rest_api_reference.md`, `data/README.md`, `data/raw/population/README_GAP.md`.

**Geospatial code (structure + placeholders):** `geospatial/clustering/__init__.py`, and package listing of `geospatial/{accessibility,data_collection,equity,isochrones,network_analysis,preprocessing,scoring,utils,visualization}/`; `scripts/run_phase{2,3,4,5}_pipeline.py` (existence); `tests/test_phase{2,3,4,5}_pipeline.py` (existence).

**Backend:** `backend/app/api/v1/router.py`, `backend/app/api/v1/endpoints/areas.py`, `backend/app/services/data_loader.py`, `backend/app/services/gpkg_parser.py` (referenced), `backend/app/core/config.py`, `backend/app/schemas/areas.py` (referenced), `backend/app/schemas/common.py` (referenced), `backend/app/tasks/celery_app.py` (existence).

**Frontend:** `frontend/services/api.ts`, `frontend/hooks/useApiQueries.ts`, `frontend/lib/map/layerSpecs.ts` (existence), `frontend/app/*` & `frontend/features/*` (existence).

**Datasets read (schemas/counts/values):** all `.gpkg` under `data/{processed,interim,raw}/**`; all `.geojson` under `data/**`; all `.csv` under `data/processed/**` and `data/reports/**`; all summary/metadata `.json` under `data/processed/**` and `data/reports/walkability/**`; `data/raw/population/worldpop/egy_ppp_2020_UNadj_constrained_metadata.json`; GraphML files enumerated (not parsed).

### Appendix B — Evidence highlights

- Weights: `geospatial/config/walkability.yaml` lines 3–7, 55 (policy), 57–93 (classifications/scenarios).
- Formula-driven composite confirmed by correlations (§7 table) and by `walkability_score` being produced in `geospatial/scoring/` (`composite.py`, `dimensions.py`, `normalization.py`).
- Spatial dependence: Moran's I (kNN k=8) computed from `{area}_origins.gpkg` geometry + `walkability_score`.
- Coverage/missingness: from `{area}_indicator_values.csv` and `{area}_population_allocation.csv` null counts.
- OSM bias: `{area}_data_quality.json` warnings (esp. `obour_city`).
- Population provenance: `egy_ppp_2020_UNadj_constrained_metadata.json` (`modeled_or_census: "Modeled …"`, CC BY 4.0, 2020).
