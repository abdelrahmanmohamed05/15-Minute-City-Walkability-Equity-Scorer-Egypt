# Phase 8.5 — Clustering Validation & Profiling

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt
**Phase:** 8.5 — spatial-fold validation & descriptive profiling of the Phase 8.4 clusters
**Status:** implementation complete; **not executed** (see §11)

> **Execution statement.** No scripts, pipelines, notebooks, tests or terminal commands
> were executed while producing this phase. Everything below is the result of **static
> source inspection**, the **existing Phase 8.1 / 8.2 / 8.3.1 / 8.4 artifacts**, or
> **explicit design decisions** encoded in the new module. Nothing here is presented as
> runtime-verified. Where a statement depends on running code it is tagged
> `requires_manual_runtime_verification`.

## Evidence tags

| Tag | Meaning |
| --- | --- |
| `verified_by_source_inspection` | Read directly from the named source file(s). |
| `from_existing_report` | Taken from a previously generated Phase 8.1 / 8.2 / 8.3.1 / 8.4 artifact. |
| `design_decision` | A documented choice made by this phase's implementation. |
| `requires_manual_runtime_verification` | Cannot be confirmed without running the utilities. |

---

## 1. Scope and guardrails

Phase 8.5 asks a deliberately narrow, honest question about the **exploratory** Phase 8.4
clusters: *are they stable under the project's own whole-block spatial folds, and what do
the discovered groups look like in the original feature space?*

- **Read-only inputs.** Every Phase 2–8.4 artifact is read, never written. All Phase 8.5
  output lives under `data/processed/ml/phase8_5/`.
- **No new target.** `walkability_score` is never a clustering feature, a validation
  target or ground truth. The Phase 8.4 baseline clustering is a **descriptive reference**,
  not independent truth.
- **Two independent profiles.** Dimension-level and indicator-level validation/profiling
  run as separate workflows and are never merged.
- **Study areas are never combined.** Each area is validated on its own population;
  `obour_city_nuca` is never loaded.
- **Spatial folds are reused verbatim.** Fold membership comes from the existing Phase 8.3.1
  whole-block fold design (same block size, same fold count, same enforced spatial gap).
- **No silent substitution.** Algorithms without a native prediction rule receive a
  *documented* assignment procedure; unsupported methods are reported as unsupported.
- **Report the failure.** An infeasible fold is recorded with an explicit reason and no
  stability score is fabricated from invalid label vectors.
- **Internal metrics are not proof.** This phase does not establish scientific validity.

**Out of scope (not implemented here):** Phase 8.6 explainability, Phase 8.7 supervised
prediction, Phase 8.8 external data integration. No maps are produced and the frontend is
untouched.

---

## 2. Inputs (inspected, read-only)

`verified_by_source_inspection`, `from_existing_report`.

| Input | Location | Use |
| --- | --- | --- |
| Phase 8.4 clusters | `data/processed/ml/phase8_4/{area}/{profile_level}/{area}_{profile_level}_clusters.csv` | descriptive reference labels (`origin_id`, `cluster_label`, `is_noise`) |
| Phase 8.4 selection | `…_selection.json` | recommended algorithm / cluster count (`recommended_configuration`) |
| Phase 8.4 preprocessing | `…_preprocessing.json` | recorded scaler + feature names |
| Phase 8.3.1 diagnostics | `data/processed/ml/phase8_3_1_gap_{0,500}/{area}_spatial_validation_diagnostics.json` | recommended block size, fold count, fold cohort counts, gap accounting |
| Phase 8.1 metadata | `data/processed/ml/{area}_feature_metadata.csv` | `origin_id`, `orig_lon`, `orig_lat`, `eligibility_status`, profile-inclusion flags |
| Phase 8.1 features | `data/processed/ml/{area}_{dimension,indicator}_features.csv` | original (unscaled) feature values for profiling |

