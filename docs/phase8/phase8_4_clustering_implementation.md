# Phase 8.4 — Exploratory Unsupervised Clustering

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt
**Phase:** 8.4 — exploratory clustering (no validated classification)
**Status:** implementation complete; **not executed** (see §11)

> **Execution statement.** No scripts, pipelines, notebooks, tests or terminal commands
> were executed while producing this phase. Everything below is the result of **static
> source inspection**, the **existing Phase 8.1 / 8.2 / 8.3.1 artifacts**, or **explicit
> design decisions** encoded in the new module. Nothing here is presented as
> runtime-verified. Where a statement depends on running code it is tagged
> `requires_manual_runtime_verification`.

## Evidence tags

| Tag | Meaning |
| --- | --- |
| `verified_by_source_inspection` | Read directly from the named source file(s). |
| `from_existing_report` | Taken from a previously generated Phase 8.1 / 8.2 / 8.3.1 artifact. |
| `design_decision` | A documented choice made by this phase's implementation. |
| `requires_manual_runtime_verification` | Cannot be confirmed without running the utilities. |

---

## 1. Scope and guardrails

Phase 8.4 produces **exploratory** origin groupings from the Phase 8.1 feature matrices.
It is intentionally conservative:

- **Read-only inputs.** The Phase 8.1 matrices and every Phase 2–8.3 artifact remain
  untouched. Scaling is fit in memory only and is never written back.
- **No target, no coordinates.** `walkability_score` (and every other forbidden/derived
  column, per Phase 8.1 `FORBIDDEN_FEATURE_COLUMNS`) can never enter a profile. Latitude /
  longitude are never clustering features.
- **Two separate profiles.** Dimension-level and indicator-level clustering are completely
  independent workflows and are never merged.
- **Study areas are never combined.** Each area is clustered on its own population.
- **No silent imputation, no silent removal.** Origins with a missing or non-finite feature
  value are **excluded and documented**, never filled and never dropped without a reason.
- **No irreversible feature selection.** The original 4-feature / 11-feature baselines are
  always preserved; dependency-aware variants are optional and separated.
- **Internal metrics are not proof.** Silhouette / Calinski-Harabasz / Davies-Bouldin
  describe the geometry of a *given* partition only. They do not demonstrate geographic
  independence, significance, or scientific validity. **Clustering does not eliminate
  spatial autocorrelation** — spatial stability and validation belong to **Phase 8.5**.

**Out of scope (not implemented here):** Phase 8.5 validation/profiling, Phase 8.6
explainability, Phase 8.7 supervised prediction, Phase 8.8 external data integration.

---

## 2. Pipeline architecture

`design_decision`, `verified_by_source_inspection`.

```
                  data/processed/ml/{area}_{dimension|indicator}_features.csv   (Phase 8.1, read-only)
                                   │
                    (per study area, per profile — never merged)
                                   ▼
              ┌────────────── preprocess_profile() ──────────────┐
              │ 1. select profile features (baseline or variant) │
              │ 2. validate columns / uniqueness / forbidden /   │
              │    numeric dtype                                 │
              │ 3. enumerate unprocessable rows (NaN / ±inf)     │
              │    → excluded + documented, never imputed        │
              │ 4. fit scaler on retained origins only           │
              │ 5. emit scaled matrix with origin_id preserved   │
              └──────────────────────────────────────────────────┘
                                   ▼
              ┌──────── evaluate_candidate_configs() ────────────┐
              │ K-Means        k ∈ {2..6}                        │
              │ Agglomerative  k ∈ {2..6}                        │
              │ (DBSCAN — opt-in only)                           │
              │ → per-candidate labels + internal metrics        │
              │   (invalid configurations recorded, not raised)  │
              └──────────────────────────────────────────────────┘
                                   ▼
              ┌─────────── select_configuration() ──────────────┐
              │ feasibility filter → parsimony rule (see §6)     │
              │ never "highest metric wins"                      │
              └──────────────────────────────────────────────────┘
                                   ▼
              ┌──── write_profile_outputs() (per area/profile) ──┐
              │ data/processed/ml/phase8_4/{area}/{profile}/     │
              │   clusters, candidate metrics, size summary,     │
              │   feature↔cluster map, preprocessing/selection/  │
              │   summary JSON (see §8)                          │
              └──────────────────────────────────────────────────┘
                                   ▼
                    data/processed/ml/phase8_4/phase8_4_summary.json
```

