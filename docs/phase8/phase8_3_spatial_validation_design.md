# Phase 8.3 — Spatial Validation Design & Feature Redundancy Audit

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt
**Phase:** 8.3 — design + supporting utilities (no model trained)
**Status:** implementation complete; **not executed** (see §12)

> **Execution statement.** No scripts, pipelines, notebooks, or tests were executed while
> producing this phase. Everything below is the result of **static source inspection**,
> **existing Phase 8.1/8.2 reports**, or **explicit design recommendations**. Nothing here
> is presented as runtime-verified. Where a statement depends on running code it is tagged
> `requires_manual_runtime_verification`.

## Evidence tags

| Tag | Meaning |
| --- | --- |
| `verified_by_source_inspection` | Read directly from the named source file(s). |
| `from_existing_report` | Taken from a previously generated Phase 8.0/8.1/8.2 artifact. |
| `design_recommendation` | A proposed design choice made by this phase. |
| `requires_manual_runtime_verification` | Cannot be confirmed without running the utilities. |

---

## 1. Executive summary

Phase 8.3 prepares the ground for the future **unsupervised** clustering phase. It does
**not** train, fit, or evaluate any model, and it does **not** touch the Phase 8.1 feature
matrices or any Phase 8.2 output.

Two deliverables were produced:

1. **A spatially aware validation design** (`geospatial/clustering/spatial_validation.py`).
   Because the project already documents strong spatial autocorrelation in the deterministic
   Walkability score, the design replaces origin-level random splitting with **spatial block
   cross-validation**: origins are grouped into metric-grid blocks, and **whole blocks** (not
   origins) are assigned to folds. The module evaluates *several* candidate block sizes rather
   than hard-coding one, and exposes explicit leakage-prevention assertions.

2. **A feature redundancy formula audit** (`geospatial/clustering/feature_dependency.py`).
   For the four feature groups flagged by Phase 8.2 it records the **actual generation
   formulas** read from source. The audit shows that the `r ≈ 1.000` pairs are **exact
   constant-scale dependencies** (a shared constant denominator), not coincidental
   correlation — which is a materially different finding from "these features happen to
   correlate". **No feature is removed or modified.**

**Key findings**

- `intersection_density_per_sqkm = local_intersections_3plus / 0.785398` and
  `local_network_density_km_per_sqkm = local_physical_length_km / 0.785398`. The denominator
  is the fixed 500 m buffer area `π·(0.5)² = 0.785398 km²`, so each pair is one variable
  expressed twice. `verified_by_source_inspection`
- The `active_categories_15m` low-uniqueness flag in Nasr City is a **legitimate structural
  property** of a bounded integer (5 categories → 6 possible values), not a data-quality
  defect. Recommended action: **retain**. `verified_by_source_inspection`
- **Group C references external source variables.** The audited output features of Group C are
  the two percentages `three_way_plus_pct` / `non_dead_end_pct`; the numerator
  (`local_intersections_3plus`) and the shared denominator (`local_real_nodes`) are *source
  variables*, not output features. The dependency schema therefore distinguishes
  `features` from `source_variables` explicitly (§8).
- Spatial validation must treat the **block**, not the origin, as the atomic unit; otherwise
  geographically adjacent origins leak across folds.

### 1.1 Correction revision (Phase 8.3.1)

This revision corrects three defects found during the first manual execution
(`requires_manual_runtime_verification` for the runner behaviour; all code facts are
`verified_by_source_inspection`):

1. **Group C validation failure.** The relationship schema previously demanded that every
   relationship endpoint be a member of `group.features`, which rejected the legitimate
   source variable `local_intersections_3plus`. The schema now has a distinct
   `source_variables` field; validation stays strict (unknown names still fail) but
   correctly accepts declared source-variable endpoints (§8).
2. **Wrong origin cohort.** The runner previously read the **full** Phase 8.1 origin
   inventory (`{area}_feature_metadata.csv` contains every origin, including ineligible ones)
   instead of the eligible per-profile cohort. It now resolves each profile's cohort from the
   Phase 8.1 eligibility / profile-inclusion flags and never falls back to the full
   inventory (§3.1, §9).
3. **Weak recommendation logic.** The previous logic preferred *more folds*, then the
   *smaller* block — which favours a degenerate near one-origin-per-block design. It is
   replaced by a transparent multi-criteria score that penalises a lack of spatial
   coarsening and reports its limitations honestly (§4.3, §6).

### 1.2 Spatial-gap remediation (Phase 8.3.1)

A second revision addresses the **spatial leakage** limitation diagnosed after the first
successful run. Full audit and design: [phase8_3_1_spatial_gap_remediation.md](./phase8_3_1_spatial_gap_remediation.md).

- **Root cause of the near-constant `fold_separation` score.** The score normalised
  `min_inter_fold_origin_distance_m`, which is the closest cross-fold **origin pair**. Because
  whole-block folds are contiguous serpentine spans, the closest cross-fold pair always straddles
  an internal fold boundary and is therefore ~one origin grid cell (~250 m) in **every** candidate
  configuration. Observed on the real Heliopolis diagnostics: 249.99 m in all candidates →
  249.99 / 500 ≈ 0.49998. The metric is boundary-dominated and structurally near-constant; it
  cannot distinguish block sizes or fold counts. Centroid distance was never the minimum fold
  distance — it is a representative-point distance.
- **New design (opt-in, exclude-only).** `apply_spatial_gap` enforces a configurable minimum
  train/validation gap by **excluding** (never moving, never imputing) training origins within the
  gap of each held-out fold, and reports per-fold validation / candidate-training / retained /
  excluded counts, retention fraction and the achieved retained minimum distance. Whole-block
  membership and block integrity are unchanged; fold membership stays a partition, so an origin
  can never be in both partitions. When a gap is enforced, the `fold_separation` score component
  becomes the **minimum fold retention** (configurations that must discard more to reach the same
  gap score lower), and a `min_retained_training_fraction` feasibility gate rejects configurations
  that "achieve" separation by discarding too much data.
