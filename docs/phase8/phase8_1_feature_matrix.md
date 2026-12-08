# Phase 8.1 — ML Feature Matrix Construction & Feature Hygiene

> **Scope guardrail:** This phase only *prepares features*. It does **not** train
> clustering models, does **not** generate cluster assignments, does **not**
> perform supervised prediction, and does **not** change the existing
> walkability methodology or weights. The original composite
> `W = 0.40·A + 0.20·C + 0.20·D + 0.20·N` and all Phase 2–5 outputs are
> unchanged.

---

## 1. Objective

Build the first ML data-preparation layer for the project: clean, reproducible,
origin-level feature matrices derived from the existing Phase 2–5 processed
datasets. Two **independent** feature profiles are produced and kept strictly
separate (never combined into a single matrix):

| Profile | Purpose | Features |
| --- | --- | --- |
| **Dimension-level** | Cluster origins on the four analytical dimensions | `accessibility_score`, `connectivity_score`, `service_diversity_score`, `network_density_score` |
| **Indicator-level** | Cluster origins on the raw underlying indicators (no parent dimensions) | 11 indicator columns (below) |

Both matrices are joined on the project's primary key, **`origin_id`**. Datasets
are never joined by row order.

---

## 2. Non-goals (explicitly out of scope)

- No clustering model is fitted or run; no cluster labels are produced.
- No supervised model is trained; no prediction target is created.
- No scaling, normalization, imputation, or transformer fitting is performed.
- The walkability formula, weights, and `conservative_incomplete` policy are not
  modified.
- No new database, queue, API endpoint, or frontend functionality is introduced.

---

## 3. Source datasets (read-only)

Sources are resolved per area by `resolve_area_source_paths()`:

| Source | Path | Used for |
| --- | --- | --- |
| Dimension scores | `data/processed/walkability/{area}_dimension_scores.csv` | Dimension-level profile |
| Indicator values | `data/processed/walkability/{area}_indicator_values.csv` | Indicator-level profile |
| Origins inventory | `data/processed/origins/{area}_origins.gpkg` | Eligibility (`status`) + coordinates |
| Population by origin | `data/processed/population/{area}_population_by_origin.gpkg` | Contextual `allocated_population` |

### 3.1 Study-area allowlist

Phase 8.1 is restricted to **exactly** these study areas:

```
heliopolis
nasr_city
obour_city
```

`assert_allowed_area()` is the single gatekeeper
(`ALLOWED_STUDY_AREAS`) and is invoked at the very start of both
`resolve_area_source_paths()` and `build_area_from_disk()` — i.e. **before any
filesystem access**. Any other ID (an unknown ID, or the known-but-unavailable
`obour_city_nuca`) raises `DisallowedStudyAreaError` (a subclass of
`FeatureMatrixError`) immediately, so no path is ever constructed or read.

`obour_city_nuca` remains documented in `UNAVAILABLE_STUDY_AREAS`
(`collection_status = "pending_boundary"`) but is **not** processable.

**Schema nuance handled explicitly:** `{area}_origins.gpkg` stores eligibility in
a `status` column, whereas the Phase 4/5 tables use `origin_status`. The loader
resolves either via `_resolve_origin_status_column()` and cross-checks the two
for consistency (see §7).

---

## 4. Feature profiles (exact columns)

### A. Dimension-level profile

`origin_id` plus exactly:

```
accessibility_score
connectivity_score
service_diversity_score
network_density_score
```

Explicitly **excluded**: `walkability_score`, `walkability_class`,
`score_completeness`, `missing_dimensions`, `active_weights`, and every equity
classification flag.

### B. Indicator-level profile

`origin_id` plus exactly these 11 columns (the four parent dimension scores are
**not** included):

```
acc_band_5m_score
acc_band_10m_score
acc_band_15m_score
local_real_nodes
local_intersections_3plus
intersection_density_per_sqkm
three_way_plus_pct
non_dead_end_pct
local_physical_length_km
local_network_density_km_per_sqkm
active_categories_15m
```

No numeric column is added silently. If an expected field is missing or renamed,
construction **stops** with `MissingSourceColumnError` rather than substituting.

---

## 5. Context / metadata columns (not features)

The following are retained for context/audit but are **never** model features:
`origin_id`, `study_area_id`, `origin_status`, `orig_lon`, `orig_lat`,
`snap_distance_m`, `snapped_node_id`, `allocated_population`.

- Coordinates must not enter feature-space clustering.
- Population must remain contextual metadata.
- `origin_id` must never be used as a numeric feature.

A defensive guard (`FORBIDDEN_FEATURE_COLUMNS`) rejects any attempt to place a
forbidden/derived column into a profile (`ForbiddenFeatureError`).

