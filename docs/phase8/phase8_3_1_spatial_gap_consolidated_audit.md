# Phase 8.3.1 Spatial Gap Diagnostics Consolidated Audit

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt  
**Scenarios:** `spatial_gap_m = 0` and `spatial_gap_m = 500`  
**Audit mode:** read-only inspection of existing JSON and Markdown files. No scripts, tests, notebooks, pipelines, or models were executed.

## Executive Summary

All six area diagnostics and both dependency reports were found and were readable as JSON by direct inspection. The files are self-labelled `phase_revision: "8.3.1"`; no older `phase8_3` files were used.

The baseline scenario has `enforced_gap_min_m: 0.0`. Its selected configurations preserve whole-block folds, but the diagnostics do not contain per-fold gap accounting or a retained train/validation distance. Consequently, the baseline does not establish geographic separation and several integrity conditions are not verifiable from the generated JSON alone.

The 500 m scenario applies an exclude-only rule. For every recommended profile and area, every reported retained minimum validation distance is at least 500 m within floating-point tolerance, `blocks_split_across_folds` is `0`, and the 0.5 minimum-retention gate is met. The selected minimum retention is:

| Area | Selected configuration | Eligible origins | Minimum retained training fraction | Maximum excluded fraction* | Excluded training origins | Minimum retained validation distance | Gap met |
|---|---:|---:|---:|---:|---:|---:|---|
| Heliopolis | 2,000 m / 2 folds / 7 blocks | 140 | 0.64 | 0.36 | 49 | 500.0000700543919 m | true |
| Nasr City | 500 m / 10 folds / 320 blocks | 1,045 | 0.862703 | 0.137297 | 836 | 500.00004103238854 m | true |
| Obour City | 500 m / 7 folds / 70 blocks | 217 | 0.812155 | 0.187845 | 178 | 500.0000079541091 m | true |

\* Maximum excluded fraction is derived as `1 - min_retained_training_fraction`; the source recommendation stores the minimum retention and total exclusions, while the per-candidate diagnostics store the explicit maximum excluded fraction.

**Overall verdict: PASS WITH LIMITATIONS.** The 500 m implementation is technically supported by the generated diagnostics and is suitable as an exploratory Phase 8.4 sensitivity configuration. This is not approval of 500 m as a scientifically estimated spatial autocorrelation range, nor evidence that spatial autocorrelation has been eliminated.

## 1. Input Inventory

| Exact relative path | Scenario | Study area | File type | Directly readable / parsed | Notes |
|---|---|---|---|---|---|
| `data/processed/ml/phase8_3_1_gap_0/heliopolis_spatial_validation_diagnostics.json` | Gap 0 | Heliopolis | Diagnostics JSON | Yes | `phase_revision: 8.3.1`; `enforced_gap_min_m: 0.0` |
| `data/processed/ml/phase8_3_1_gap_0/nasr_city_spatial_validation_diagnostics.json` | Gap 0 | Nasr City | Diagnostics JSON | Yes | `phase_revision: 8.3.1`; `enforced_gap_min_m: 0.0` |
| `data/processed/ml/phase8_3_1_gap_0/obour_city_spatial_validation_diagnostics.json` | Gap 0 | Obour City | Diagnostics JSON | Yes | `phase_revision: 8.3.1`; `enforced_gap_min_m: 0.0` |
| `data/processed/ml/phase8_3_1_gap_0/phase8_3_feature_dependency_report.json` | Gap 0 | All areas | Dependency JSON | Yes | Dependency content inspected |
| `data/processed/ml/phase8_3_1_gap_500/heliopolis_spatial_validation_diagnostics.json` | Gap 500 | Heliopolis | Diagnostics JSON | Yes | `phase_revision: 8.3.1`; `enforced_gap_min_m: 500.0` |
| `data/processed/ml/phase8_3_1_gap_500/nasr_city_spatial_validation_diagnostics.json` | Gap 500 | Nasr City | Diagnostics JSON | Yes | `phase_revision: 8.3.1`; `enforced_gap_min_m: 500.0` |
| `data/processed/ml/phase8_3_1_gap_500/obour_city_spatial_validation_diagnostics.json` | Gap 500 | Obour City | Diagnostics JSON | Yes | `phase_revision: 8.3.1`; `enforced_gap_min_m: 500.0` |
| `data/processed/ml/phase8_3_1_gap_500/phase8_3_feature_dependency_report.json` | Gap 500 | All areas | Dependency JSON | Yes | Dependency content inspected |
| `docs/phase8/phase8_3_1_spatial_gap_remediation.md` | Supporting context | All areas | Markdown | Yes | Read-only supporting design/remediation document |
| `docs/phase8/phase8_3_spatial_validation_design.md` | Supporting context | All areas | Markdown | Yes | Read-only base design and dependency context |