- **No arbitrary gap.** Enforcement is **opt-in** (`spatial_gap_min_m = 0` by default, legacy
  behaviour unchanged). Documented candidate values `(0, 250, 500)` m trace to existing project
  assumptions (origin grid spacing 250 m; local analysis buffer radius 500 m). The project has no
  measured autocorrelation range for the *features* (Moran's I describes only the composite
  `walkability_score`), so no value is claimed authoritative.

---

## 2. Spatial dependence motivation

The project's Phase 8.0 audit reports Moran's I (kNN, k = 8) on the **deterministic
`walkability_score`**:

| Area | Moran's I | Tag |
| --- | --- | --- |
| Nasr City | 0.852 | `from_existing_report` |
| Obour City | 0.688 | `from_existing_report` |
| Heliopolis | 0.550 | `from_existing_report` |

These values describe the **aggregate Walkability score**, *not* each individual feature, and
they are recorded here as documented evidence — they are **not recomputed** in Phase 8.3.

Implication for validation (`design_recommendation`): under positive spatial autocorrelation,
neighbouring origins carry near-duplicate information. Ordinary random origin-level splitting
would place neighbouring origins in different subsets, inflating apparent stability and
leaking information. A spatially separated blocking scheme is therefore the defensible
default, not an optional extra.

---

## 3. Existing dataset and coordinate assumptions

All facts below were read from the existing implementation. `verified_by_source_inspection`
unless stated.

| Item | Value | Source |
| --- | --- | --- |
| Metric CRS | `EPSG:32636` (WGS 84 / UTM 36N) | `geospatial/config/study_areas.yaml` |
| Storage CRS | `EPSG:4326` | `geospatial/config/study_areas.yaml` |
| Longitude / latitude columns | `orig_lon` / `orig_lat` (EPSG:4326) | Phase 8.1 feature metadata CSV |
| Origin identifier | `origin_id` | `geospatial/clustering/feature_matrix.py` |
| Origin grid spacing | 250 m | `geospatial/config/accessibility.yaml` → `origins.grid_spacing_m` |
| Study-area allowlist | `heliopolis`, `nasr_city`, `obour_city` | `feature_matrix.py::ALLOWED_STUDY_AREAS` |
| Explicitly excluded | `obour_city_nuca` (boundary pending) | `feature_matrix.py::UNAVAILABLE_STUDY_AREAS` |

**Critical assumption (enforced in code):** `orig_lon`/`orig_lat` are stored in degrees
(EPSG:4326). Metric distances **must never** be computed directly from them. `spatial_validation.py`
therefore reprojects to `EPSG:32636` (`reproject_to_metric`) before any distance/grid operation.

**Profile separation (preserved):** the dimension-level profile (4 features:
`accessibility_score`, `connectivity_score`, `service_diversity_score`, `network_density_score`)
and the indicator-level profile (11 features) remain independent. Phase 8.3 spatial utilities
operate on **coordinates and labels only**; they never merge the two profiles.

Study-area identity (`design_recommendation`, consistent with the spec): Heliopolis `EG0128`,
Nasr City `EG0126`+`EG0127`, Obour City `EG1413`. These areas are always processed separately.

### 3.1 Origin cohort resolution (the source of truth)

`verified_by_source_inspection`. The Phase 8.1 file `{area}_feature_metadata.csv` is a **full
inventory**: it contains *every* grid origin, including ineligible ones (`eligibility_status =
"ineligible"`, e.g. `origin_status = unsnapped_beyond_max_distance`). Reading that file whole
therefore over-counts the analysis population — this was the Phase 8.3 cohort defect.

Phase 8.3 now resolves the cohort from the Phase 8.1 metadata columns:

| Column | Meaning |
| --- | --- |
| `eligibility_status` | `"eligible"` / `"ineligible"` — the Phase 8.1 eligibility rule. |
| `included_in_dimension_matrix` | Origin included in the **dimension-level** feature matrix. |
| `included_in_indicator_matrix` | Origin included in the **indicator-level** feature matrix. |

`load_origin_metadata` loads the table and **raises `CohortResolutionError`** if any cohort
column is missing or `origin_id` is not unique — Phase 8.3 never silently substitutes the full
origin inventory. `load_origin_cohort_metric(area, profile)` then keeps **only** the origins
flagged for the requested profile and reprojects them to `EPSG:32636`.

Documented Phase 8.1 counts (`from_existing_report`, `feature_matrix_summary.json`) — the two
profiles are sized identically because Phase 8.1's per-profile completeness gate passed for the
same eligible origins:

| Area | Total origins (inventory) | Eligible | Dimension-level rows | Indicator-level rows | Excluded |
| --- | ---: | ---: | ---: | ---: | ---: |
| Heliopolis | 147 | 140 | 140 | 140 | 7 |
| Nasr City | 1 454 | 1 045 | 1 045 | 1 045 | 409 |
| Obour City | 279 | 217 | 217 | 217 | 62 |

All excluded origins are `origin_status = unsnapped_beyond_max_distance`. `profile_cohort_comparison`
**documents** whether the two profiles share identical eligible ids (`profiles_have_identical_origin_ids`)
rather than assuming it.

---

## 4. Candidate spatial block strategies

### 4.1 Block construction (`verified_by_source_inspection`)

`assign_spatial_blocks` assigns each origin to a square block on the metric grid:

```
block_id = f"bx{floor(x_m / size)}_by{floor(y_m / size)}"
```