### 5.1 Metadata inclusion flags

The metadata table (`{area}_feature_metadata.csv`) records the full origin
inventory with **per-profile** inclusion flags, so an origin's status in each
profile is auditable independently:

| Column | Meaning |
| --- | --- |
| `dimension_matrix_status` | `included` / `excluded_missing_feature_values` / `excluded_absent_from_source_profile` / `not_eligible` |
| `indicator_matrix_status` | same four categories, computed independently for the indicator profile |
| `included_in_dimension_matrix` | boolean: present in the eligible dimension matrix (all four dimension features present) |
| `included_in_indicator_matrix` | boolean: present in the eligible indicator matrix (all eleven indicators present) |
| `included_in_feature_matrices` | boolean: **included in BOTH profiles** (`dimension AND indicator`); explicitly documented as the intersection, not a union-based exclusion |
| `exclusion_reason` | human-readable reason (eligible/missing/both-missing/ineligible status) |

Because the two gates are independent, `included_in_dimension_matrix` and
`included_in_indicator_matrix` can differ per origin.

---

## 6. Eligibility, independent completeness gates & missing-data policy

### 6.1 Eligibility from the canonical inventory

- The **full origin inventory** is preserved in `{area}_feature_metadata.csv`;
  no record is silently discarded.
- Eligible origins are those with `origin_status == "valid"` in the canonical
  `origins.gpkg` inventory. Ineligible origins (e.g.
  `unsnapped_beyond_max_distance`) are excluded from both feature matrices and
  their reason is recorded in `exclusion_reason` / `*_matrix_status`.

### 6.2 Independent completeness gates (per profile)

Each profile has its **own** completeness gate. There is **no union of missing
IDs** used to exclude rows from both profiles:

- The **dimension matrix** includes every eligible origin that has **all four
  dimension features present**.
- The **indicator matrix** includes every eligible origin that has **all eleven
  indicator features present**.
- An origin complete in one profile but incomplete in the other is **kept** in
  the complete profile.

This guarantees that missingness in one profile can never remove a row from the
other profile.

### 6.3 Missing-value preservation

Null values are **preserved as null**. No `fillna(0)`, no mean/median/KNN or
other imputation, no zero-conversion. The project's `conservative_incomplete`
policy is respected.

---

## 7. Status comparison categories

When the Phase 4/5 status column is available, `build_origin_metadata()`
cross-checks the canonical inventory status against the Phase 4/5
`origin_status`:

- The comparison table's `origin_id` is validated to be **unique and non-null**
  via `assert_unique_origin_ids()`; duplicates are **rejected**
  (`DuplicateOriginError`) rather than hidden with `drop_duplicates()`.
- Each origin is placed into exactly one of three categories in
  `status_comparison` (and `status_consistent_with_phase4` is `pd.NA` when no
  record exists):

| Category | Meaning |
| --- | --- |
| `consistent` | a Phase 4/5 record exists and matches the inventory status |
| `inconsistent` | a Phase 4/5 record exists and disagrees with the inventory status |
| `no_comparison_record` | no Phase 4/5 record exists for this origin |

- A **missing comparison record is never counted as an inconsistency**. The
  quality report exposes all three counts under `status_comparison`.
- Source status values are preserved verbatim; the eligibility rule
  (`origin_status == "valid"`) is unchanged by this cross-check.

---

## 8. Row accounting & missingness reporting

For **each profile** independently, the quality report
(`{area}_feature_quality.json`) reports (`row_accounting.{profile}`):

| Field | Meaning |
| --- | --- |
| `total_source_rows` | rows present in the raw source profile table |
| `eligible_profile_rows` | eligible (canonical `origin_status == "valid"`) rows in the profile |
| `eligible_rows_with_missing_features` | eligible rows holding ≥1 missing feature value |
| `included_rows` | final rows written to the profile matrix |
| `excluded_missing_rows` | eligible rows dropped for missing features |
| `per_feature_missingness_before_filtering` | per-feature missing count / percentage / present count, computed **before** completeness filtering |

The following identity holds for every profile:

```
eligible_rows = included_rows + excluded_missing_rows
```

`eligible_rows_with_missing_features` and `excluded_missing_rows` are the same
partition of eligible rows, so the identity is exact.

### 8.1 Profile coverage

Profile coverage is reported against both the canonical inventory and the
eligible origin set, so origins absent from a source profile are **reported, not
silently discarded** (`row_accounting.{profile}.coverage`):