No expected file was missing. The two dependency reports have the same content in the inspected fields; no version difference was found.

## 2. Cohort and Configuration Comparison

The diagnostics contain separate `dimension` and `indicator` sections. Their reported cohort counts and selected configurations are identical within each area, but the JSON does not provide the origin-ID lists needed to independently prove ID equality. The profiles are therefore kept separate and their ID equality is **NOT VERIFIABLE from these files**.

| Area | Profile | Total inventory origins | Eligible origins | Profile origins | Excluded origins | Missing-coordinate exclusions | Gap 0 selected block / folds / blocks | Gap 500 selected block / folds / blocks |
|---|---|---:|---:|---:|---:|---:|---|---|
| Heliopolis | Dimension | 147 | 140 | 140 | 7 | 0 | 2,000 m / 2 / 7 | 2,000 m / 2 / 7 |
| Heliopolis | Indicator | 147 | 140 | 140 | 7 | 0 | 2,000 m / 2 / 7 | 2,000 m / 2 / 7 |
| Nasr City | Dimension | 1,454 | 1,045 | 1,045 | 409 | 0 | 500 m / 10 / 320 | 500 m / 10 / 320 |
| Nasr City | Indicator | 1,454 | 1,045 | 1,045 | 409 | 0 | 500 m / 10 / 320 | 500 m / 10 / 320 |
| Obour City | Dimension | 279 | 217 | 217 | 62 | 0 | 500 m / 7 / 70 | 500 m / 7 / 70 |
| Obour City | Indicator | 279 | 217 | 217 | 62 | 0 | 500 m / 7 / 70 | 500 m / 7 / 70 |

All six diagnostics report candidate block sizes `[250, 500, 750, 1000, 2000]`, a minimum retained training fraction of `0.5`, metric CRS `EPSG:32636`, and candidate gap values `[0, 250, 500]`.

### Baseline selected recommendations

| Area | Profile | Block size | Folds | Blocks | Min fold size | Mean fold size | Min inter-fold origin distance | Mean nearest cross-fold distance | `meets_spatial_gap_min` | Gap exclusions |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| Heliopolis | Dimension / Indicator | 2,000 m | 2 | 7 | 65 | 70.0 | 249.99224315965222 m | 749.4183657039356 m | `null` | `null` |
| Nasr City | Dimension / Indicator | 500 m | 10 | 320 | 72 | 104.5 | 249.99002472151884 m | 493.8319923742678 m | `null` | `null` |
| Obour City | Dimension / Indicator | 500 m | 7 | 70 | 27 | 31.0 | 249.99245599524258 m | 418.4285459330307 m | `null` | `null` |

The approximately 250 m baseline minimum confirms the remediation document's warning that whole-block serpentine folds alone are boundary-dominated; it is not a 500 m separation guarantee.

### Gap 500 selected recommendations

| Area | Profile | Block size | Folds | Blocks | Min fold size | Mean fold size | `gap_min_m` | Min retained training fraction | Excluded training origins | Min retained validation distance | `meets_spatial_gap_min` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Heliopolis | Dimension / Indicator | 2,000 m | 2 | 7 | 65 | 70.0 | 500.0 | 0.64 | 49 | 500.0000700543919 m | `true` |
| Nasr City | Dimension / Indicator | 500 m | 10 | 320 | 72 | 104.5 | 500.0 | 0.862703 | 836 | 500.00004103238854 m | `true` |
| Obour City | Dimension / Indicator | 500 m | 7 | 70 | 27 | 31.0 | 500.0 | 0.812155 | 178 | 500.0000079541091 m | `true` |