- The grid origin is the CRS false origin, so blocks are **reproducible** and independent of
  sample composition.
- Origins sharing a block are geographically close; **the block is the atomic unit**.
- Rows with missing/non-finite metric coordinates keep a **null** block id; they are never
  silently bucketed or imputed.

### 4.2 Fold construction (`verified_by_source_inspection`)

`build_spatial_folds` assigns **whole blocks** to folds:

1. Blocks are ordered along a deterministic **serpentine path** (bands of height `size`,
   left→right on even bands, right→left on odd bands) so contiguous spans of the order are
   geographically compact.
2. The ordered block list is split into `n_folds` contiguous chunks (`np.array_split`).
3. Every origin in a block inherits that block's fold.

Result: geographically adjacent origins **cannot** straddle a fold boundary, and the
assignment is deterministic.

### 4.3 Candidate block sizes and the recommendation score

`SpatialValidationConfig.candidate_block_sizes_m = (250, 500, 750, 1000, 2000)` metres.

`evaluate_block_size_candidates` runs `evaluate_fold_configurations` for **every** candidate
size and records, per fold count in `[min_folds, max_folds]`: whether it is feasible, a reason
when it is not, and the per-fold origin/block counts. `build_spatial_folds` additionally reports
`single_origin_block_count`, `max_origins_per_block`, `mean_origins_per_block` and the observed
inter-fold separation (see §4.4).

`recommend_fold_configuration` scores **every feasible `(block size, fold count)` pair** with a
transparent weighted sum and returns the winner **together with every scored candidate**, the
weights, a rationale and explicit limitations — so the choice can be independently reviewed. No
block size is hard-coded.

| Component | Weight | Definition | Direction |
| --- | ---: | --- | --- |
| `fold_utilization` | 0.20 | `n_folds / max_folds` — more usable spatial subsets. | higher better |
| `fold_balance` | 0.25 | `min_fold_size / mean_fold_size` — even fold sizes. | higher better |
| `block_coarseness` | 0.25 | `1 − single_origin_block_fraction` — penalises the degenerate one-origin-per-block design. | higher better |
| `fold_separation` | 0.20 | **No gap enforced** (`spatial_gap_min_m = 0`): observed min inter-fold origin gap ÷ `SEPARATION_REFERENCE_M` (capped at 1) — legacy formula, boundary-dominated and near-constant. **Gap enforced** (`> 0`): the **minimum fold retention** after gap exclusion (fraction of candidate training origins that survive). | higher better |
| `sample_size_adequacy` | 0.10 | mean fold size ÷ `2 · min_origins_per_fold` (capped at 1). | higher better |

**The previous "more folds, then smaller blocks" rule is removed.** That rule rewarded designs
where nearly every origin occupied its own block — maximum folds with no spatial coarsening. The
`block_coarseness` term now actively penalises that case. `SEPARATION_REFERENCE_M = 2 · 250 m =
500 m` is a documented normalisation reference, **not** an enforced exclusion distance.

### 4.4 Spatial separation and the optional train/validation gap

`verified_by_source_inspection`. Whole-block fold assignment keeps each block intact, but it
**does not by itself guarantee a positive geographic gap** between folds: two folds can still
contain blocks that touch. `_fold_separation_metrics` reports, using **actual origin locations**
(never representative points), the observed minimum cross-fold origin distance, the mean
nearest-cross-fold distance, and the minimum inter-fold centroid distance — as descriptive
evidence. The minimum cross-fold distance is **boundary-dominated** (≈ one origin grid cell) and
therefore near-constant; the centroid distance is a representative-point distance and does **not**
represent the minimum distance between fold geometries.

Phase 8.3.1 adds an **opt-in, exclude-only** train/validation spatial gap
(`SpatialValidationConfig.spatial_gap_min_m`, default `0`; see §1.2 and the dedicated
[remediation document](./phase8_3_1_spatial_gap_remediation.md)):

- When `spatial_gap_min_m = 0`, behaviour is unchanged and no origin is excluded — backward
  compatible with the Phase 8.3 baseline.
- When `spatial_gap_min_m > 0`, `apply_spatial_gap` **excludes** training origins within the gap
  of each held-out fold from that fold's training partition only. No origin is moved to another
  fold, imputed or re-labelled; block integrity and fold membership are unchanged. Per fold it
  reports `validation_origins`, `candidate_training_origins`, `retained_training_origins`,
  `excluded_training_origins`, `retention_fraction` and `retained_min_validation_distance_m`.
  Because fold membership is a partition, the same origin can never appear in both training and
  validation. The recommendation reports `meets_spatial_gap_min` against the achieved retained
  minimum distance.
- A `min_retained_training_fraction` (default 0.5) gate marks a configuration **infeasible** when
  the gap would leave too few training origins, preventing "separation by discarding an
  unreasonable share of the cohort".


### 4.5 Trade-offs (`design_recommendation`)

| Choice | Advantage | Risk |
| --- | --- | --- |
| **Smaller blocks** (250 m ≈ origin spacing) | Maximal spatial detail; many blocks | Blocks ≈ single origins; weaker spatial separation — approaches random splitting |
| **Medium blocks** (500–750 m) | Groups a few neighbouring origins; still yields many folds | Balance point; must be checked per area |
| **Larger blocks** (1000–2000 m) | Strong geographic separation | Few blocks → few folds; folds can be large/unstable, or infeasible in small areas |

A block smaller than the 250 m origin spacing cannot improve spatial separation, which is why
250 m is the smallest candidate.

---

## 5. Area-specific feasibility assessment

> **All numbers in this section are `requires_manual_runtime_verification`.** They are
> reasoning-based expectations derived from the documented origin counts and the 250 m grid
> spacing; they are **not** measured outputs of any executed script. Run §12 to obtain the
> authoritative per-area values.