Core module: `geospatial/clustering/unsupervised_clustering.py`
CLI runner: `scripts/run_phase8_4_clustering.py`
Tests: `tests/test_phase8_4_clustering.py` (authored, **not run**)

---

## 3. Input matrices and eligibility rules

`verified_by_source_inspection`, `from_existing_report`.

Phase 8.1 writes four artifacts per active study area under `data/processed/ml/`:

| Artifact | Purpose | Used by Phase 8.4 |
| --- | --- | --- |
| `{area}_dimension_features.csv` | `origin_id` + the four dimension scores | **yes** (dimension profile) |
| `{area}_indicator_features.csv` | `origin_id` + the eleven indicators | **yes** (indicator profile) |
| `{area}_feature_metadata.csv` | eligibility + per-profile inclusion flags + context columns | cross-check only (§3.2) |
| `{area}_feature_quality.json` | Phase 8.1 quality payload | reference only |

### 3.1 Eligibility rules (inherited, unchanged)

- Only origins marked `eligibility_status == "eligible"` in the Phase 8.1 metadata are in
  the eligible cohort.
- Each profile has its **own independent completeness gate**:
  `included_in_dimension_matrix` and `included_in_indicator_matrix`. An origin complete in
  one profile is included there even if incomplete in the other.
- Phase 8.4 therefore clusters **exactly the rows shipped in the profile matrix** and does
  not re-derive or widen the cohort.

### 3.2 Profile-cohort cross-check

`load_profile_cohort_ids()` reads the Phase 8.1 metadata and returns the ids the profile
gate marked as included. `_cohort_check()` compares that set against the matrix's origin
ids and records `matched / unexpected_origins / missing_from_matrix` in
`phase8_4_summary.json`. This is **informational** and never silently deletes or admits an
origin: if the metadata file is unavailable the check is simply recorded as
`{"available": false}`.

### 3.3 Study areas

| Study area | Origin ids | Notes |
| --- | --- | --- |
| Heliopolis | EG0128 | small eligible sample |
| Nasr City | EG0126 + EG0127 | isochrone coverage limited |
| Obour City | EG1413 only | low POI inventory |

`obour_city_nuca` is **rejected** by the Phase 8.1 allowlist (`ALLOWED_STUDY_AREAS`) and can
never be processed. Study areas are clustered separately; origins from different areas are
never pooled.

---

## 4. Feature profiles and their separation

`verified_by_source_inspection`.

| Profile | Key | Features | Count |
| --- | --- | --- | --- |
| Dimension-level | `dimension` / `dimension_level` | `accessibility_score`, `connectivity_score`, `service_diversity_score`, `network_density_score` | 4 |
| Indicator-level | `indicator` / `indicator_level` | `acc_band_5m_score`, `acc_band_10m_score`, `acc_band_15m_score`, `local_real_nodes`, `local_intersections_3plus`, `intersection_density_per_sqkm`, `three_way_plus_pct`, `non_dead_end_pct`, `local_physical_length_km`, `local_network_density_km_per_sqkm`, `active_categories_15m` | 11 |

The two sets are disjoint (`verified_by_source_inspection` of `DIMENSION_FEATURES` /
`INDICATOR_FEATURES`), so a dimension score and its indicators never appear together in one
matrix. Phase 8.4 keeps them as **two independent workflows** and writes them to separate
directories; a test asserts the feature sets never overlap.

---

## 5. Preprocessing decisions

`design_decision`.

1. **Column / dtype / uniqueness validation** reuses the Phase 8.1 reuse helpers
   (`validate_required_columns`, `assert_unique_origin_ids`, `assert_no_forbidden_columns`)
   plus a numeric-dtype check. A missing/renamed feature is a hard error (`PreprocessingError`).
2. **Unprocessable rows are enumerated, not imputed.** Any row with a NaN or ±inf in a
   selected feature is excluded and written to the preprocessing metadata with an explicit
   `reason` and `action`. If *every* row is unprocessable the run raises
   `InsufficientSamplesError` rather than silently continuing.