The recommended block size, fold count, and selected configuration did not change between gap 0 and gap 500. The recommendation score's separation component changed from the legacy approximately `0.49998` value to the retained-training fraction: Heliopolis `0.64`, Nasr City `0.862703`, and Obour City `0.812155`.

## 3. Fold-Level Audit

The following tables cover every area, both profiles, both scenarios, and every fold in the selected configuration. Dimension and indicator rows have the same values in their respective area files; they remain separate profile records.

### 3.1 Gap 0 selected folds

At gap 0, the diagnostics do not include a `gap` object for the selected folds. Validation counts and candidate training counts are shown; retained counts, excluded counts, retention fractions, and retained minimum validation distances are `NOT AVAILABLE`, not inferred as passes.

| Area | Profile | Fold | Validation origins | Candidate training origins* | Retained training | Excluded training | Retention fraction | Retained minimum validation distance | Fold gap requirement |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| Heliopolis | Dimension / Indicator | 0 | 75 | 65 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Heliopolis | Dimension / Indicator | 1 | 65 | 75 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Nasr City | Dimension / Indicator | 0 | 72 | 973 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Nasr City | Dimension / Indicator | 1 | 90 | 955 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Nasr City | Dimension / Indicator | 2 | 99 | 946 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Nasr City | Dimension / Indicator | 3 | 105 | 940 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Nasr City | Dimension / Indicator | 4 | 124 | 921 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Nasr City | Dimension / Indicator | 5 | 120 | 925 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Nasr City | Dimension / Indicator | 6 | 114 | 931 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Nasr City | Dimension / Indicator | 7 | 110 | 935 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Nasr City | Dimension / Indicator | 8 | 111 | 934 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Nasr City | Dimension / Indicator | 9 | 100 | 945 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Obour City | Dimension / Indicator | 0 | 32 | 185 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Obour City | Dimension / Indicator | 1 | 28 | 189 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Obour City | Dimension / Indicator | 2 | 36 | 181 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Obour City | Dimension / Indicator | 3 | 31 | 186 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Obour City | Dimension / Indicator | 4 | 32 | 185 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Obour City | Dimension / Indicator | 5 | 27 | 190 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |
| Obour City | Dimension / Indicator | 6 | 31 | 186 | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT AVAILABLE | NOT VERIFIABLE |

\* Candidate training counts are the direct complement of validation origins within the reported eligible cohort and are shown as an accounting cross-check. The source JSON does not report them as a gap object in the zero-gap scenario.

### 3.2 Gap 500 selected folds