Documented eligible-origin counts (`from_existing_report`, Phase 8.1/8.2):

| Area | Eligible origins | Documented caveat |
| --- | --- | --- |
| Heliopolis | 140 | Small sample; results must not be assumed to generalise. |
| Nasr City | 1,045 | Isochrone coverage is **sampled** (≈250 of 1,045); not complete. |
| Obour City | 217 | Only 19 POIs across 3 of 5 categories; low accessibility must not be read as real-world service absence. |

### Heliopolis (140 origins)

- With a 250 m block (≈ spacing) there are on the order of **one origin per block**
  (≈140 blocks) — this is close to random splitting and gives weak spatial separation.
- A 500 m block groups roughly 2×2 neighbouring cells, giving on the order of a few dozen
  blocks. With `min_origins_per_fold = 20`, only about **7 folds** can reach 20 origins each
  (140 / 20 = 7), so fold counts above ~7 are expected to be **infeasible**.
- **Suitability:** many-fold designs (≥8) are **not defensible** for Heliopolis and should be
  marked unsuitable rather than forced.

### Nasr City (1,045 origins)

- Blocks at 250–500 m yield hundreds of blocks, so the `max_folds = 10` cap binds long before
  the block supply does; **up to 10 folds** are expected to be feasible with healthy fold
  sizes.
- **Caveat that must be preserved:** the isochrone layer is sampled. A spatial fold whose
  origins mostly lack isochrone coverage is not equivalent to a fully covered fold; fold-level
  coverage percentages should be reported alongside stability metrics.

### Obour City (217 origins)

- 217 / 10 ≈ 21.7, so **10 folds are only marginally** above the 20-origin floor and some
  folds may fall below it; a **smaller** fold count (≈5–7) is the safer expectation.
- **Caveat that must be preserved:** sparse POI coverage means low-magnitude accessibility
  values are expected in this area; clustering stability here must be interpreted with that
  documented limitation, and low accessibility must **not** be reported as confirmed service
  absence.

---

## 6. Recommended validation configurations

`design_recommendation` — proposed starting points to be **confirmed by running the runner**
in §12. These are deliberately conservative; the utilities derive the authoritative answer
from actual coordinates.

| Area | Proposed block size | Proposed folds | Rationale |
| --- | --- | --- | --- |
| Heliopolis | 500 m | 3–5 | Small sample (140); avoid tiny folds. |
| Nasr City | 500 m | 5–10 | Large sample (1,045); supports many spatial folds. |
| Obour City | 500 m | 5 | Moderate sample (217); stay clear of the 20-origin floor. |

**Selection criteria (`verified_by_source_inspection`).** The runner does **not** apply the
proposed sizes above; those are context only. It scores every feasible `(block size, fold count)`
pair on the five components in §4.3 (distinct spatial blocks and their size distribution, fold
origin-count balance, descriptive geographic separation, number of usable folds, spatial coverage
/ feasibility, and study-area sample size). The selected configuration, its component scores, all
scored candidates, the weights, the rationale and the separation limitations are written to the
diagnostics so a reviewer can reproduce the choice. **No block size — 500 m included — is forced.**

**Fold-count feasibility (all `requires_manual_runtime_verification`):** a configuration is
feasible only when *every* fold has ≥ `min_origins_per_fold` (20) origins and ≥
`min_blocks_per_fold` (1) block. Infeasible configurations are reported with a reason, never
silently dropped.

**Not defensible (`design_recommendation`):** any design that (a) splits a single block across
folds, (b) uses fewer than 2 folds, or (c) for Heliopolis requests more folds than the
20-origin floor allows. Also not defensible: a design chosen *only* because it maximises folds at
the cost of spatial coarsening (§4.3).

---

## 7. Clustering stability evaluation methodology

The future clustering phase is unsupervised, so supervised metrics do not apply. The design
provides the following building blocks (`verified_by_source_inspection`):

1. **Spatially separated subsampling** — `spatial_block_subsets` draws repeated subsets by
   sampling **whole blocks** (`bootstrap_subset_fraction = 0.6`, `bootstrap_repeats = 20`,
   seed `20260101`). Sampling blocks (not origins) keeps local dependence intact.
2. **Repeated spatial resampling** — the same routine, repeated, gives a stability
   distribution rather than a single number.
3. **Cluster stability across subsets** — compare two labellings with `compare_labelings`.
4. **Label-invariant comparison** — cluster labels are arbitrary identifiers, so comparisons
   are computed **only on the intersection of origin ids** and are **label-invariant**:
   `compare_labelings` returns **ARI** (`adjusted_rand_score`) and **NMI**
   (`normalized_mutual_info_score`) from scikit-learn. Comparing raw label values is explicitly
   avoided. Fewer than 2 shared origins raises an error.
5. **Cluster-size consistency** — `cluster_size_distribution` returns member counts
   independent of label values.
6. **Geographic distribution of assignments** — `cluster_geographic_extent` reports each
   cluster's centroid and bounding span (descriptive only).
7. **Sensitivity to block size** — run the whole procedure across the candidate block sizes so
   conclusions are not tied to one arbitrary grid.

**Comparing results across samples with different origins.** Two runs generally contain
different origin sets. `compare_labelings` intersects the origin ids first and scores only the
shared origins; ARI/NMI are then meaningful because they are invariant to label permutation.
The shared-origin count is reported so a reader can judge how much overlap the comparison
actually rests on.

**Silhouette — supplementary only (`design_recommendation`, limitation documented).**
Silhouette is an *internal* index; it rewards compact, well-separated geometry in the chosen
feature space and is sensitive to feature scaling and to the (unscaled, un-normalised) units
used here. It must not be used as a stand-alone selection criterion, and any use of it must
state that features are **not** scaled in the current pipeline.