3. **Documented scaling strategy.**
   - Default: **StandardScaler** (z-score: subtract per-feature mean, divide by per-feature
     standard deviation).
   - Documented alternative: **RobustScaler** (subtract median, divide by IQR), selected via
     `--scaler robust`.
   - Only transformers already available in the environment are used; availability is
     reported by `check_scaler_availability()` / `available_scalers()` and **no dependency is
     installed**.
4. **Fit separately per study area and profile.** `preprocess_profile()` is called once per
   (area, profile, variant); the scaler is fit on that call's retained origins only, so no
   statistic leaks across areas or profiles.
5. **Metadata is persisted.** Feature names, scaler name, per-feature centre/scale statistics,
   input/retained/excluded counts and the excluded-row records are written to
   `{area}_{profile}_preprocessing.json`.
6. **Inputs are never modified.** The loaded DataFrame is copied for selection; the original
   CSVs are only read.

---

## 6. Candidate algorithms, parameter ranges and recommendation

`design_decision`.

### 6.1 Algorithms (existing dependencies only)

| Algorithm | Key | Parameters evaluated |
| --- | --- | --- |
| K-Means | `kmeans` | `n_clusters = k ∈ {2,3,4,5,6}`; `random_state = --seed`; `n_init = 10` |
| Agglomerative | `agglomerative` | `n_clusters = k ∈ {2,3,4,5,6}`; `linkage = ward` |
| DBSCAN | `dbscan` | **opt-in** (`--include-dbscan`); `eps` from the k-th nearest-neighbour distance percentile, `min_samples = 4` |

K-Means and Agglomerative are the defaults. **DBSCAN is supported but not enabled by
default** because its `eps` / `min_samples` cannot be chosen for these small,
spatially-correlated, already-scaled datasets without introducing arbitrary assumptions.
When enabled, `estimate_dbscan_eps()` derives `eps` from the data (k-NN distance percentile,
default 90th) — a documented heuristic only.

### 6.2 Cluster-count bounds

Every requested `k` is validated against the number of processed origins. `k ≥ n_samples`
is a structural impossibility and is recorded as an invalid candidate (never silently
clamped). The candidate range is bounded by `min_samples_for_clustering` (default 10) and
`max_interpretable_clusters` (default 5) for feasibility.

### 6.3 Recommendation rule (never "highest metric wins")

Candidates are first filtered to **feasible** partitions:

- a computable silhouette;
- ≥ `min_cluster_size` (default 2) samples in every non-noise cluster;
- between 2 and `max_interpretable_clusters` (default 5) clusters;
- a noise fraction ≤ `noise_heavy_fraction` (default 0.30).

Among feasible candidates the recommended configuration is the **most parsimonious** one
(fewest clusters) whose silhouette is within `selection_silhouette_tolerance` (default 0.02)
of the best observed silhouette; remaining ties break on higher Calinski-Harabasz, then
lower Davies-Bouldin, then fewer clusters. This is a transparent convention, **not** a claim
of validity, and the **full candidate metric table is always written** so a human can
override the recommendation.

---

## 7. Internal evaluation and its limitations

`design_decision`.

For every candidate the pipeline records: `n_clusters`, cluster-size distribution,
`min_cluster_size`, `max_cluster_size`, `n_noise`, `noise_fraction`, and — where
mathematically defined — **Silhouette**, **Calinski-Harabasz** and **Davies-Bouldin**.
Silhouette and Calinski-Harabasz are computed on non-noise samples; all three are wrapped so
an undefined metric becomes `null` with a `metric_notes` explanation instead of crashing.

Invalid configurations are **handled safely and recorded**, not raised:

| Situation | Recorded outcome |
| --- | --- |
| One resulting cluster | `valid = false`, `invalid_reason` "fewer than two non-noise clusters" |
| Every sample its own cluster | `valid = false`, `invalid_reason` "degenerate partition…" |
| Empty input | `valid = false`, `invalid_reason` "no samples to cluster" |
| `k ≥ n_samples` | `valid = false`, `invalid_reason` from the structural check |
| Noise-heavy DBSCAN | feasible gate fails on `noise_fraction`; metrics computed on non-noise |
| Insufficient samples | `InsufficientSamplesError` before any fitting |