| Area | Profile | Fold | Validation | Candidate training | Retained training | Excluded training | Retention fraction | Retained minimum validation distance | Accounting identities |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| Heliopolis | Dimension / Indicator | 0 | 75 | 65 | 43 | 22 | 0.661538 | 500.0003809355166 m | PASS / PASS |
| Heliopolis | Dimension / Indicator | 1 | 65 | 75 | 48 | 27 | 0.64 | 500.0000700543919 m | PASS / PASS |
| Nasr City | Dimension / Indicator | 0 | 72 | 973 | 953 | 20 | 0.979445 | 500.00013301375134 m | PASS / PASS |
| Nasr City | Dimension / Indicator | 1 | 90 | 955 | 927 | 28 | 0.970681 | 500.00028303489876 m | PASS / PASS |
| Nasr City | Dimension / Indicator | 2 | 99 | 946 | 895 | 51 | 0.946089 | 500.00004103238854 m | PASS / PASS |
| Nasr City | Dimension / Indicator | 3 | 105 | 940 | 832 | 108 | 0.885106 | 500.000294740068 m | PASS / PASS |
| Nasr City | Dimension / Indicator | 4 | 124 | 921 | 826 | 95 | 0.896851 | 500.00012294991035 m | PASS / PASS |
| Nasr City | Dimension / Indicator | 5 | 120 | 925 | 798 | 127 | 0.862703 | 500.00014164194243 m | PASS / PASS |
| Nasr City | Dimension / Indicator | 6 | 114 | 931 | 807 | 124 | 0.86681 | 500.00022599185814 m | PASS / PASS |
| Nasr City | Dimension / Indicator | 7 | 110 | 935 | 840 | 95 | 0.898396 | 500.00004646283827 m | PASS / PASS |
| Nasr City | Dimension / Indicator | 8 | 111 | 934 | 812 | 122 | 0.869379 | 500.00009275110017 m | PASS / PASS |
| Nasr City | Dimension / Indicator | 9 | 100 | 945 | 879 | 66 | 0.930159 | 500.0002157117721 m | PASS / PASS |
| Obour City | Dimension / Indicator | 0 | 32 | 185 | 172 | 13 | 0.92973 | 500.0006652380759 m | PASS / PASS |
| Obour City | Dimension / Indicator | 1 | 28 | 189 | 159 | 30 | 0.84127 | 500.0004143963583 m | PASS / PASS |
| Obour City | Dimension / Indicator | 2 | 36 | 181 | 147 | 34 | 0.812155 | 500.0005044996172 m | PASS / PASS |
| Obour City | Dimension / Indicator | 3 | 31 | 186 | 154 | 32 | 0.827957 | 500.0000079541091 m | PASS / PASS |
| Obour City | Dimension / Indicator | 4 | 32 | 185 | 157 | 28 | 0.848649 | 500.00021730147216 m | PASS / PASS |
| Obour City | Dimension / Indicator | 5 | 27 | 190 | 162 | 28 | 0.852632 | 500.0000472552575 m | PASS / PASS |
| Obour City | Dimension / Indicator | 6 | 31 | 186 | 173 | 13 | 0.930108 | 500.0004609139071 m | PASS / PASS |

The gap-500 source contains these per-fold rows in the selected candidate. The dimension and indicator sections reproduce the same fold-level values, but remain separate profile records.

For every gap-500 selected fold, validation and training partitions are non-empty, counts are non-negative, retention is within `[0, 1]`, `retained + excluded = candidate_training`, and `candidate_training + validation = eligible_origins`. Every selected fold is affected by exclusion. No selected fold is infeasible under the 0.5 retention gate.

## 4. Integrity Checks

| Check | Gap 0 | Gap 500 | Finding |
|---|---|---|---|
| Empty validation folds | PASS for selected configurations | PASS | All selected fold counts are positive |
| Empty training folds | NOT VERIFIABLE as retained training | PASS | Gap-500 retained counts are positive |
| Negative or impossible counts | PASS for reported counts | PASS | No negative values; fold sums match cohort counts |
| Retention outside `[0,1]` | NOT VERIFIABLE | PASS | Gap-500 fractions are in range |
| `retained + excluded = candidate` | NOT AVAILABLE | PASS | Explicit gap accounting satisfies identity |
| `candidate + validation = eligible` | PASS by reported cohort and fold counts | PASS | Selected fold totals equal 140, 1,045, and 217 |
| Train/validation origin overlap | NOT VERIFIABLE | PASS by documented partition semantics; origin-level lists absent | The JSON has no origin-ID assignments to independently set-intersect |
| Minimum retained distance | NOT AVAILABLE | PASS | All selected values are at least 500 m within tolerance |
| Whole-block split | NOT AVAILABLE in gap-0 selected diagnostics | PASS | `blocks_split_across_folds: 0` in gap-500 candidate diagnostics |
| Every eligible origin assigned exactly once | NOT VERIFIABLE | NOT VERIFIABLE | Assignment lists are not included; aggregate fold counts sum to cohort size |
| Reported fold count agrees with assignments | NOT VERIFIABLE at ID level | NOT VERIFIABLE at ID level | Reported fold counts and aggregate fold maps are present; origin assignments are absent |

The gap-500 distances are typically only a few thousandths of a metre above 500 m. That is consistent with inclusive threshold enforcement and floating-point coordinates. A reasonable tolerance of `1e-6 m` does not change the result: the smallest selected margin above 500 m is positive in all three areas.