**Spatial contiguity is not automatically desirable** (`design_recommendation`). The purpose
is to *observe* whether clusters are geographically concentrated or fragmented — not to force
contiguity. `cluster_geographic_extent` is descriptive for exactly this reason.

**No model is trained in Phase 8.3.** The utilities above are support code for the future
phase.

---

## 8. Feature redundancy formula audit

Source files inspected: `geospatial/scoring/dimensions.py`,
`geospatial/scoring/normalization.py`, `geospatial/config/walkability.yaml`. All findings in
this section are `verified_by_source_inspection`.

Shared context: the connectivity buffer radius (`conn_radius_m`) and the density buffer radius
(`dens_radius_m`) are **both 500 m** (`walkability.yaml`), so

```
conn_area_sqkm = dens_area_sqkm = π · (500/1000)² = 0.785398 km² (constant)
```

Phase 8.2 empirical support (`from_existing_report`) — Pearson/Spearman for the flagged pairs:

| Group | Pair | Heliopolis | Nasr City | Obour City |
| --- | --- | --- | --- | --- |
| A | `local_intersections_3plus` ↔ `intersection_density_per_sqkm` | 1.0000 | 1.0000 | 1.0000 |
| A | `local_real_nodes` ↔ `local_intersections_3plus` | 0.996/0.991 | 0.989/0.990 | 0.986/0.987 |
| B | `local_physical_length_km` ↔ `local_network_density_km_per_sqkm` | 1.0000 | 1.0000 | 1.0000 |
| C | `three_way_plus_pct` ↔ `non_dead_end_pct` | 0.985/0.963 | 0.977/0.986 | 0.913/0.927 |
| D | `acc_band_15m_score` ↔ `active_categories_15m` | 0.971/0.850 | 0.974/0.976 | 0.889/0.903 |

### Group A — Intersection metrics

**Formulas (source).**
- `local_real_nodes` = count of real (non-virtual) undirected graph nodes intersecting the
  500 m buffer (`dimensions.py` L183–L184, L217).
- `local_intersections_3plus` = count of those nodes with undirected degree ≥ 3 (L187, L218).
- `intersection_density_per_sqkm` = `local_intersections_3plus / conn_area_sqkm` (L108, L189, L219).

**Relationship.** `intersection_density_per_sqkm` and `local_intersections_3plus` are a
**shared-denominator / exact constant-scale dependency** — the denominator is fixed, so the two
carry identical information up to rounding (hence `r ≈ 1.0000`). `local_real_nodes` vs
`local_intersections_3plus` is a **structural superset** (intersections are a degree-filtered
subset).

**Clustering implications / recommendation.** Including both members of the exact pair
**double-weights** the same intersection-count signal; a distance-based clustering can
overweight node counting. Recommendation: `future_ablation_experiment` — *retain now, record
the dependency, and test dropping the redundant member in a future ablation*. Nothing is
removed.

### Group B — Network length and density

**Formulas (source).**
- `local_physical_length_km` = sum of undirected edge lengths clipped to the 500 m buffer ÷ 1000
  (L205–L211, L222).
- `local_network_density_km_per_sqkm` = `local_physical_length_km / dens_area_sqkm` (L109, L212, L223).

**Relationship.** **Exact constant-scale dependency** (shared 0.785398 km² denominator) →
`r ≈ 1.0000`, consistent across all three areas.

**Clustering implications / recommendation.** Effectively one variable; including both
double-weights local street length. Recommendation: `future_ablation_experiment`.

### Group C — Street topology

**Formulas (source).**
- `three_way_plus_pct` = `100 · (nodes with degree ≥ 3) / local_real_nodes` (L187, L190, L220).
- `non_dead_end_pct` = `100 · (1 − (nodes with degree == 1) / local_real_nodes)` (L188, L191, L221).

**Relationship.** **Shared source variables** — identical denominator (`local_real_nodes`),
near-complementary numerators (degree ≥ 3 vs degree ≠ 1). They are **not** exact functions of
each other, which is why the correlation is strong but not 1.0.

**Output features vs. source variables (`verified_by_source_inspection`).** Group C's audited
**output features** are the two percentages only:
`features = ("three_way_plus_pct", "non_dead_end_pct")`. The variables the percentages are built
from — `local_intersections_3plus` (the numerator of `three_way_plus_pct`) and `local_real_nodes`
(the shared denominator) — are declared separately in
`source_variables = ("local_intersections_3plus", "local_real_nodes")`. Both are themselves real
Phase 8.1 indicators, but they are *not* output features of Group C, so the relationship
`three_way_plus_pct ↔ local_intersections_3plus` is expressed as a source-variable relationship
rather than a feature relationship.

**Schema and validation (`verified_by_source_inspection`).** `DependencyGroup` now carries a
`source_variables` field. `validate_group` checks that **both** `features` and `source_variables`
are known indicator names, that the two sets are **disjoint**, and that every relationship
endpoint is in `features ∪ source_variables`. Unknown output features still raise
`FeatureDependencyError`; an undeclared endpoint is a hard error; the relationship is **never**
silently removed and no exception is suppressed. Groups A, B and D are unchanged and the
`no_feature_removed` guarantee is preserved.

**Clustering implications / recommendation.** Strongly collinear, jointly encoding one topology
signal. Recommendation: `retain_with_review`.

### Group D — Accessibility and service diversity

**Formulas (source).**
- `acc_band_15m_score` = `Σ_cat category_weight[cat] · capped_ratio_score(reachable_cat_15m, category_target[cat])`
  (`dimensions.py` L32–L41; `normalization.py::capped_ratio_score` L11–L29;
  `walkability.yaml` accessibility targets/weights).