**Important reconstruction note (`design_decision`).** The Phase 8.3.1 diagnostics store
**counts only, not origin-id lists**. Phase 8.5 therefore **recomputes the whole-block fold
assignment deterministically** with the Phase 8.3.1 functions (`assign_spatial_blocks`,
`build_spatial_folds`, `apply_spatial_gap`) using the recorded block size and fold count, and
then **reconciles** the reconstructed counts against the recorded diagnostics
(`_reconcile_with_diagnostics`). A mismatch is recorded as a limitation, never hidden.

---

## 3. Spatial stability validation

`verified_by_source_inspection`, `design_decision`.

For each (study area, feature profile) the **Phase 8.4 recommended configuration** is
evaluated under the Phase 8.3.1 folds, **independently for each study area and profile**:

1. Reconstruct the whole-block fold plan for the requested gap using the recorded block
   size and fold count (`build_spatial_fold_plan`).
2. For each held-out fold, form the training partition as the complement of the validation
   fold **minus** any training origins within `gap_m` of a validation origin
   (`_retain_training_partition`, mirroring `apply_spatial_gap`). Whole-block membership is
   never changed and no origin is moved or imputed.
3. Fit the scaler on the **retained training origins only** and transform both partitions.
4. Fit the clustering model on the retained training origins and assign the held-out
   validation origins (see §4).
5. Compare the held-out assignment to the reference labelling with label-invariant metrics.

Both configurations are evaluated:

- **Gap 0** — baseline (no train/validation separation enforced).
- **Gap 500** — sensitivity configuration.

> **Caveat.** Gap 500 is an origin-level Euclidean separation sensitivity test only. It is
> **not** an empirically estimated autocorrelation range and does **not** prove that
> observations are independent.

**Heliopolis limitation (`from_existing_report`).** Heliopolis has only **7 spatial blocks
and 2 folds** at the selected configuration (block size 2000 m). At Gap 500 the minimum
retained training fraction was **0.64**. These results may be too limited for strong
generalization claims. Phase 8.5 reports this limitation and still reports the fold-level
result (it does not force a stability score when a fold is infeasible).

---

## 4. Held-out assignment procedure

`design_decision`, `verified_by_source_inspection`.

Clustering algorithms differ in whether they can assign *new* origins:

| Algorithm | Method | Rationale |
| --- | --- | --- |
| K-Means | `kmeans_native_predict` | Native prediction rule; the model is fit on retained training origins and each held-out origin is assigned with `model.predict` (nearest centroid in scaled space). Same estimator and seed as Phase 8.4. |
| Agglomerative (ward) | `agglomerative_nearest_training_centroid` | No native `predict`. Each held-out origin is assigned to the **nearest training-cluster centroid** in the *scaled* feature space, computed from the retained training origins only. Assigning to a pre-existing cluster is not re-clustering and no different algorithm is substituted. |
| DBSCAN | `unsupported` | Density-based; an unseen origin has no defined core-point membership, so no deterministic assignment exists without substituting a different algorithm. Explicitly reported as unsupported. |
| Any other | `unsupported` | No documented deterministic assignment; reported as unsupported. |

**Leakage control.** Validation origins never influence the scaler fit or the model fit:
the scaler is fit on the retained training origins only, and the model is fit on the
(scaled) training partition only. Training and validation origin ids are disjoint by
construction.

**Infeasibility.** If the retained training partition is empty, or `k` is invalid for the
training size (`k < 2` or `k >= n`), the fold is recorded as **infeasible** with a reason —
no labels are fabricated.

---

## 5. Stability metrics and limitations

`design_decision`, `verified_by_source_inspection`.

Metrics are **label-invariant** — cluster ids are arbitrary and are never compared directly:

- **Adjusted Rand Index (ARI)** and **Normalized Mutual Information (NMI)** on the shared
  origin intersection (via the Phase 8.3.1 `compare_labelings`).
- **Best-permutation agreement fraction** (Hungarian assignment on the contingency matrix).
- **Cluster assignment consistency** across folds (`mean_consistency`, `pooled_consistency`).
- **Number of feasible folds** and their infeasible reasons.
- **Cluster count and cluster-size distribution.**
- **Unassigned validation origins** (excluded for missing / non-finite feature values).
- **Training retention and excluded-origin counts.**