Whole-block integrity and geographic separation are distinct. `blocks_split_across_folds: 0` demonstrates the former for gap-500 diagnostics; the retained minimum distances demonstrate the latter for train versus held-out validation origins. Neither proves feature-level independence.

## 5. Candidate Configuration and Gap Trade-off

The gap-0 and gap-500 runs retained the same selected block sizes, folds, and blocks:

| Area | Gap 0 recommendation | Gap 500 recommendation | Change |
|---|---|---|---|
| Heliopolis | 2,000 m / 2 folds / 7 blocks | 2,000 m / 2 folds / 7 blocks | None |
| Nasr City | 500 m / 10 folds / 320 blocks | 500 m / 10 folds / 320 blocks | None |
| Obour City | 500 m / 7 folds / 70 blocks | 500 m / 7 folds / 70 blocks | None |

The practical cost of enforcing the gap is per-validation-fold training exclusion, not removal from the eligible cohort. At the selected configurations, the worst retained training fractions are 0.64, 0.862703, and 0.812155, respectively. Thus Heliopolis pays the largest proportional cost, while Nasr City retains the greatest proportion of candidate training origins. These are minimum retentions, not average retentions.

The diagnostics report many other candidate block/fold combinations. Their feasibility gate is based on at least 20 origins per fold and, under gap 500, at least 0.5 retained training fraction. Heliopolis is constrained to at most 7 feasible folds at 250 m and at most 3 feasible folds at 2,000 m; Nasr City has feasible fold counts through 10 for the selected 500 m block; Obour City has feasible fold counts through 8 at 500 m and through 7 at 750 m. Gap enforcement does not make the selected configurations infeasible.

## 6. Feature Dependency Audit

The gap-0 and gap-500 dependency reports are identical in the inspected content, and both state `no_feature_removed: true`.

| Group | Existing finding | Implication for distance-based clustering | Existing recommendation |
|---|---|---|---|
| A: intersections | `intersection_density_per_sqkm = local_intersections_3plus / 0.785398`; exact constant-scale/shared-denominator dependency. `local_real_nodes` is a structural superset relationship. | Keeping both count and density double-weights the intersection-count signal; node counts also overlap. | `future_ablation_experiment` |
| B: network length | `local_network_density_km_per_sqkm = local_physical_length_km / 0.785398`; exact constant-scale/shared-denominator dependency. | Keeping both double-weights local street length. | `future_ablation_experiment` |
| C: street topology | `three_way_plus_pct` and `non_dead_end_pct` share `local_real_nodes` and have near-complementary numerators; strong but not exact overlap. | Joint use can overweight one topology signal. Group C also declares `local_intersections_3plus` and `local_real_nodes` as source variables. | `retain_with_review` |
| D: accessibility/service diversity | `acc_band_15m_score` and `active_categories_15m` derive from the same reachable category counts; weighted capped magnitude versus non-zero breadth. | Joint use partly double-weights reachability. | `retain_with_review` |

Additional documented findings must be preserved:

- `acc_band_5m_score`, `acc_band_10m_score`, and `acc_band_15m_score` are cumulative nested accessibility bands.
- `active_categories_15m` low uniqueness in Nasr City is a legitimate bounded integer property: 5 categories yield six possible values, and all six occur. The dependency report recommends retaining it.
- Composite `walkability_score` and dimension scores are deterministic weighted means of indicators. Using a composite alongside its own component indicators requires an explicit redundancy decision and must not be treated as an independent target.
- No feature-selection decision was made by this audit. Features were not removed.

## 7. Study-Area Findings and Limitations

### Heliopolis

- The eligible cohort is 140 origins from 147 inventory origins; 7 are excluded and 0 are excluded for missing coordinates.
- The selected configuration has only 7 blocks and 2 folds at 2,000 m.
- Gap 500 achieves the requested minimum distance but its minimum retained training fraction is only 0.64, with 49 training-origin exclusions across the selected fold-specific partitions.
- Findings are exploratory because the sample and fold capacity are small. The two-fold result must not be generalized beyond this study area.

