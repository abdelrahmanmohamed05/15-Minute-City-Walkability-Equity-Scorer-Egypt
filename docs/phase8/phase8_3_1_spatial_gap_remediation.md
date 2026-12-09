# Phase 8.3.1 — Spatial Leakage Remediation & Validation Design Audit

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt
**Scope:** audit + remediation of the Phase 8.3 spatial validation design, before Phase 8.4 clustering.
**Status:** implementation + documentation only. No script, pipeline, notebook or test was executed
for this revision. All code facts below are `verified_by_source_inspection`; all numbers quoted from
the earlier run are `from_existing_report` (historical Phase 8.3 baseline, preserved on disk).

Companion documents:

- [phase8_3_spatial_validation_design.md](./phase8_3_spatial_validation_design.md) — the base design
  (§1.2, §4.3, §4.4, §10, §11, §12 were revised by this document).

---

## 1. Context

The Phase 8.3 design was executed manually. Focused tests passed (46), the pipeline completed for
all three study areas, and the dimension- and indicator-level eligible cohorts were confirmed to
share identical origin IDs. The recommendations were:

| Area | Block size | Folds | Blocks |
| --- | ---: | ---: | ---: |
| Heliopolis | 2,000 m | 2 | 7 |
| Nasr City | 500 m | 10 | 320 |
| Obour City | 500 m | 7 | 70 |

Two diagnostics revealed that the design did **not** actually measure geographic separation:

1. The reported **minimum inter-fold origin distance was ≈ 249.99 m in all three areas**, i.e. one
   origin grid cell, regardless of block size or fold count.
2. The `fold_separation` score component was **≈ 0.5** in every recommended configuration, so it
   could not distinguish candidate configurations.

`spatial_gap_min_m` defaulted to zero and excluded nothing, so a held-out fold could still be
surrounded by training origins touching its boundary.

---

## 2. Audit — why the separation score was nearly constant

### 2.1 What the metric actually measured

`_fold_separation_metrics` (in `geospatial/clustering/spatial_validation.py`) computed, from the
**actual origin locations** in the metric CRS (EPSG:32636):

- `min_inter_fold_origin_distance_m` — the minimum distance over all cross-fold **origin pairs**;
- `min_inter_fold_centroid_distance_m` — the minimum distance between fold **centroids**.

The score used only the first, normalised by `SEPARATION_REFERENCE_M = 2 · 250 m = 500 m`:

```
fold_separation = min(min_inter_fold_origin_distance_m / 500, 1)
```

### 2.2 Root cause

Whole-block folds are **contiguous serpentine spans** of the ordered block list
(`build_spatial_folds` → `_serpentine_block_order`). Therefore, for *every* fold boundary there is a
pair of origins — one in each adjacent block — separated by exactly one origin grid cell
(`accessibility.yaml` → `origins.grid_spacing_m = 250 m`). The global minimum cross-fold distance is
**boundary-dominated**: it is ≈ 250 m in every configuration, independently of block size, fold
count or area.

**Verified on the real Heliopolis diagnostics:** every candidate reported
`min_inter_fold_origin_distance_m ≈ 249.992` → `fold_separation = 249.992 / 500 ≈ 0.499984`. The
score was structurally near-constant and carried no discriminative information.

### 2.3 What was *not* the problem

- The metric was **not** using centroid distance as if it were the minimum fold distance; it
  correctly reported the true closest origin pair. The problem is that this true minimum is
  informative only when folds are *disjoint in space*, which whole-block serpentine folding does
  not guarantee.
- Whole-block assignment itself was correct and is retained: it prevents adjacent origins from
  straddling a boundary, which is a necessary (but not sufficient) leakage guard.

### 2.4 Additional findings

- **Block integrity ≠ geographic separation.** These are distinct properties and are now reported
  separately. Block integrity is "no block straddles a fold boundary"; geographic separation is
  "training and validation origins are at least X metres apart". A design can satisfy the first and
  violate the second.