Three distinct comparisons are kept separate:

1. **Agreement between two clusterings on the same origins** — ARI/NMI between two
   fold-trained clusterings on their shared training origins (`pairwise_training_agreement`).
2. **Agreement between held-out assignments and the reference** — ARI/NMI/agreement of the
   held-out assignments versus the descriptive reference labelling.
3. **Stability across spatial folds** — the distribution of (2) over the folds.

**Validity guards.** A score is produced only when the compared label vectors are valid:
at least `MIN_ORIGINS_FOR_SCORE = 2` shared origins **and** at least
`MIN_CLUSTERS_FOR_SCORE = 2` clusters in **both** vectors. Otherwise the comparison is
`None` — a single-cluster vector carries no agreement information and is never scored.

**Reference comparison caveat.** The held-out origins do **not** participate in fitting or
preprocessing, but the reference labelling is a **full-data clustering**, so held-out-versus-
reference agreement is optimistic in a subtle way: the reference was itself derived from all
origins (including the held-out ones). It is therefore reported as agreement with a
**descriptive reference labelling**, not with independent ground truth. Similarly, a
fold-trained clustering (fit on a subset) is not identical to the full-data clustering, so
the comparison is a stability probe, not an accuracy estimate. Cluster-label permutations are
handled by the label-invariant metrics and the best-permutation agreement (permuting one
labelling onto the other), never by comparing raw ids.

---

## 6. Cluster profiling

`design_decision`, `verified_by_source_inspection`.

For **every** Phase 8.4 baseline cluster, one row per (cluster, feature), using the
**original (unscaled) feature values**:

- number of origins; percentage of the study-area eligible origins;
- mean, median, standard deviation, interquartile range, minimum, maximum;
- missing-value count;
- `is_noise` — noise origins are reported as their own cluster and never merged into a
  regular one.

The **four dimension-level features** and the **eleven indicator-level features** are kept
strictly separate. No forbidden feature and no composite target (`walkability_score`) is
profiled. Profiles are **descriptive, not causal**.

---

## 7. Geographic interpretation

`design_decision`.

Where origin geometry is available (metric CRS **EPSG:32636**, metres), a descriptive
per-cluster geographic summary is produced:

- centroid (`centroid_x_m`, `centroid_y_m`) and bounding span (`span_x_m`, `span_y_m`,
  `bbox_area_m2`);
- mean within-cluster nearest-neighbour distance (`mean_nn_distance_m`) as a dispersion proxy;
- occupied grid cells and cells-per-origin as a concentration proxy (grid spacing
  `ORIGIN_GRID_SPACING_M` = 250 m).

These are descriptive only. Spatial contiguity is **not** assumed desirable, and no
neighborhood-level meaning is inferred without sufficient evidence. **No maps are created
and the frontend is not modified in this phase.**

---

## 8. Sensitivity analysis

`design_decision`.

The cross-area sensitivity table compares, **without declaring any configuration
superior**:

- **Gap 0 vs Gap 500** spatial validation (same area/profile);
- **Dimension-level vs indicator-level** clustering;
- the **K-Means baseline** recommendations;
- any other Phase 8.4 sensitivity variant **only if its outputs already exist** and its
  metadata is compatible.

Differences in cluster counts, stability, retention and profiles are recorded as
differences. A single metric never triggers an automatic superiority claim.

---

## 9. Output structure

`design_decision`. All outputs live under `data/processed/ml/phase8_5/`, organised by study
area and feature profile:

```
data/processed/ml/phase8_5/
├── phase8_5_summary.json                       # consolidated cross-area summary + caveats
├── phase8_5_sensitivity_comparison.csv         # per (area, profile, gap) sensitivity rows
└── {area}/
    └── {dimension_level|indicator_level}/
        ├── {area}_{profile}_spatial_fold_validation.csv   # per-fold metrics + accounting
        ├── {area}_{profile}_gap_comparison.csv            # per-gap aggregates
        ├── {area}_{profile}_stability_summary.json        # ARI/NMI + pairwise + limitations
        ├── {area}_{profile}_cluster_profiles.csv          # raw-value descriptive profiles
        ├── {area}_{profile}_cluster_sizes.csv             # cluster membership + shares
        ├── {area}_{profile}_geographic_summary.csv        # EPSG:32636 geographic summary
        ├── {area}_{profile}_validation_coverage.json      # validation coverage / exclusion
        └── {area}_{profile}_validation_metadata.json      # input artifacts + configuration
```

Every output preserves source origin ids and identifies its input artifact (the reference
clustering source paths and the Phase 8.3.1 diagnostics path are recorded in the metadata).

---

## 10. Scientific caveats (preserved verbatim)

The following caveats are embedded in the module (`VALIDATION_CAVEATS`,
`GAP_INTERPRETATION_NOTE`) and written into every relevant output.

**Heliopolis**
- 140 eligible origins.
- Only 7 spatial blocks and 2 folds at the selected configuration (block size 2000 m).
- At the Gap 500 sensitivity configuration the minimum retained training fraction was 0.64.
- These results may be too limited for strong generalization claims.

**Nasr City**
- 1,045 eligible origins.
- Isochrone coverage is limited to 250 of the 1,045 origins.
- Accessibility completeness must not be overstated.

**Obour City**
- 217 eligible origins.
- Only 19 mapped POIs exist across 3 of the 5 service categories.
- The active boundary is EG1413 only, not the full NUCA extent.
- Low observed accessibility cannot be interpreted as proof of real-world service absence.

**All areas**
- Gap 500 is a sensitivity configuration, not an empirically estimated autocorrelation range.
- Spatial gaps do not prove independence of observations.
- Internal clustering metrics do not establish scientific validity.
- Cluster profiles are descriptive, not causal.
- The Walkability Score is not ground truth.
- A failed or infeasible fold must be reported, not hidden.

---

## 11. Tests authored (not executed)

`tests/test_phase8_5_validation.py` (authored, **not run**) covers:

- spatial fold isolation and train/validation disjointness;
- Gap 0 / Gap 500 accounting (Gap 0 excludes nothing; Gap 500 excludes at least as much;
  fold membership identical across gaps);
- origin-id preservation and cohort partition reconciliation;
- scaler / model fit isolation (validation rows never influence training labels);
- held-out assignment behaviour (K-Means native predict; Agglomerative centroid rule;
  DBSCAN unsupported; invalid `k` rejected without fabricating labels);
- ARI/NMI validity and edge cases (permutation invariance, single-cluster, too-few-shared);
- cluster profiling statistics (raw values, noise separation, missing counts, denominators);
- geographic summary CRS handling (EPSG:32636, empty-frame schema);
- sensitivity comparison (no superiority claim);
- output schema and metadata (all files, columns, caveats, gap interpretation);
- preservation of all scientific caveats.

---

## 12. Limitations and infeasible analyses

- **Fold reconstruction.** Because the Phase 8.3.1 diagnostics store counts only, folds are
  recomputed deterministically and reconciled against the recorded counts. If a
  reconciliation ever fails, it is reported as a limitation
  (`requires_manual_runtime_verification` on the real areas).
- **Heliopolis.** With only 7 blocks and 2 folds, the number of independent held-out
  partitions is very small; a stability score from two folds is weak evidence. Reported, not
  inflated.
- **Gap 500 is a sensitivity configuration.** It is not an estimated autocorrelation range
  and does not establish independence.
- **Reference optimism.** Held-out-versus-reference agreement uses a full-data reference
  labelling; it is a stability probe against a descriptive reference, not an accuracy
  estimate.
- **No independent ground truth exists** for these exploratory clusters. Nothing in this
  phase is a validated classification, and no supervised model is trained.