- `eligible_origins` — total eligible origins in the canonical inventory,
- `eligible_origins_present_in_profile`,
- `eligible_origins_absent_from_profile` (missing profile coverage),
- `inventory_origins_present_in_profile`,
- `inventory_origins_absent_from_profile`.

### 8.2 Population coverage (§4)

The population join is **left-sided** on the inventory and preserves nulls
(`population_coverage`):

| Field | Meaning |
| --- | --- |
| `inventory_origins_with_population_record` | inventory origins that have a population row |
| `inventory_origins_without_population_record` | inventory origins with no population row |
| `population_records_with_null_allocated_population` | population rows whose `allocated_population` is null |
| `population_records_with_valid_allocated_population` | population rows with a valid numeric value |

Missing population values are **never** filled with zero. Population data types
are validated (`_assert_population_dtype()` → `NonNumericFeatureError` if
`allocated_population` is non-numeric) and duplicate `origin_id`s are rejected
via `assert_unique_origin_ids()`.

---

## 9. Feature hygiene guarantees

- Unique `origin_id` asserted in every source table (`assert_unique_origin_ids`).
- Join cardinality validated: profile `origin_id`s must be a subset of the
  origins inventory, and merges use `validate="one_to_one"`.
- Selected features must be numeric (`assert_numeric_features`) and free of
  ±inf (`assert_no_infinite_values`); NaN is handled separately.
- Source values are preserved verbatim.
- **No scaling or normalization** is applied; no scaler is fitted.
- Output ordering and schema are deterministic (rows sorted by `origin_id`,
  columns fixed to profile definition).

---

## 10. Implementation