**Limitation statement.** Internal metrics measure geometric compactness / separation of a
single partition. They are **not** evidence of geographic independence, statistical
significance, or scientific validity, and they are not comparable across study areas with
different sample sizes.

---

## 8. Dependency-aware considerations

`from_existing_report` (Phase 8.2 correlation + Phase 8.3.1 dependency audit).

The module records these findings verbatim in `KNOWN_FEATURE_DEPENDENCIES` so redundant
features are never presented as independent information:

| Group | Features | Relationship | Action here |
| --- | --- | --- | --- |
| A | `intersection_density_per_sqkm`, `local_intersections_3plus` | exact constant-scale transform (shared fixed 500 m buffer area, r ≈ 1.0) | retained in baseline; recorded, not dropped |
| B | `local_network_density_km_per_sqkm`, `local_physical_length_km` | exact constant-scale transform (r ≈ 1.0) | retained in baseline; recorded, not dropped |
| C | `three_way_plus_pct`, `non_dead_end_pct` | strongly related street-topology shares | retained in baseline; recorded, not dropped |
| D | `acc_band_15m_score`, `active_categories_15m` | overlapping accessibility information; 15 m bands are nested (5 m ≤ 10 m ≤ 15 m) | retained in baseline; recorded, not dropped |

`active_categories_15m` low cardinality in Nasr City is treated as a structural property of
the data range, **not** a data-quality error.

**Sensitivity variants (optional, separated, documented).** `DEPENDENCY_SENSITIVITY_VARIANTS`
defines variants that remove *exactly* the documented features and never overwrite the
baseline. They are **disabled by default**; when enabled via `--sensitivity-variants` their
outputs live under `.../variants/<variant>/`. **No feature-selection decision in this phase
is irreversible.**

| Variant | Profile | Excludes |
| --- | --- | --- |
| `baseline` | indicator | — (always preserved) |
| `no_area_constant_scale_duplicates` | indicator | `intersection_density_per_sqkm`, `local_network_density_km_per_sqkm` |
| `no_topology_redundancy` | indicator | `three_way_plus_pct` |
| `no_accessibility_overlap` | indicator | `acc_band_15m_score` |

---

## 9. Output schemas and locations

`design_decision`.

Root: `data/processed/ml/phase8_4/` (override with `--output-dir`).

```
data/processed/ml/phase8_4/
├── phase8_4_summary.json                       # cross-area summary (§9.1)
└── {area}/
    └── {profile_label}/                        # dimension_level | indicator_level
        ├── {area}_{label}_clusters.csv
        ├── {area}_{label}_candidate_metrics.csv
        ├── {area}_{label}_cluster_size_summary.csv
        ├── {area}_{label}_feature_cluster_map.csv
        ├── {area}_{label}_feature_input_map.csv
        ├── {area}_{label}_preprocessing.json
        ├── {area}_{label}_selection.json
        ├── {area}_{label}_summary.json
        └── variants/{variant}/…                 # only when a variant is enabled
            └── {area}_{label}_{variant}_*.csv|json
```

### 9.1 File schemas

