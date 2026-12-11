# Phase 8.6 — Clustering Explainability

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt
**Phase:** 8.6 — descriptive explainability of the exploratory Phase 8.4 clusters
**Status:** implementation complete; **not executed** (see §11)

> **Execution statement.** No scripts, pipelines, notebooks, tests or terminal
> commands were executed while producing this phase. Everything below is the result
> of **static source inspection**, the **existing Phase 8.1 / 8.4 / 8.5 artifacts**, or
> **explicit design decisions** encoded in the new module. Nothing here is presented as
> runtime-verified. Where a statement depends on running code it is tagged
> `requires_manual_runtime_verification`.

## Evidence tags

| Tag | Meaning |
| --- | --- |
| `verified_by_source_inspection` | Read directly from the named source file(s). |
| `from_existing_report` | Taken from a previously generated Phase 8.1 / 8.4 / 8.5 artifact. |
| `design_decision` | A documented choice made by this phase's implementation. |
| `requires_manual_runtime_verification` | Cannot be confirmed without running the utilities. |

---

## 1. Scope and guardrails

Phase 8.6 answers a deliberately narrow, honest question about the **exploratory**
Phase 8.4 clusters: *what descriptively distinguishes each discovered group, and how
much of that description is supported by the project's own spatial-fold stability
evidence?*

- **Read-only inputs.** Every Phase 2–8.5 artifact is read, never written. All Phase 8.6
  output lives under `data/processed/ml/phase8_6/`.
- **Not causal inference.** Every statement describes *measured* differences between
  groups of origins; no statement claims that any feature causes group membership.
- **Not supervised feature importance.** There is no target, no label to predict and no
  model to attribute. `walkability_score` is never a feature, a target, an explanatory
  variable or an importance source.
- **Not ground truth.** The Phase 8.4 clustering is an *exploratory, descriptive*
  grouping; the Phase 8.5 stability metrics describe internal consistency, not scientific
  validity.
- **Membership by `origin_id` only.** Clusters are joined to features by `origin_id`;
  row position is never used and one-to-one alignment is asserted.
- **Two independent profiles.** Dimension-level (4 features) and indicator-level
  (11 features) explainability run as separate workflows and are never merged.
- **Study areas are never combined.** Each area is explained on its own population;
  `obour_city_nuca` is never loaded.
- **No forbidden features.** The composite target, its classifications,
  identifier/coordinate/provenance columns, equity flags and the metric
  coordinate / block / fold design columns are rejected as explanatory features.
- **No imputation.** Missing feature values are excluded from statistics and reported as
  counts; they are never filled.
- **No coordinates as explanatory features.** Geography is reported only as *separate
  supporting context* in the project metric CRS (EPSG:32636).
- **Report the limitation.** Zero-variance groups, missing values, infeasible folds and
  absent stability artifacts are reported explicitly rather than hidden.

**Out of scope (not implemented here):** Phase 8.7 supervised prediction, Phase 8.8
external data integration. No maps are produced and the frontend is untouched.

---

## 2. Inputs (read-only)

`verified_by_source_inspection`, `from_existing_report`.

| Input | Location | Use |
| --- | --- | --- |
| Phase 8.4 clusters | `data/processed/ml/phase8_4/{area}/{profile_level}/{area}_{profile_level}_clusters.csv` | **primary** cluster membership (`origin_id`, `cluster_label`, `is_noise`) |
| Phase 8.4 selection | `…_selection.json` | recommended algorithm / cluster count + recorded `feature_names` |
| Phase 8.4 preprocessing | `…_preprocessing.json` | recorded scaler + feature names |
| Phase 8.1 features | `data/processed/ml/{area}_{dimension,indicator}_features.csv` | original (unscaled) feature values |
| Phase 8.1 metadata | `data/processed/ml/{area}_feature_metadata.csv` | `origin_id`, `orig_lon`, `orig_lat`, eligibility + profile-inclusion flags |
| Phase 8.5 stability summary | `data/processed/ml/phase8_5/{area}/{profile_level}/{area}_{profile_level}_stability_summary.json` | **supporting** Gap 0 / Gap 500 feasibility, ARI / NMI, retention, infeasible-fold reasons |
| Phase 8.5 validation metadata | `…_validation_metadata.json` | coverage context |
| Phase 8.5 gap comparison | `…_gap_comparison.csv` | presence check for the sensitivity table |