- **`mean_inter_fold_nearest_origin_distance_m` was added.** The mean, over all origins, of the
  distance to the nearest origin in a *different* fold is **not** boundary-dominated and does vary
  with block size and fold count, so it is reported as a discriminating descriptive statistic.

---

## 3. New design — opt-in, exclude-only train/validation spatial gap

`apply_spatial_gap` (exported from `geospatial.clustering`) implements the remediation. It satisfies
all seven of the requirements in the task:

| # | Requirement | How it is met |
| --- | --- | --- |
| 1 | Preserve whole-block assignment | Fold membership is never modified; the function only computes which *training* origins are dropped. |
| 2 | Configurable minimum spatial gap | `SpatialValidationConfig.spatial_gap_min_m` (default `0`). |
| 3 | Measure distances between actual spatial geometries / origin locations | Uses per-`origin` metric coordinates via `_nearest_distances`; never centroids. |
| 4 | Distinguish block integrity, geographic separation, excluded origins, retained training, retained validation | Separate fields: `blocks_split_across_folds` (integrity), `retained_min_validation_distance_m` (separation), and per-fold `validation_origins` / `candidate_training_origins` / `retained_training_origins` / `excluded_training_origins`. |
| 5 | Report retained and excluded counts per fold | `folds[]` list, plus summary `min_retention_fraction`, `max_excluded_fraction`, `total_excluded_training_origins`. |
| 6 | Never silently move origins | Origins are **excluded** from a training partition only; never re-assigned to another fold. |
| 7 | An origin cannot be in both partitions | Fold membership is a partition (`build_spatial_folds`), and training is its complement minus exclusions, so the two partitions are always disjoint. |

### 3.1 Semantics

Given a whole-block fold assignment, for each fold `f` held out as validation:

1. `validation = {origins with fold == f}`.
2. `candidate_training = {all other origins}` (the complement).
3. For every candidate-training origin, compute its nearest distance to any validation origin.
4. Retain it if `distance >= gap_m`; otherwise **exclude** it from **that fold's** training set.

`gap_m <= 0` disables the step: nothing is excluded and behaviour is byte-for-byte the legacy
Phase 8.3 behaviour (backward compatible). `gap_m` must be finite and non-negative
(`SpatialValidationError` otherwise).

### 3.2 Returned accounting

```text
{
  "gap_min_m": 500.0,
  "applied": true,
  "folds": [
    {"fold_id": 0,
     "validation_origins": 70,
     "candidate_training_origins": 70,
     "retained_training_origins": 41,
     "excluded_training_origins": 29,
     "retention_fraction": 0.585714,
     "retained_min_validation_distance_m": 500.0},
    ...
  ],
  "min_retention_fraction": 0.585714,
  "max_excluded_fraction": 0.414286,
  "total_excluded_training_origins": 58,
  "min_retained_validation_distance_m": 500.0,
  "blocks_split_across_folds": 0
}
```

### 3.3 How actual spatial distances are measured

Distances are Euclidean in the project metric CRS (EPSG:32636). For each training origin the
function computes the distance to the nearest validation origin, from the **actual origin
coordinates** — no centroids, no representative points, no buffering of polygons. Two properties
are reported per fold after exclusion: the *retention fraction*, and the *achieved retained minimum
validation distance* (`retained_min_validation_distance_m`). This is why "the separation was
achieved" is a claim the diagnostics can support (`meets_spatial_gap_min`), whereas centroid
distance alone cannot.

### 3.4 Excluded vs retained accounting

Every fold reports the four disjoint counts (`validation` / `candidate_training` / `retained` /
`excluded`). The accounting identity `retained + excluded == candidate_training` and
`candidate_training + validation == n_origins` holds by construction. No origin is dropped from the
study area, imputed, moved or relabelled — exclusion is per training partition only.

---

## 4. Candidate gap values — evidence and limitations

`SPATIAL_GAP_CANDIDATES_M = (0, 250, 500)` metres. These are **candidates for review**, not a
prescribed answer:

| Gap | Meaning (`verified_by_source_inspection`) | Rationale |
| ---: | --- | --- |
| 0 | Not enforced (default) | Legacy behaviour; excludes nothing; backward compatible. |
| 250 | One origin grid cell | `accessibility.yaml` → `origins.grid_spacing_m = 250 m`. Below this, "separation" is indistinguishable from ordinary nearest-neighbour spacing. |
| 500 | Local analysis buffer radius | `walkability.yaml` → `local_buffer_radius_m = 500 m`, i.e. two grid cells — the same 500 m neighbourhood every local feature describes. |

**Limitation (explicitly reported).** The project has **no measured autocorrelation range for the
features themselves**. The only documented spatial-dependence evidence is the Moran's I of the
*composite* `walkability_score` (kNN k=8: nasr 0.852, obour 0.688, heliopolis 0.550), which does
**not** transfer to individual features. Because the available evidence is insufficient to justify
a single default gap, enforcement is **opt-in** (`spatial_gap_min_m = 0` by default) and the
limitation is written into the diagnostics (`recommendation.limitations`).

---

## 5. Re-evaluated candidate configurations

The candidate block sizes remain `(250, 500, 750, 1000, 2000)` m. When a gap is enforced the
recommendation now additionally considers **sample retention after exclusions** and **minimum viable
sample sizes**, and it never optimises for the number of folds alone.

### 5.1 Scoring changes

| Component | Weight | Change under an enforced gap |
| --- | ---: | --- |
| `fold_utilization` | 0.20 | unchanged |
| `fold_balance` | 0.25 | unchanged |
| `block_coarseness` | 0.25 | unchanged |
| `fold_separation` | 0.20 | **becomes the minimum fold retention** after gap exclusion (was: boundary-dominated cross-fold distance ÷ 500) |
| `sample_size_adequacy` | 0.10 | unchanged |

Consequence: two configurations that reach the same enforced gap are differentiated by **how much
data each must discard**. A configuration whose folds are intrinsically intermingled scores a lower
`fold_separation` because it must exclude more to satisfy the gap.

### 5.2 Feasibility gate

A configuration is infeasible when `min_retention_fraction < min_retained_training_fraction`
(default 0.5). This prevents "achieving" separation by discarding an unreasonable share of the
cohort. Infeasible configurations are **reported with a reason** (never silently dropped):

```
spatial gap 500 m leaves only 0.312 of training origins (< 0.5); folds are not
geographically separated without discarding too much data
```

The recommended configuration carries `meets_spatial_gap_min` (whether the achieved
`retained_min_validation_distance_m` reaches the requested gap) so a reviewer can see both the
requested and the achieved separation.

### 5.3 Area-specific considerations (preserved limitations)

**Heliopolis** — 140 eligible origins; only **7 blocks** at the current recommended 2,000 m size;
the current design supports only **2 folds**. Its validation capacity is **limited and
exploratory**; with a large enforced gap the retention gate will readily mark configurations
infeasible, which is the intended honest outcome rather than forcing a separation.

**Nasr City** — 1,045 eligible origins; current recommendation 500 m / 10 folds. **Only 250 of
1,045 origins have isochrone coverage.** This coverage limitation is preserved and must accompany
any fold result; it is a data-coverage limit, not a property of the fold design.

**Obour City** — 217 eligible origins; current recommendation 500 m / 7 folds. **Only 19 mapped
POIs across 3 of 5 categories.** Low accessibility magnitudes reflect **incomplete OSM coverage**
and must **not** be read as confirmed real-world service absence.

**Profiles** — the dimension-level and indicator-level cohorts are kept **separate** even though
their current eligible origin IDs are identical; each profile is scored and reported independently.

---

## 6. Diagnostics changes

`write_validation_diagnostics` now writes `phase_revision: "8.3.1"` and a top-level `spatial_gap`
block:

```json
"spatial_gap": {
  "enforced_gap_min_m": 0.0,
  "min_retained_training_fraction": 0.5,
  "candidate_gap_values_m": [0, 250, 500],
  "enforcement": "exclude-only: ..."
}
```

Each per-profile section (`build_profile_section`) gains a `separation` block recording the
enforced gap and its candidate values. When a gap is enforced, each feasible candidate under
`evaluations[].candidate_folds[].gap` carries the per-fold retained/excluded accounting, and
`_configuration_metrics` surfaces `gap_min_m`, `min_retained_training_fraction`,
`gap_excluded_training_origins` and `min_retained_validation_distance_m`.

**Baseline preserved.** The earlier Phase 8.3 diagnostics
(`data/processed/ml/phase8_3/*_spatial_validation_diagnostics.json`) are left on disk as the
historical baseline; they are only overwritten if a new run uses the default `--output-dir`. Use
`--output-dir data/processed/ml/phase8_3_1` to keep both.

---

## 7. Files changed

| File | Change |
| --- | --- |
| `geospatial/clustering/spatial_validation.py` | `SPATIAL_GAP_CANDIDATES_M`; `SpatialValidationConfig.min_retained_training_fraction` (plus a re-purposed `spatial_gap_min_m`); `_nearest_distances`; `apply_spatial_gap`; `_fold_separation_metrics` gains `mean_inter_fold_nearest_origin_distance_m`; `evaluate_fold_configurations` stores `entry["gap"]` and applies the retention gate; `_configuration_metrics` / `_score_configuration` / `_separation_limitations` / `recommend_fold_configuration` updated; `write_validation_diagnostics` + `build_profile_section` revised; `__all__` extended. |
| `geospatial/clustering/__init__.py` | Re-exports `apply_spatial_gap`, `SPATIAL_GAP_CANDIDATES_M`. |
| `scripts/run_phase8_3_spatial_validation.py` | `--spatial-gap-m`, `--min-retained-training-fraction`; config via `dataclasses.replace`; gap threaded through evaluation, recommendation, sections and diagnostics. |
| `tests/test_phase8_3_spatial_validation.py` | Added Phase 8.3.1 tests (see §8). **Not executed.** |
| `docs/phase8/phase8_3_spatial_validation_design.md` | §1.2, §4.3, §4.4, §10, §11, §12 revised. |
| `docs/phase8/phase8_3_1_spatial_gap_remediation.md` | This document. |

`feature_dependency.py` was **not** modified (it was already correct after the earlier fix).

---

## 8. Tests added (not executed)

Added to `tests/test_phase8_3_spatial_validation.py`:

- **Actual geographic distances** — `test_nearest_distances_uses_actual_origin_locations`,
  `test_fold_separation_reports_true_minimum_not_centroid_distance` (asserts the true minimum is
  smaller than the centroid distance),
  `test_min_inter_fold_distance_is_boundary_dominated_near_constant` (documents the root cause).
- **Spatial-gap enforcement** — `test_apply_spatial_gap_excludes_only_nearby_training_origins`,
  `test_apply_spatial_gap_boundary_is_inclusive`,
  `test_apply_spatial_gap_rejects_invalid_gap_values`.
- **Whole-block integrity** — `test_apply_spatial_gap_reports_block_integrity_separately`.
- **No train/validation overlap** — `test_gap_never_places_an_origin_in_both_partitions`.
- **Exclusion accounting / retained counts** — `test_evaluation_reports_gap_accounting_per_fold`
  (`retained + excluded == candidate_training`; `candidate_training + validation == n_origins`).
- **Infeasible configurations** — `test_gap_marks_configuration_infeasible_when_retention_too_low`,
  `test_gap_keeps_configuration_feasible_with_lenient_threshold`.
- **Recommendation scoring behaviour** —
  `test_fold_separation_component_uses_retention_when_gap_enforced`,
  `test_fold_separation_component_uses_legacy_distance_without_gap`,
  `test_recommendation_reports_gap_status_when_enforced`,
  `test_recommendation_without_gap_reports_no_gap_status`.