- `active_categories_15m` = count of eligible categories with `reachable_cat_15m > 0`
  (`dimensions.py` L73–L76, L90).

**Relationship.** **Shared source variables** — both derive from the same
`reachable_{category}_15m` counts; one is a weighted capped magnitude, the other a non-zero
tally. Strong but not exact.

**Clustering implications / recommendation.** A magnitude and a breadth count partly encode
the same reachability. Recommendation: `retain_with_review`.

### Special case — `active_categories_15m` low uniqueness (Nasr City)

Phase 8.2 (`from_existing_report`): 6 distinct values across 1,045 origins, unique ratio
≈ 0.5742% (below the 0.01 low-unique-ratio threshold).

**Assessment (`verified_by_source_inspection`):** with 5 eligible categories
(`walkability.yaml` → `service_diversity.eligible_categories`) the feature is a bounded integer
that can take only the values 0–5 — **6 possible values**. The observed 6 distinct values
exactly exhaust that range. The low unique ratio is therefore a **legitimate structural
property** of a discrete bounded scale, **not** a data-quality defect.

**Action: retain.** No automatic removal. (`ACTIVE_CATEGORIES_ASSESSMENT.recommendation = "retain"`.)

### Additional observations (`design_recommendation` / `from_existing_report`)

- **Nested accessibility bands.** `acc_band_5m_score`, `acc_band_10m_score` and
  `acc_band_15m_score` come from nested reachable counts (5 m ⊂ 10 m ⊂ 15 m), so they are
  monotone-related even though they are not listed as a redundancy pair in the Phase 8.2
  groups.
- **Dimension-level note.** Phase 8.2 also reports a dimension-level correlation of
  `connectivity_score` ↔ `network_density_score` ≈ 0.833 (Pearson, Nasr City), consistent with
  both dimensions being built on the same physical street graph. Recorded as an observation, not
  a redundancy group.
- **Composite targets.** `walkability_score` and the four dimension scores are deterministic
  weighted means of these indicators and must never be used as a supervised target or alongside
  their own sub-indicators without an explicit redundancy decision.

---

## 9. Leakage prevention rules

`verified_by_source_inspection` — enforced in `spatial_validation.py`.

- **Why neighbours must not be split.** Under positive spatial autocorrelation (§2), adjacent
  origins are near-duplicates. Distributing them indiscriminately across subset boundaries
  leaks information and inflates apparent stability. Therefore the **block** is the atomic unit.
- **Block assignment.** Square blocks on the metric (`EPSG:32636`) grid via `assign_spatial_blocks`;
  the grid origin is the CRS false origin, so it does not depend on the sample.
- **Whole-block folds.** `build_spatial_folds` assigns entire blocks to folds;
  `assert_blocks_within_single_fold` raises if any block spans > 1 fold, and
  `assert_no_origin_in_multiple_folds` raises if any origin appears twice.
- **Eligible cohort resolution.** The Phase 8.1 `{area}_feature_metadata.csv` is a **full
  inventory** and must never be read whole. Phase 8.3 keeps only the origins flagged for the
  requested profile (`included_in_dimension_matrix` / `included_in_indicator_matrix`) and reports
  total / eligible / profile-included / excluded / missing-coordinate counts separately. If the
  cohort columns are absent, `CohortResolutionError` is raised — the full inventory is **never**
  substituted silently.
- **No duplicate counting.** `origin_id` uniqueness is enforced in `load_origin_metadata` before
  the cohort is built, so selecting eligible origins against their coordinates is one-to-one and
  cannot double-count rows.
- **Missing coordinates.** `split_valid_coordinates` separates rows with missing/non-finite
  coordinates and returns them for reporting; they are **never imputed** and never bucketed.
  `assign_spatial_blocks` leaves a null block id for such rows.
- **Profile independence.** The two feature profiles are never merged; spatial utilities consume
  coordinates and labels only.
- **Study-area boundaries.** `assert_allowed_area` is called *before* any filesystem access, and
  `obour_city_nuca` is always rejected. Areas are processed separately.
- **Feature construction vs validation.** Feature construction (Phase 2–5) has already happened;
  Phase 8.3 only partitions origins. Construction is never re-run on a validation subset.
- **Fitted preprocessing.** **None** is introduced in this phase. If a future model workflow
  introduces fitted preprocessing (e.g. scaling), every such decision **must be learned from the
  relevant training subset only** and applied to the held-out subset — never fit on the full
  dataset. This is stated here as a forward-looking rule; it is not implemented (and must not be)
  in Phase 8.3.

---

## 10. Known limitations

- **No runtime evidence.** All feasibility numbers, recommended fold counts, and expected
  outputs are proposals until §12 is run.
- **Moran's I is area-level and score-level.** It summarises the aggregate Walkability score,
  not each feature; it is not a substitute for feature-level dependence checks.
- **Sampled isochrones (Nasr City).** Fold-level results are affected by incomplete isochrone
  coverage; coverage must be reported with stability.
- **Sparse POIs (Obour City).** Low accessibility magnitudes are expected and must not be read
  as confirmed absence of real-world services.
- **Small sample (Heliopolis).** High fold counts are statistically fragile; conservative fold
  counts are recommended.
- **Blocks approximate geography.** Square grid blocks ignore street network and land-use
  discontinuities; they are a reproducibility-oriented approximation, not a travel-time
  partition.