All inputs are read only. Missing Phase 8.5 artifacts are **reported** in the output and
**downgrade** the stability-aware interpretation conservatively (a missing stability
summary yields `insufficient_evidence`; a missing validation-metadata or gap-comparison
artifact fails `supported_across_folds` and therefore yields `partially_supported` or
`limited_evidence`); they are never silently replaced and never treated as success.

**Strict Phase 8.4 cluster-input validation.** Before any clustering is used, the raw
Phase 8.4 `clusters.csv` is validated by a Phase 8.6-specific layer
(`validate_and_load_reference_clustering`) rather than the shared Phase 8.5 loader, so the
shared behaviour is unchanged. It rejects null `origin_id` values; duplicate `origin_id`
values (including duplicates carrying **conflicting** cluster labels); missing or
non-integer cluster labels; a recorded / selected cluster count that disagrees with the
observed non-noise labels; feature names outside the Phase 8.1 profile allowlist; and
profile / preprocessing metadata that disagrees with the corresponding Phase 8.1 / 8.4
artifacts. Every failure raises `ClusterInputValidationError` naming the exact artifact and
the failed check; records are never silently dropped or collapsed. The per-area validation
report is stored under `metadata.cluster_input_validation`.

---

## 3. §4.1 Cluster feature profiles (raw values)

`verified_by_source_inspection`, `design_decision`.

Two self-describing tables are produced per (area, profile), using the **original,
unscaled** feature values:

- `*_area_wide_feature_profile.csv` — one row per feature describing the whole clustered
  cohort (`scope = area_wide`). This is the comparison baseline, not a cluster.
- `*_cluster_feature_profiles.csv` — one row per (cluster, feature) (`scope = cluster`),
  reusing the Phase 8.5 `build_cluster_profiles` convention: `n_origins`,
  `pct_of_eligible`, `mean`, `median`, `std`, `iqr`, `min`, `max`, `missing_count`.

`pct_of_eligible` divides by the eligible / profile-included cohort size. Missing values
are excluded from statistics and reported as `missing_count`; they are never imputed. The
noise label (when present) is profiled as a group but is never interpreted (see §5).

---

## 4. §4.2 Cluster distinguishing features

`verified_by_source_inspection`, `design_decision`.

For every (cluster, feature) the cluster is compared against the **complement** (all other
clustered origins in the same area cohort). Distinction is computed over the **unique**
cluster labels only, so each actual cluster is processed exactly once and each feature is
evaluated exactly once per cluster; the emitted table therefore contains exactly one row
per `(cluster_label, feature_name)` pair (no duplicated records). The per-row metrics
(`*_feature_distinction_metrics.csv`) are:

| Column | Definition |
| --- | --- |
| `mean_difference` | `mean_cluster − mean_complement` (raw scale) |
| `median_difference` | `median_cluster − median_complement` (raw scale) |
| `mean_difference_vs_area` | `mean_cluster − area_wide_mean` (descriptive context; the cluster is part of the area-mean, so this is not an independent group contrast) |
| `pooled_std` | pooled within-group standard deviation, `sqrt(((n_c−1)·s_c² + (n_k−1)·s_k²) / (n_c+n_k−2))` |
| `standardized_mean_difference` | Cohen's d = `mean_difference / pooled_std` (defined only when a defensible pooled spread exists) |
| `normalized_separation_score` | `\|mean_c − mean_k\| / (\|mean_c − mean_k\| + pooled_std)` ∈ [0, 1] (defined only when a defensible pooled spread exists) |
| `undefined_reason` | machine-readable reason emitted when a standardized quantity is undefined |
| `direction` | `higher` / `lower` / `similar` from `mean_difference_vs_area` against `direction_epsilon` |

**Three kinds of quantity that must not be conflated.**

1. **Raw descriptive differences** — `mean_difference`, `median_difference` and
   `mean_difference_vs_area`. Always reported, on the raw (unscaled) feature scale. They
   are **not** comparable across features with different units and are **not** standardized.