### Nasr City

- The eligible cohort is 1,045 origins from 1,454 inventory origins.
- Existing isochrone coverage is only 250 of 1,045 origins. The diagnostics do not make this complete; no result should imply complete accessibility coverage.
- Gap 500 retains at least 0.862703 of candidate training origins in the selected configuration and excludes 836 fold-specific training origins in aggregate.
- Fold stability or clustering results must be accompanied by fold-level isochrone coverage.

### Obour City

- The eligible cohort is 217 origins from 279 inventory origins.
- Existing OSM inventory contains only 19 mapped POIs across 3 of 5 eligible categories.
- The study area is EG1413 only, not the full NUCA boundary.
- Low observed access must not be interpreted as confirmed real-world service absence.
- Gap 500 retains at least 0.812155 of candidate training origins in the selected configuration and excludes 178 fold-specific training origins in aggregate.

## 8. Scientific Interpretation

### 8.1 Does 500 m enforce minimum geographic separation?

Yes, for the implemented train-versus-held-out-origin rule in these diagnostics. The rule excludes candidate training origins within 500 m of the held-out validation origins, and every selected gap-500 fold reports a retained minimum validation distance at or above 500 m. This is an origin-level guarantee after exclusion, not a guarantee about fold polygons, street-network distance, land-use boundaries, or feature-level spatial independence.

The gap-0 scenario does not enforce this separation. Its approximately 250 m minimum inter-fold origin distances are evidence against treating whole-block assignment alone as a 500 m gap.

### 8.2 Is retention acceptable?

Under the diagnostic's explicit feasibility gate of 0.5, yes for all three selected configurations. Heliopolis is borderline relative to the other areas because its minimum retention is 0.64 and its two folds provide limited validation capacity. Nasr City and Obour City retain larger minimum fractions, but their data-coverage limitations remain material.

### 8.3 Does the gap create infeasible folds or excessive reduction?

It does not make the selected recommendations infeasible: all selected minimum retentions exceed 0.5 and all selected validation/training folds are non-empty. It does reduce training data, especially in Heliopolis. “Acceptable” here means acceptable under the documented 0.5 rule; it is not an empirically validated power or stability threshold.

### 8.4 Is the recommendation robust enough for exploratory clustering?

**PASS WITH LIMITATIONS.** The selected configurations are technically usable for exploratory clustering because they preserve whole blocks, meet the configured gap, and retain nontrivial training cohorts. Robustness is not established for final inference: there is no runtime-independent origin-assignment listing in the JSON, no feature-level autocorrelation range, no clustering result, and no model stability evidence in Phase 8.3.1.

### 8.5 Reasons not to accept 500 m scientifically

The 500 m value is a candidate sensitivity scenario based on the 250 m origin grid and existing 500 m local buffer. It is not an empirically estimated spatial autocorrelation range. The available Moran's I evidence concerns the composite `walkability_score`, not each feature. Therefore 500 m should not be described as optimal, authoritative, or sufficient to eliminate spatial autocorrelation.

### 8.6 Required disclosures for Phase 8.4

- State whether gap 0 or gap 500 was used, and report the selected block size, folds, eligible cohort, retained minimum, and excluded training counts.
- Keep dimension-level and indicator-level profiles separate; do not treat equal reported cohort counts as proof of identical origin IDs without an ID-level check.
- Describe the 500 m gap as an exclude-only origin-level separation rule, not as autocorrelation removal.
- Report the feature dependencies in Groups A–D and the cumulative accessibility-band relationship.
- Do not use composite or dimension scores alongside their component indicators without an explicit redundancy decision.
- Include Heliopolis's small-sample/two-fold limitation, Nasr City's 250/1,045 isochrone coverage, and Obour City's sparse OSM POI coverage and EG1413 boundary limitation.
- Do not interpret reduced retained training samples as the full eligible cohort.
- Do not interpret Obour City's low access as confirmed real-world service absence.

## 9. Final Verdicts