- **Whole-block assignment does not guarantee a fold gap.** Keeping blocks intact prevents
  adjacent origins from straddling a boundary, but two folds can still contain neighbouring
  blocks. The observed minimum inter-fold distance is reported as evidence, not as a guarantee.
  Phase 8.3.1 provides an **opt-in, exclude-only** train/validation gap (`spatial_gap_min_m`,
  default 0) that enforces separation by excluding nearby training origins and reports per-fold
  retained/excluded counts; the default introduces no arbitrary distance and excludes nothing
  (§1.2, §4.4). No spatial-gap value is claimed authoritative — the project has no measured
  feature-level autocorrelation range.
- **Silhouette caveat.** See §7 — internal index, scale-sensitive, supplementary only.
- **`obour_city_nuca` excluded** and remains pending; it is never processed.

---

## 11. Implementation details

New modules (`write`, no edits to Phase 8.1/8.2 artifacts):

| File | Purpose |
| --- | --- |
| `geospatial/clustering/spatial_validation.py` | Spatial block assignment, serpentine whole-block fold construction, fold feasibility diagnostics, block-size candidate evaluation, multi-criteria recommendation logic, leakage assertions, repeated block subsampling, ARI/NMI label comparison, Phase 8.1 cohort resolution, diagnostics writer. |
| `geospatial/clustering/feature_dependency.py` | Groups A–D formula audit (with `features` vs `source_variables`), `active_categories_15m` special case, dependency report builder. |
| `scripts/run_phase8_3_spatial_validation.py` | Reproducible CLI runner: resolves each profile's eligible cohort, writes per-profile diagnostics → `data/processed/ml/phase8_3/`; writes the dependency audit JSON last. |
| `tests/test_phase8_3_spatial_validation.py` | Focused unit tests (synthetic, in-memory). **Not executed.** |

Modified files:

| File | Change |
| --- | --- |
| `geospatial/clustering/feature_dependency.py` | Added the `source_variables` field to `DependencyGroup`; populated it for Groups A–D (Group C declares its two source variables); rewrote `validate_group` to validate features **and** source variables, enforce disjointness, and accept relationship endpoints drawn from either set. Groups A/B/D logic otherwise unchanged. |
| `geospatial/clustering/spatial_validation.py` | Added the Phase 8.1 cohort constants, `CohortResolutionError`, `spatial_gap_min_m`, `cohort_accounting` / `profile_cohort_ids` / `profile_cohort_comparison` / `load_origin_metadata` / `load_origin_cohort_metric`, `_fold_separation_metrics`, `_configuration_metrics` / `_score_configuration` / `_separation_limitations`, `build_profile_section`; rewrote `recommend_fold_configuration`; extended `build_spatial_folds` diagnostics; rewrote `write_validation_diagnostics`; extended `__all__`. |
| `scripts/run_phase8_3_spatial_validation.py` | Runner now iterates areas × profiles, resolves each profile's eligible cohort, and writes self-describing per-profile diagnostics with cohort accounting. |
| `geospatial/clustering/__init__.py` | Added the revised Phase 8.3 imports and extended `__all__` with the new public names. No existing export changed. |
| `tests/test_phase8_3_spatial_validation.py` | Updated the group-schema test for `source_variables`; replaced the obsolete "more folds, then smaller blocks" recommendation test with a multi-criteria test; added Group C source-variable tests, cohort-resolution tests and the profile-section diagnostics test. **Not executed.** |

Phase 8.3.1 additions (this revision, `verified_by_source_inspection`):

| File | Change |
| --- | --- |
| `geospatial/clustering/spatial_validation.py` | Added `SPATIAL_GAP_CANDIDATES_M = (0, 250, 500)`, `min_retained_training_fraction`, `_nearest_distances`, `apply_spatial_gap`; extended `_fold_separation_metrics` with `mean_inter_fold_nearest_origin_distance_m`; `evaluate_fold_configurations` now stores `entry["gap"]` and flips configurations infeasible when retention is too low; `_configuration_metrics` / `_score_configuration` / `_separation_limitations` / `recommend_fold_configuration` use the retention-based separation when a gap is enforced; `write_validation_diagnostics` records `phase_revision: "8.3.1"` and a `spatial_gap` block; `build_profile_section` records a `separation` block; `__all__` extended with `apply_spatial_gap` / `SPATIAL_GAP_CANDIDATES_M`. |
| `geospatial/clustering/__init__.py` | Re-export `apply_spatial_gap` and `SPATIAL_GAP_CANDIDATES_M`. |
| `scripts/run_phase8_3_spatial_validation.py` | Added `--spatial-gap-m` and `--min-retained-training-fraction`; builds a config via `dataclasses.replace` and threads the gap through the evaluation, recommendation, profile sections and diagnostics writer. |
| `tests/test_phase8_3_spatial_validation.py` | Added Phase 8.3.1 tests: actual geographic distance calculations, spatial-gap enforcement (incl. inclusive boundary), whole-block integrity, no train/validation overlap, exclusion/retention accounting, infeasible configurations, recommendation scoring behaviour, zero-gap backward compatibility, and separate profile sections. **Not executed.** |
| `docs/phase8/phase8_3_1_spatial_gap_remediation.md` | New audit + design document for the spatial-gap remediation. |

Design notes (`verified_by_source_inspection`):

- Name-collision avoidance: the new module exports `DEFAULT_SPATIAL_CONFIG` and
  `resolve_validation_output_dir` (not `DEFAULT_CONFIG`/`resolve_output_dir`, which belong to
  Phase 8.2) so `geospatial.clustering` has no duplicate names.
- `EVIDENCE_KINDS` is defined in both new modules with identical values; `__init__.py` re-exports
  the single definition from `feature_dependency`.
- Metric reprojection is the only geopandas-dependent step and is imported **locally** inside
  `reproject_to_metric` to keep module import cheap.
- Block assignment, fold construction, subsampling and comparison are pure NumPy/pandas and do
  not require geopandas.