| File | Role |
| --- | --- |
| [feature_matrix.py](file:///d:/My%20Projects/15-Minute%20City%20Walkability%20%26%20Equity%20Scorer%20%E2%80%93%20Egypt/geospatial/clustering/feature_matrix.py) | Core: allowlist gate, profile selection, independent completeness gates, validation, metadata assembly, quality report, writers |
| [__init__.py](file:///d:/My%20Projects/15-Minute%20City%20Walkability%20%26%20Equity%20Scorer%20%E2%80%93%20Egypt/geospatial/clustering/__init__.py) | Public exports for the clustering package |
| [run_phase8_1_feature_matrix.py](file:///d:/My%20Projects/15-Minute%20City%20Walkability%20%26%20Equity%20Scorer%20%E2%80%93%20Egypt/scripts/run_phase8_1_feature_matrix.py) | CLI runner (allowlist-only; skips areas outside the allowlist) |
| [test_phase8_1_feature_matrix.py](file:///d:/My%20Projects/15-Minute%20City%20Walkability%20%26%20Equity%20Scorer%20%E2%80%93%20Egypt/tests/test_phase8_1_feature_matrix.py) | Test suite (synthetic fixtures) |

No duplicate pipeline abstractions are introduced; the module reuses the
existing `geospatial/` layout and the Phase 2–5 outputs as-is.

---

## 11. Output structure

All artifacts are written under `data/processed/ml/`:

| File | Contents |
| --- | --- |
| `{area}_dimension_features.csv` | `origin_id` + the four dimension scores |
| `{area}_indicator_features.csv` | `origin_id` + the 11 indicators |
| `{area}_feature_metadata.csv` | Full origin inventory + eligibility/comparison/inclusion audit fields |
| `{area}_feature_quality.json` | Per-area counts, row accounting, missingness, population coverage, status comparison, validation flags, source paths, limitations |
| `feature_matrix_summary.json` | Cross-area summary |
| `feature_matrix_summary.md` | Human-readable cross-area summary |

The feature CSVs contain `origin_id` and only their corresponding selected model
features. No fitted scalers, model objects, predictions, or cluster labels are
stored.

<<<<<<< HEAD
=======
> **Naming note:** the task brief refers to `origin_metadata.csv` and
> `quality_report.json`; the established implementation naming convention is
> `{area}_feature_metadata.csv` and `{area}_feature_quality.json`. Per the
> brief's instruction to follow the implementation's naming convention, the
> implementation names are retained unchanged.

>>>>>>> fcd673e (8.1 Feature Matrix Construction)
---

## 12. Source limitations and provenance

Per-area limitations are carried into every generated quality report under
`source_limitations` as **documented Phase 8.0 context — not freshly verified
runtime measurements** (`source_limitations.documented_context`). Where
possible, the actual counts observed from the current source tables are also
recorded (`source_limitations.observed_source_counts`), so the two can be
distinguished:

- **Nasr City:** 409 unsnapped origins in the full 1,454-origin grid; isochrones
  sampled at 250/1,045 valid origins. **Complete isochrone coverage is NOT
  claimed.**
- **Obour City:** only 19 mapped POIs across 3/5 categories — low accessibility
  may reflect incomplete OSM mapping, **not** an actual absence of services;
  missing education/public-transport POIs must not be read as proof they do not
  exist.
- **Heliopolis:** smaller sample size; results must not be assumed to generalize
  automatically to larger areas.

Exact eligible-origin counts for a run are reported from the live source tables
in `row_accounting` / `observed_source_counts` — the figures above are retained
only as documented baseline context.

---

## 13. Tests

`tests/test_phase8_1_feature_matrix.py` covers the original hygiene checks plus
the remediation-focused checks below, using small synthetic fixtures (real
processed datasets are never modified):

Original checks:
1. Exact dimension-level feature selection.
2. Exact indicator-level feature selection (11 columns).
3. No overlap with forbidden/derived columns; forbidden columns are rejected.
4. Duplicate `origin_id` detection.
5. Missing/null `origin_id` detection.
6. Join-cardinality validation (unknown origin rejected).
7. Unsnapped-origin exclusion with metadata preservation.
8. Missing-value preservation (no null-to-zero conversion).
9. Eligible origin with a missing feature is reported, not dropped.
10. Non-numeric feature rejection.
11. Deterministic schema and ordering.
12. All three allowlisted study areas are processable (integration).
13. `obour_city_nuca` rejected (`DisallowedStudyAreaError`).
14. Outputs written only to the ML output directory.
15. Phase 2–5 source files unchanged (SHA-256 before/after).

Remediation checks:
1. Origin incomplete in the **dimension** profile only → still included in the
   indicator profile.
2. Origin incomplete in the **indicator** profile only → still included in the
   dimension profile.
3. Origin incomplete in **both** profiles → excluded from both, reported.
4. Missing feature-profile origin coverage is reported (not silently dropped).
5. Duplicate comparison status IDs are rejected (no `drop_duplicates`).
6. A missing comparison status record is **not** counted as an inconsistency.
7. A missing population record is reported and its null is preserved.
8. A null population value is reported (not zero-filled).
9. Unknown study-area ID is rejected.
10. `obour_city_nuca` is rejected by the allowlist.
11. No null-to-zero conversion anywhere.
12. Row-accounting identities hold for each profile.

---

## 14. Verification status

> **PENDING — execution environment unavailable.** The implementation and tests
> are complete, but the terminal/shell backend in this session could not execute
> any command (every invocation, including a trivial `Write-Output` probe, hung
> with an empty output log). Consequently the following have **not** been run
> yet and no runtime numbers are claimed in this document:
>
> - the Phase 8.1 pytest suite,
> - the existing Phase 2–5 pipeline tests,
> - `git diff --check` and the SHA-256 source-integrity checks,
<<<<<<< HEAD
> - the CLI (`scripts/run_phase8_1_feature_matrix.py`), which is intentionally
>   **not** run before the tests pass.
>
> Per the phase integrity rule, **no commit was created**, because validation
> could not be performed. No fabricated results are reported.
=======
> - the CLI (`scripts/run_phase8_1_feature_matrix.py`) to generate
>   `data/processed/ml/` artifacts.
>
> No generated artifacts exist and no per-area counts are claimed. The Phase 8.1
> code was also re-created from conversation context onto the current branch
> after the working tree was found checked out on `main` (the prior work lives
> in commit `b7941ccc` on `feat/phase8-machine-learning`). No fabricated results
> are reported.
>>>>>>> fcd673e (8.1 Feature Matrix Construction)

---

## 15. Regression & integrity confirmation

Once execution is available, the following must be run and pass before commit:

- `pytest tests/test_phase8_1_feature_matrix.py`
- `pytest tests/test_phase2_pipeline.py tests/test_phase3_pipeline.py tests/test_phase4_pipeline.py tests/test_phase5_pipeline.py`
- `git diff --check`
- SHA-256 integrity check that Phase 2–5 sources are byte-identical before/after.
- The CLI (`python scripts/run_phase8_1_feature_matrix.py`) — **only after** the
  tests pass.

---

## 16. Confirmation

- **No clustering model was trained.** No cluster assignments were produced.
- **No supervised model was trained.** No prediction target was created.
- The original walkability formula and weights are unchanged.
- The Phase 2–5 processed outputs are unchanged.

---

## 17. Next recommended phase (not started here)

**Phase 8.2 — Unsupervised clustering on the validated feature matrices**
(e.g. k-means/DBSCAN/GMM with model selection), consuming the dimension-level
and indicator-level matrices separately. Supervised prediction remains
`NOT YET SCIENTIFICALLY FEASIBLE — VALID TARGET REQUIRED` until an independent
target variable exists.