| Scope | Technical gap correctness | Diagnostics quality/integrity | Scientific adequacy of 500 m | Exploratory Phase 8.4 readiness | Verdict |
|---|---|---|---|---|---|
| Heliopolis | PASS for gap-500 retained-distance enforcement; gap 0 separation not established | PASS WITH LIMITATIONS: 2 folds, 7 blocks, small cohort; assignment-level checks not independently verifiable | NEEDS REVIEW: candidate distance, not estimated autocorrelation range | PASS WITH LIMITATIONS | **PASS WITH LIMITATIONS** |
| Nasr City | PASS for gap-500 retained-distance enforcement | PASS WITH LIMITATIONS: complete fold accounting in selected gap-500 configuration; isochrone coverage incomplete | NEEDS REVIEW: candidate distance, not estimated autocorrelation range | PASS WITH LIMITATIONS | **PASS WITH LIMITATIONS** |
| Obour City | PASS for gap-500 retained-distance enforcement | PASS WITH LIMITATIONS: sparse POI coverage and EG1413-only scope | NEEDS REVIEW: candidate distance, not estimated autocorrelation range | PASS WITH LIMITATIONS | **PASS WITH LIMITATIONS** |
| Dimension-level profile | PASS for reported gap-500 implementation | PASS WITH LIMITATIONS: profile origin-ID equality not verifiable from these JSON files | NEEDS REVIEW | PASS WITH LIMITATIONS | **PASS WITH LIMITATIONS** |
| Indicator-level profile | PASS for reported gap-500 implementation | PASS WITH LIMITATIONS: dependency and coverage issues remain | NEEDS REVIEW | PASS WITH LIMITATIONS | **PASS WITH LIMITATIONS** |
| Overall Phase 8.3.1 | PASS for the implemented exclude-only gap based on available diagnostics | PASS WITH LIMITATIONS: gap-0 lacks gap accounting and assignment lists are absent | NEEDS REVIEW: 500 m is a sensitivity candidate only | PASS WITH LIMITATIONS for exploratory use; not approval for confirmatory inference | **PASS WITH LIMITATIONS** |

No area receives an unconditional PASS merely because `meets_spatial_gap_min` is `true`. The technical implementation, diagnostic integrity, scientific distance choice, and clustering readiness are separate judgments.

## 10. Phase 8.4 Handoff

1. Carry forward the gap-500 configuration for exploratory sensitivity analysis: Heliopolis `2,000 m / 2 folds`, Nasr City `500 m / 10 folds`, and Obour City `500 m / 7 folds`.
2. Keep the gap-0 configuration as a baseline comparator, not as evidence of spatial separation.
3. Keep dimension and indicator profiles separate. Confirm origin-ID correspondence explicitly before pooling or comparing cohorts.
4. Preserve the dependency audit during clustering. In particular, record the exact count/density duplicates in Groups A and B, review Group C topology overlap, and review Group D accessibility breadth/magnitude overlap.
5. Do not remove features as part of this handoff. Any ablation or weighting decision remains unresolved and belongs to Phase 8.4 methodology.
6. Report per-fold retained and excluded training counts; do not describe minimum retention as average retention.
7. Attach the area-specific limitations to every clustering result: Heliopolis small sample and two folds; Nasr City 250/1,045 isochrone coverage; Obour City 19 POIs across 3/5 categories and EG1413-only scope.
8. Treat 500 m as a candidate sensitivity value based on grid spacing and local buffer radius, not as a measured spatial autocorrelation range.
9. Do not claim spatial autocorrelation has been eliminated. The gap is origin-level and exclude-only.
10. Unresolved decisions are the scientifically appropriate gap distance, whether feature ablations or explicit weights are needed, how incomplete coverage affects clustering interpretation, and whether the limited Heliopolis fold capacity supports the intended Phase 8.4 stability claims.

## Audit Conclusion

The generated gap-500 diagnostics support a technically functioning 500 m exclude-only separation rule and satisfy the configured retention gate for all six area/profile combinations. The baseline diagnostics support whole-block assignment but do not verify a positive train/validation gap. Phase 8.3.1 is therefore ready for **exploratory** Phase 8.4 use with the stated limitations, not for unqualified scientific approval or claims of eliminated spatial dependence.