- **Zero-gap backward compatibility** — `test_apply_spatial_gap_zero_is_inert_and_backward_compatible`,
  `test_evaluation_without_gap_adds_no_gap_key`.
- **Separate dimension/indicator cohorts** —
  `test_profile_sections_keep_profiles_separate_and_record_gap`,
  `test_gap_candidate_values_are_evidence_based_and_ordered`.

---

## 9. Remaining methodological limitations

- **No runtime verification here.** No script, pipeline, notebook or test was executed for this
  revision. The design is static and must be validated by running the commands in §10.
- **The gap value is an assumption.** No measured feature-level autocorrelation range exists; the
  candidate values trace to documented grid/buffer assumptions only.
- **Enforcement is opt-in.** With the default `spatial_gap_min_m = 0`, folds are still only
  spatially *coarsened*, not spatially *separated*; the diagnostics state this explicitly.
- **Separation is measured between origins, not fold-polygon geometries.** It is a conservative
  origin-to-origin distance in the metric CRS; it does not account for building footprints, street
  network connectivity or land-use discontinuities.
- **Exclusion reduces sample size.** Enforcing a gap removes training origins near the fold
  boundary; downstream clustering must report the retained counts and must not read the reduced
  sample as the full cohort.
- **Area-specific limits persist** — Heliopolis's 7-block / 2-fold capacity, Nasr City's 250/1,045
  isochrone coverage, and Obour City's 19-POI incomplete OSM coverage all remain and constrain what
  any fold configuration can prove.
- **No claim that spatial leakage has been eliminated.** At most, a specific gap is *enforced at the
  origin level* and reported; the diagnostics demonstrate the achieved retained minimum distance.

---

## 10. Manual commands (for you to run in Git Bash)

> These were **not** executed. No result is claimed. See also
> [phase8_3_spatial_validation_design.md §12](./phase8_3_spatial_validation_design.md).

```bash
# 0. Activate the project virtual environment (Git Bash)
source geospatial/.venv/Scripts/activate

# 1. Import/export smoke test (verifies the new exports wire up)
python -c "import geospatial.clustering as c; assert 'apply_spatial_gap' in c.__all__ and 'SPATIAL_GAP_CANDIDATES_M' in c.__all__; print('clustering exports ok', len(c.__all__))"

# 2. Focused Phase 8.3 / 8.3.1 tests (synthetic data only)
python -m pytest tests/test_phase8_3_spatial_validation.py -v

# 3. Legacy diagnostics (no gap) — reproduces the Phase 8.3 baseline behaviour
python scripts/run_phase8_3_spatial_validation.py --area all

# 4. Enforced gap, written to a SEPARATE directory so the Phase 8.3 baseline is preserved
python scripts/run_phase8_3_spatial_validation.py \
  --area all \
  --spatial-gap-m 500 \
  --min-retained-training-fraction 0.5 \
  --output-dir data/processed/ml/phase8_3_1

# 5. One grid cell (250 m) instead of the 500 m buffer radius
python scripts/run_phase8_3_spatial_validation.py \
  --area heliopolis \
  --spatial-gap-m 250 \
  --output-dir data/processed/ml/phase8_3_1

# 6. Inspect the enforced-gap accounting for one area (if `jq` is available)
python - <<'PY'
import json, pathlib
p = pathlib.Path("data/processed/ml/phase8_3_1/heliopolis_spatial_validation_diagnostics.json")
data = json.loads(p.read_text(encoding="utf-8"))
print("phase_revision:", data["phase_revision"])
print("spatial_gap:", data["spatial_gap"])
for prof, section in data["profiles"].items():
    rec = section["recommendation"]["recommended"]
    print(prof, "block_m=", rec["block_size_m"], "folds=", rec["n_folds"],
          "min_retention=", rec["min_retained_training_fraction"],
          "meets_gap=", rec["meets_spatial_gap_min"])
PY
```