2. **Defined standardized effect sizes** — `standardized_mean_difference` (Cohen's d).
   Reported only when a pooled within-group standard deviation can be formed defensibly.
3. **Undefined separation metrics** — `standardized_mean_difference` and
   `normalized_separation_score` are both reported as `None`, accompanied by an explicit
   `undefined_reason`, whenever a defensible pooled spread cannot be formed.

**Key honesty points.**

- **Raw differences are not comparable across features with different units.** Cross-feature
  ranking therefore uses **only** the unit-free `normalized_separation_score`.
- **No significance test is claimed.**
- **Undefined is reported as undefined, not coerced.** The effect size and the separation
  score are set to `None` (with `undefined_reason`) whenever the pooled spread cannot be
  defended, namely when:
  - either group has fewer than two non-missing observations (a singleton can never
    receive a valid maximal separation score);
  - the pooled standard deviation is missing or non-finite; or
  - the pooled standard deviation is **zero or numerically indistinguishable from zero**
    (`≤ 1e-12`), i.e. the groups are constant.
- **Constant-but-different groups are never maximally standardized.** When two constant
  groups have different values, the raw means still differ and the raw descriptive
  differences are reported, but no standardized distinction is asserted — the separation
  score and Cohen's d are `None` rather than an artificially maximal `1.0`.
- **Constant-but-identical groups** are likewise not reported as a strong distinction.
- **Undefined scores never enter ranking as if valid.** `is_top_k` is gated on the
  separation score being defined; undefined rows are excluded from the "top-k" flag and
  from the within-cluster ordering.
- **Missing values are excluded and counted** (`cluster_missing_count`).
- **Noise groups** are computed but flagged with `is_noise` and excluded from ranking.

`*_feature_distinction_ranking.csv` ranks features within each **non-noise** cluster by
`normalized_separation_score`, breaking ties with `|Cohen's d|` then the feature name (a
deterministic, stable order). Only features with a **defined** separation score enter the
ranking; `rank`, `rank_tied` and `is_top_k` (top `top_k_features`, default 3) are emitted.

---

## 5. §4.3 Cluster interpretation summaries

`verified_by_source_inspection`, `design_decision`.

`*_cluster_interpretation_summaries.json` summarises each cluster from the **actual
computed statistics**, using explicit, uniform thresholds (reported alongside the observed
distribution of separation scores):

| Band | Condition (`normalized_separation_score`) |
| --- | --- |
| `distinguishing` | `>= distinguishing_separation_threshold` (default 0.50) |
| `moderate` | `>= moderate_separation_threshold` (default 0.15) |
| `area_similar` | otherwise |
| `uncertain` | score undefined (missing values / degenerate variance) |

Per cluster the summary reports `distinguishing_features`, `moderate_features`,
`high_features`, `low_features`, `area_similar_features`, `uncertain_features`, a
**neutral feature-derived** `neutral_profile_label`, a descriptive `feature_reliability`
flag and `notes`:

| `feature_reliability` | Rule |
| --- | --- |
| `noise_group` | label is the clustering noise label |
| `data_limited` | not noise **and** `n_origins < min_cluster_size_for_interpretation` (default 5) |
| `reliable_descriptive` | not noise, size sufficient, **and** at least one feature meets the distinguishing threshold |
| `weak` | not noise, size sufficient, no distinguishing feature but at least one moderate feature |
| `no_separation` | not noise, size sufficient, no feature reached the moderate threshold |

**Neutral labelling.** Labels are built only from `direction` + feature name and never
encode a value judgement. The prefix is chosen to match the evidence actually present so a
moderate (or data-limited) cluster is never described as distinguishing:

| Condition | Label prefix |
| --- | --- |
| `reliable_descriptive` (≥1 distinguishing feature, reliability passed) | `Distinguishing profile: ` |
| moderate features only (no distinguishing feature) | `Moderate profile differences: ` |
| distinguishing feature present but reliability insufficient (e.g. data-limited) | `Data-limited profile: ` |
| noise label | `Noise group (not an interpretable cluster)` |
| nothing reliable | `No clear distinguishing feature profile` |

`Distinguishing profile` is therefore used **only** when at least one feature both meets
the configured distinguishing threshold **and** the cluster passes the reliability checks;
otherwise the neutral `Moderate profile differences` / `Data-limited profile` wording is
used. Every generated label is passed through `assert_neutral_label`, which rejects a
banned token set (`income`, `poor`, `wealthy`, `safe`, `crime`, `segregat`, …). No income,
socio-economic, safety or equity category is ever asserted. When no feature clears the
thresholds the summary says so explicitly (`"No clear distinguishing feature profile"`)
rather than forcing a label.

---

## 6. §4.4 Dimension vs indicator comparison

`verified_by_source_inspection`, `design_decision`.

`{area}_dimension_vs_indicator_comparison.json` compares the two profiles **within** one
area. Cluster identifiers are arbitrary and produced independently by each run, so
**no cluster-id matching is performed**. The comparison works only at the level of:

- per-profile cluster counts and sizes;
- the qualitative dimension **family** of the features that distinguish each profile's
  clusters, using the documented indicator → parent-dimension mapping
  (`DIMENSION_OF_INDICATOR` / `FEATURE_DIMENSION_FAMILY`).

The result reports `cluster_ids_comparable: false`, the per-profile cluster blocks, the
`family_overlap` (shared / only-dimension / only-indicator families) and qualitative
notes. Areas and profiles are never merged.

---

## 7. §4.5 Phase 8.5 stability-aware interpretation

`verified_by_source_inspection`, `design_decision`.

`*_stability_aware_interpretation.json` qualifies the descriptive interpretations with the
Phase 8.5 spatial-fold evidence (Gap 0 / Gap 500). A single documented, **rule-based**
classification produces a categorical confidence — **no combined numeric confidence score
is fabricated**:

| `confidence` | Rule |
| --- | --- |
| `insufficient_evidence` | stability summary absent, no gap recorded a scorable feasible fold, or no gap reachable |
| `supported_across_folds` | **all** of the conditions below hold |
| `partially_supported` | stability summary present and min per-gap mean held-out ARI ≥ 0.40, but the `supported` conditions are not all met |
| `limited_evidence` | stability summary present and at least one gap scorable, but min per-gap mean held-out ARI < 0.40 |

`supported_across_folds` requires **every** of the following (a missing component is never
treated as a pass, as zero, or as success):

- every configured gap is available with ≥ `stability_min_feasible_folds` (default 1)
  feasible fold and **zero** infeasible folds anywhere;
- a mean held-out ARI **and** a mean held-out NMI reported for every configured gap;
- a retained-training fraction reported for every configured gap;
- the validation-metadata artifact present;
- the gap-comparison artifact present;
- pairwise training-agreement evidence present for every configured gap;
- min per-gap mean held-out ARI ≥ `stability_stable_ari_threshold` (default 0.60); and
- min per-gap retained training fraction ≥ `stability_min_retention_fraction` (default 0.50).

Conservative downgrade rules (each returns a `confidence_reason`):

- **Missing retention never qualifies as `supported_across_folds`.** A gap without a
  retained-training fraction makes the retention evidence incomplete, which is a
  `supported` failure (and never a zero or a pass).
- **Missing validation metadata downgrades.** If the validation-metadata artifact is
  absent, `supported_across_folds` cannot be claimed.
- **Missing gap-comparison evidence downgrades** when the selected configuration requires
  it: an absent gap-comparison artifact is a `supported` failure.
- **Missing ARI / NMI / agreement / feasible-fold counts are handled explicitly.** A gap
  with no scorable ARI is dropped from the feasibility set; a missing NMI or missing
  pairwise agreement record fails `supported`; missing values are never read as zero.
- **Infeasible folds always remain visible.** Every infeasible fold count and its reason is
  returned in `evidence_summary`; any infeasible fold anywhere fails `supported` and is
  reported explicitly.
- **Zero feasible folds is `insufficient_evidence`**, not a downgrade to a weaker success.

The minimum-evidence contract for each category is machine-readable in
`confidence_evidence_requirements` (`STABILITY_CONFIDENCE_EVIDENCE`). Every component
driving the rule is returned (`evidence_summary`, `confidence_reasons`), and **infeasible
folds are always reported**. Each cluster inherits the profile-level confidence through
`_combine_qualification`, combined with its feature reliability into a
`combined_qualification` (`reliable` / `moderate` / `weak` / `data_limited` /
`noise_group`). Because Phase 8.5 reports whole-partition stability, **per-cluster
stability is not derivable**; this limitation is stated explicitly
(`per_cluster_stability_available: false`), keeping partition-level stability separate from
per-cluster interpretation.

---

## 8. §4.6 Geographic context

`verified_by_source_inspection`, `design_decision`.

`*_geographic_context.csv` is a thin, explicitly-tagged wrapper over the Phase 8.5
geographic summary (`scope = spatial_context`, `context_note = GEOGRAPHIC_CONTEXT_NOTE`)
in the project metric CRS **EPSG:32636**. Coordinates are **supporting context only**:
they are never merged into the distinction metrics, never explanatory features, and no
neighbourhood name or neighbourhood-level claim is inferred from position alone. Observed
spatial separation does not imply that origins are independent observations.

---

## 9. Outputs

`design_decision`.

Per (area, profile), under `data/processed/ml/phase8_6/{area}/{profile_level}/`
(stem `{area}_{profile_level}`):

| File | Contents |
| --- | --- |
| `*_cluster_feature_profiles.csv` | §4.1 cluster-level raw feature statistics |
| `*_area_wide_feature_profile.csv` | §4.1 area-wide baseline |
| `*_feature_distinction_metrics.csv` | §4.2 per (cluster, feature) distinction metrics |
| `*_feature_distinction_ranking.csv` | §4.2 ranked distinguishing features |
| `*_cluster_interpretation_summaries.json` | §4.3 neutral interpretation summaries |
| `*_stability_aware_interpretation.json` | §4.5 rule-based stability qualification |
| `*_geographic_context.csv` | §4.6 supporting geographic context (EPSG:32636) |
| `*_explainability_metadata.json` | method notes, coverage, safeguards, caveats, config, reproducibility, per-area `cluster_input_validation` |

Per area: `{area}_dimension_vs_indicator_comparison.json` (§4.6/§6).
Cross-area: `phase8_6_cross_area_explainability_summary.json`,
`phase8_6_cluster_summary.csv`. Consolidated: `phase8_6_explainability_summary.json`.

Every machine-readable JSON output carries the verbatim `EXPLAINABILITY_SAFEGUARDS`, the
Phase 8.5 `VALIDATION_CAVEATS` and `GAP_INTERPRETATION_NOTE`, the `DISTINCTION_METHOD_NOTE`,
the `PROFILE_COMPARISON_NOTE`, the `GEOGRAPHIC_CONTEXT_NOTE`, the
`STABILITY_CONFIDENCE_RULE` and the `STABILITY_CONFIDENCE_EVIDENCE` minimum-evidence
contract (also emitted as `confidence_evidence_requirements`).

---

## 10. Scientific safeguards preserved

`from_existing_report`.

The study-area limitations documented in Phase 8.0–8.5 are carried forward verbatim and
never overridden:

- **Heliopolis** — 140 eligible origins, only **7 spatial blocks and 2 folds** at the
  selected configuration; minimum retained training fraction **0.64** at Gap 500. Results
  may be too limited for strong generalization claims (`heliopolis` caveats).
- **Nasr City** — 1,045 eligible origins; the spatial-fold design analysed **250 of the
  1,045** origins, so fold-based stability must not be overstated.
- **Obour City** — 217 eligible origins; accessibility reflects **19 mapped POIs** across
  **3 of 5** categories and the network uses **EG1413** only; low accessibility is **not**
  proof of real-world service absence.
- **Global** — Gap 500 is a **sensitivity configuration** only; folds reduce but do **not
  prove** independence; internal metrics do **not** establish scientific validity; all
  statements are **descriptive, not causal**; the Phase 8.4 clustering is **not ground
  truth**; limitations **must be reported, not hidden**.

---

## 11. Testing and manual execution

The implementation is **authored, not executed** in this phase. To verify manually
(`requires_manual_runtime_verification`):

```powershell
# Static import + unit tests (authored in tests/test_phase8_6_explainability.py)
python -m pytest tests/test_phase8_6_explainability.py -q

# Full explainability run for all active study areas
python scripts/run_phase8_6_explainability.py --area all

# A single area with an explicit output directory
python scripts/run_phase8_6_explainability.py --area heliopolis --output-dir data/processed/ml/phase8_6
```

The runner writes a log to `data/reports/phase8/phase8_6_explainability.log`. It is
read-only with respect to Phase 2–8.5 and never trains a model or touches
`walkability_score`.

---

## 12. Limitations

`design_decision`.

- Phase 8.6 explains an **exploratory** clustering; it does not validate that clustering
  or establish that the groups correspond to real-world phenomena.
- Separation scores are descriptive, unit-free magnitudes — **not** significance tests
  and **not** effect sizes for inference.
- **Standardized effect sizes and separation scores are undefined when a defensible pooled
  spread cannot be formed.** A singleton group, a group with fewer than two non-missing
  observations, or any zero / near-zero pooled standard deviation yields `None` (with an
  `undefined_reason`), never `1.0`. A constant-but-different pair keeps its raw descriptive
  difference but receives no standardized distinction, so it can never appear as a strong
  distinction. Undefined scores are excluded from ranking (`is_top_k`).
- Stability is reported at the **whole-partition** level; per-cluster stability is not
  derivable from Phase 8.5 and is never fabricated.
- **Stability confidence is downgraded for missing evidence.** `supported_across_folds`
  requires the validation-metadata and gap-comparison artifacts, complete per-gap
  ARI / NMI / retention / agreement evidence, no infeasible folds, and the configured ARI
  and retention thresholds. A missing component can never yield the strongest category.
- Reads are strictly read-only; the layer cannot detect downstream misuse of its outputs.
- Results depend on the correctness of the upstream Phase 8.1 / 8.4 / 8.5 artifacts.