| File | Columns / keys |
| --- | --- |
| `*_clusters.csv` | `origin_id`, `cluster_label` (int; `-1` = noise/unclustered), `is_noise` |
| `*_candidate_metrics.csv` | `algorithm`, `n_clusters_param`, `n_clusters`, `n_samples`, `n_noise`, `noise_fraction`, `min_cluster_size`, `max_cluster_size`, `silhouette`, `calinski_harabasz`, `davies_bouldin`, `valid`, `feasible`, `invalid_reason`, `metric_notes`, `random_seed` |
| `*_cluster_size_summary.csv` | `cluster_label`, `is_noise`, `n_origins`, `fraction` |
| `*_feature_cluster_map.csv` | `profile`, `feature`, `cluster_label`, `is_noise`, `n_origins`, `mean_raw`, `std_raw`, `mean_scaled`, `std_scaled` |
| `*_feature_input_map.csv` | `profile`, `feature`, `is_clustering_input`, `is_baseline_feature` |
| `*_preprocessing.json` | profile/variant, `feature_names`, `scaler` + description, `n_input_rows`, `n_retained_rows`, `n_excluded_rows`, `excluded_rows[]`, `imputation`, `scaler_statistics`, `origin_ids_preserved` |
| `*_selection.json` | profile/variant, `feature_names`, `selection` (rule, rationale, ranking), `recommended_configuration`, full `candidate_metrics`, `random_seed`, `reproducibility` |
| `*_summary.json` | phase, area, profile, variant, feature list, origin counts, candidate counts, `recommended_configuration`, `selection_rule`, `known_feature_dependencies`, `exploratory_caveats`, `config`, `reproducibility`, `interpretation` |
| `phase8_4_summary.json` | phase, profile separation note, scaling, algorithms, `candidate_k_values`, `selection_rule`, dependencies + variants, `exploratory_caveats`, `spatial_note`, `config`, `reproducibility`, per-area `{cohort_check, variants}` |

Every `*_summary.json` and the cross-area summary embed an explicit `interpretation` string
stating that these are **exploratory** results, not validated classifications, and that
clustering does not remove spatial autocorrelation.

---

## 10. Known data limitations (must be preserved)

`from_existing_report`.

- **Heliopolis:** only **140** eligible origins. Treat the resulting clusters as
  **exploratory**; do not assume they generalise to larger areas.
- **Nasr City:** isochrone coverage is limited to **250 of 1,045** eligible origins. Do not
  overstate accessibility completeness.
- **Obour City:** only **19** mapped POIs across **3 of 5** categories, and the active
  boundary is **EG1413 only**. Low observed accessibility **cannot** be interpreted as proof
  of real-world service absence (incomplete OSM ≠ service absence).
- **Spatial dependence is not addressed here.** Phase 8.0 documents strong spatial
  autocorrelation in the deterministic Walkability score (Moran's I ≈ 0.55–0.85). Phase 8.4
  clustering **does not eliminate** spatial autocorrelation; origin-level results remain
  spatially correlated by construction. Spatial stability and validation are **Phase 8.5**.

These caveats are stored in `EXPLORATORY_CAVEATS` and written into every area summary.

---

## 11. How to execute the pipeline manually

`requires_manual_runtime_verification`. The commands below were **not** run while producing
this phase. Environment: the geospatial virtual environment
`geospatial/.venv/Scripts/python.exe` (scikit-learn is already a declared dependency).

Run everything (all areas, both profiles, baseline only):

```powershell
cd "d:\My Projects\15-Minute City Walkability & Equity Scorer – Egypt"
geospatial/.venv/Scripts/python.exe scripts/run_phase8_4_clustering.py
```

A single area:

```powershell
geospatial/.venv/Scripts/python.exe scripts/run_phase8_4_clustering.py --area heliopolis
```

Reproducible seed, robust scaling, restricted cluster range:

```powershell
geospatial/.venv/Scripts/python.exe scripts/run_phase8_4_clustering.py --seed 42 --scaler robust --k-values 2,3,4
```

Enable DBSCAN and a separated sensitivity variant:

```powershell
geospatial/.venv/Scripts/python.exe scripts/run_phase8_4_clustering.py --include-dbscan --sensitivity-variants no_topology_redundancy
```

Custom output directory:

```powershell
geospatial/.venv/Scripts/python.exe scripts/run_phase8_4_clustering.py --output-dir data/processed/ml/phase8_4
```

Run the focused tests (authored, not executed in this phase):

```powershell
geospatial/.venv/Scripts/python.exe -m pytest tests/test_phase8_4_clustering.py -q
```

Logs are written to `data/reports/phase8/phase8_4_clustering.log`.

---

## 12. Execution status

- Implementation: **complete** — module, runner, tests and this document were written.
- Execution: **not performed**. No script, pipeline, notebook, test or terminal command was
  run. All behavioural statements are `design_decision` or `requires_manual_runtime_verification`.
- No Phase 2–8.3 artifact was modified; Phase 8.4 writes only under
  `data/processed/ml/phase8_4/` (or the `--output-dir` given).