---

## 12. Manual execution and verification instructions

> **These commands are provided for you to run manually. They were NOT executed here.** No
> result is claimed. Use the project virtual environment interpreter.

**1. Import smoke test (verifies the new exports wire up):**

```powershell
geospatial/.venv/Scripts/python.exe -c "import geospatial.clustering as c; assert 'DEFAULT_SPATIAL_CONFIG' in c.__all__ and 'build_dependency_report' in c.__all__; print('clustering exports ok', len(c.__all__))"
```

**2. Focused Phase 8.3 tests (synthetic data only):**

```powershell
geospatial/.venv/Scripts/python.exe -m pytest tests/test_phase8_3_spatial_validation.py -v
```

**3. Run the Phase 8.3 diagnostics runner (no model is trained):**

```powershell
geospatial/.venv/Scripts/python.exe scripts/run_phase8_3_spatial_validation.py --area all
```

Single area, e.g.:

```powershell
geospatial/.venv/Scripts/python.exe scripts/run_phase8_3_spatial_validation.py --area heliopolis
```

With an enforced train/validation spatial gap (Phase 8.3.1; writes to a **separate** directory so
the Phase 8.3 baseline diagnostics are preserved):

```powershell
geospatial/.venv/Scripts/python.exe scripts/run_phase8_3_spatial_validation.py --area all --spatial-gap-m 500 --min-retained-training-fraction 0.5 --output-dir data/processed/ml/phase8_3_1
```

(Replace `--spatial-gap-m 500` with `250` to try one origin grid cell. The default
`--spatial-gap-m 0` reproduces the legacy diagnostics exactly.)

**Expected output files**

- `data/processed/ml/phase8_3/heliopolis_spatial_validation_diagnostics.json`
- `data/processed/ml/phase8_3/nasr_city_spatial_validation_diagnostics.json`
- `data/processed/ml/phase8_3/obour_city_spatial_validation_diagnostics.json`
- `data/processed/ml/phase8_3/phase8_3_feature_dependency_report.json`
- log: `data/reports/phase8/phase8_3_spatial_validation.log`

Each diagnostics file has a top-level `profiles` object with one self-describing section per
Phase 8.1 profile (`dimension` and `indicator`), a `cohort_comparison` block, and a `spatial_gap`
block (with `phase_revision: "8.3.1"`). A failed run writes **no**
`phase8_3_feature_dependency_report.json` (it is written last), so a stale dependency report can
never be mistaken for a successful new run. Running with the **default** `--output-dir`
`data/processed/ml/phase8_3` **overwrites** the existing Phase 8.3 diagnostics (same filenames);
pass a distinct `--output-dir` to keep them as a historical baseline.

**Conditions to inspect in the output**

- In each `profiles.<profile>.cohort`, confirm `total_origins`, `eligible_origins`,
  `included_in_profile`, `excluded_origins`, `excluded_not_eligible` and
  `excluded_missing_coordinates` are reported **separately**. The `included_in_profile` count
  should equal the Phase 8.1 matrix rows (Heliopolis 140, Nasr City 1 045, Obour City 217) — a
  count equal to the full inventory (147 / 1 454 / 279) means the wrong cohort was used.
- Confirm `cohort_comparison.profiles_have_identical_origin_ids` documents whether the two
  profiles share identical eligible ids (do not assume).
- `excluded_missing_coordinates` should be **0** for all three areas (coordinates are expected
  to be complete); a non-zero value indicates missing coordinates that were excluded, **not**
  imputed.
- Per area/profile, read `recommendation.recommended.block_size_m` and `.n_folds`, plus
  `recommendation.recommended.component_scores`, `recommendation.candidates`, `weights`,
  `rationale` and `limitations` — these are derived from actual coordinates and may differ from
  the conservative proposals in §6.
- Confirm `feasible_fold_counts` and that infeasible fold counts carry a non-empty `reason`.
- When a gap is enforced, confirm the `spatial_gap` block records `enforced_gap_min_m`, that every
  feasible candidate under `evaluations[].candidate_folds[].gap` reports per-fold
  `retained_training_origins` + `excluded_training_origins == candidate_training_origins` and
  `blocks_split_across_folds == 0`, and that `recommendation.recommended.meets_spatial_gap_min`
  reflects the achieved `retained_min_validation_distance_m`.
- Cross-check that the recommended configuration satisfies the §9 leakage invariants (the tests
  assert them directly).
- In `phase8_3_feature_dependency_report.json`, confirm `"no_feature_removed": true`, that
  Groups A and B are labelled `shared_denominator`, and that Group C declares
  `source_variables` containing `local_intersections_3plus` and `local_real_nodes`.

---

## 13. What Phase 8.3 does not do

- It does **not** train, fit, or evaluate any clustering (or any other) model.
- It does **not** remove, add, or modify any feature.
- It does **not** modify the Phase 8.1 feature matrices or regenerate them.
- It does **not** modify Phase 8.2 outputs.
- It does **not** modify Phase 2–5 source data, methodology, or outputs.
- It does **not** impute, normalise, scale, or otherwise transform feature values.
- It does **not** use the deterministic Walkability score (or any dimension score) as a
  supervised target.
- It does **not** introduce synthetic labels or fabricated ground truth.
- It does **not** introduce fitted preprocessing.
- It does **not** process `obour_city_nuca`.
- It does **not** merge the dimension-level and indicator-level profiles.
- It does **not** claim any runtime verification — **no scripts, pipelines, notebooks, or tests
  were executed.**

---

*Evidence legend: `verified_by_source_inspection` · `from_existing_report` · `design_recommendation` · `requires_manual_runtime_verification`. Items requiring manual runtime verification are flagged inline and are not presented as measured results.*
