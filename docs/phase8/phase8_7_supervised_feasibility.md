# Phase 8.7 — Supervised Prediction Feasibility Assessment

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt
**Phase:** 8.7 — supervised-prediction **feasibility gate** (assessment only; no model training)
**Status:** implementation complete; **not executed** (see §12)

> **Execution statement.** No scripts, tests, pipelines, notebooks, terminal commands
> or Git operations were executed while producing this phase. Everything below is the
> result of **static source inspection**, the **existing Phase 8.0–8.6 artifacts**, or
> **explicit design decisions** encoded in the new module
> `geospatial/clustering/supervised_feasibility.py`. Nothing here is presented as
> runtime-verified. Where a statement depends on running code it is tagged
> `requires_manual_runtime_verification`.

## Evidence tags

| Tag | Meaning |
| --- | --- |
| `verified_by_source_inspection` | Read directly from the named source file(s). |
| `from_existing_report` | Taken from a previously generated Phase 8.0–8.6 artifact. |
| `design_decision` | A documented choice made by this phase's implementation. |
| `requires_manual_runtime_verification` | Cannot be confirmed without running the utilities. |

---

## 1. Scope and guardrails

Phase 8.7 answers one narrow, auditable question: *can a supervised machine-learning
task be scientifically justified with the data the project already holds, and if not,
what independent target data would be required?*

It is an **assessment and implementation** phase. It is **not** a model-training phase.

- **Assessment only — no model is trained.** No regressor, classifier or target encoder
  is ever fit. No predictive-performance metric is ever claimed.
- **The composite is never a target.** `walkability_score` is an exact weighted sum of
  the four dimension scores; predicting it from those components is formula
  reconstruction, not independent prediction.
- **Derived quantities are rejected.** `walkability_class`, the four dimension scores,
  the equity flags and the data-quality descriptors are analytical quantities, not
  observed outcomes.
- **Cluster labels are not ground truth.** The Phase 8.4 clustering is an exploratory,
  descriptive grouping produced by an unsupervised algorithm over the same features.
- **No fabricated labels or observations.** No target value is invented or imputed.
- **No external-data acquisition.** External candidates are inventoried and clearly
  marked **unverified**; nothing is downloaded.
- **Read-only inputs.** Only the Phase 8.1 cohort metadata (eligible-origin counts) is
  read, and it is never written. All Phase 8.7 output lives under
  `data/processed/ml/phase8_7/`.
- **Study areas are never combined.** Each area is assessed on its own population;
  `obour_city_nuca` is never loaded or permitted.
- **Report the limitation.** A missing determination is never treated as a pass and
  missing evidence never counts as success. Leakage is assessed **fail-closed**
  (`leakage_detected` / `no_leakage_detected` / `unable_to_assess`): a skipped or
  unevaluable check is never a pass, and `leakage_free = True` is possible only for a
  fully-assessed `no_leakage_detected`.

**Out of scope (not implemented here):** Phase 8.8 external-data integration, any
downloading, any supervised training, any change to Phase 2–8.6 data or methodology.

---

## 2. Inputs (read-only)

`verified_by_source_inspection`, `from_existing_report`.

| Input | Location | Use |
| --- | --- | --- |
| Phase 8.1 cohort metadata | `data/processed/ml/{area}_feature_metadata.csv` | **only** the eligible-origin count (supporting context; never used to grant readiness) |
| Study-area allowlists | `geospatial/clustering/feature_matrix.py` (`ALLOWED_STUDY_AREAS`, `UNAVAILABLE_STUDY_AREAS`) | area validation and forbidden-area exclusion |
| Feature profiles | `DIMENSION_FEATURES`, `INDICATOR_FEATURES`, `FORBIDDEN_FEATURE_COLUMNS` | target/feature overlap and forbidden-column detection |
| Spatial-design constants | `geospatial/clustering/spatial_validation.py` (`DOCUMENTED_ELIGIBLE_ORIGINS`, `MORAN_I_REFERENCE`, `BLOCK_ID_COLUMN`, `FOLD_ID_COLUMN`) | spatial-leakage reasoning and documented context |
| Validation caveats | `geospatial/clustering/clustering_validation.py` (`VALIDATION_CAVEATS`, incl. the `global` key) | per-area **and** project-wide caveats carried verbatim into readiness outputs |
| Composite formula | `geospatial/config/walkability.yaml` (quoted in `WALKABILITY_COMPOSITE_FORMULA`) | documenting the circularity of the composite |
| Phase 8.0 readiness audit | `docs/phase8/phase8_0_ml_readiness_audit.md` | the "VALID TARGET REQUIRED" verdict Phase 8.7 operationalizes |

All inputs are read only. If the Phase 8.1 metadata file is absent, the eligible-origin
count is reported as `None` — **never fabricated**.

---

## 3. Architecture

A single module, `geospatial/clustering/supervised_feasibility.py`, exports the Phase 8.7
API (`geospatial/clustering/__init__.py` re-exports the curated set). It follows the
established Phase 8.x conventions: `OUTPUT_SUBDIR`, a frozen config dataclass with
`as_dict()`, a safeguards tuple, `resolve_phase8_7_output_dir`, JSON writers with
`indent=2, ensure_ascii=False`, and a `run_phase8_7` orchestrator.

| Layer | Public surface | Purpose |
| --- | --- | --- |
| Constants & safeguards | `READINESS_STATUSES`, `TARGET_VERDICTS`, `LEAKAGE_KINDS`, `SEVERITIES`, `SUPPORTED_TASKS`, `FEASIBILITY_SAFEGUARDS`, `WALKABILITY_COMPOSITE_FORMULA`, `NON_TARGET_COLUMNS`, `REJECTED_STUDY_AREAS` | documented contract |
| Errors | `SupervisedFeasibilityError`, `DerivedTargetError`, `TargetLeakageError`, `InsufficientTargetDataError` | failure signalling |
| Config | `FeasibilityConfig`, `DEFAULT_CONFIG` | explicit, reproducible thresholds |
| Target registry | `TargetAssessment`, `DERIVED_TARGET_ASSESSMENTS`, `TARGET_REGISTRY` | documented per-candidate verdicts |
| Target guards | `evaluate_target_candidate`, `assert_independent_target`, `assert_target_not_feature` | independence gate |
| Leakage suite | `LeakageFinding`, nine `check_*` functions, `run_leakage_suite` | leakage auditing |
| External inventory | `ExternalTargetCandidate`, `EXTERNAL_TARGET_INVENTORY`, `VERIFIED_SOURCES_NOT_INDEPENDENT`, `build_external_target_inventory{,_frame}` | unverified data opportunities |
| Readiness | `ReadinessEvidence`, `READINESS_CRITERIA`, `classify_readiness`, `build_area_readiness_assessment`, `build_project_readiness_assessment` | per-area + project verdict |
| Builders & writers | `build_*` and `write_*`, `resolve_phase8_7_output_dir`, `run_phase8_7` | reproducible artifacts |

`design_decision`. Two dimensional profiles (4-feature dimension-level and 11-feature
indicator-level) are recorded in the output but never merged into a single feature set.

---

## 4. Target feasibility assessment

`verified_by_source_inspection`, `from_existing_report`.

**Is `walkability_score` derived from the same candidate predictors?** Yes. It is an
exact deterministic weighted sum of the four dimension scores
(`WALKABILITY_COMPOSITE_FORMULA`); each dimension score is in turn a deterministic
aggregation of the underlying indicators, which are the features themselves. The Phase
8.0 audit records composite↔component correlations of 0.76–0.97. Predicting the composite
from its own components is reconstruction, not prediction.

**Can the four dimension scores or their indicators serve as independent targets?** No.
Each is a deterministic function of features (`derived_from` recorded per entry).

**Can cluster labels serve as supervised ground truth?** No. The Phase 8.4 labels are an
exploratory grouping from an unsupervised algorithm over the same features.

**Are population / equity fields independent observed outcomes?** No.
`allocated_population` is a modelled WorldPop-derived **analytical input** used to weight
accessibility (verdict `analytical_input_not_outcome`); the equity flags
(`is_zero_access_15m`, `is_below_3_pois_15m`, `is_low_acc_score`) are **rule-derived**.

**Leakage.** Every internal candidate is affected by direct derivation, forbidden-column
overlap, or both (see §5). No project column satisfies the independence gate.

### Candidate targets evaluated (`DERIVED_TARGET_ASSESSMENTS`)

| Target | Verdict | Independent | Supports |
| --- | --- | --- | --- |
| `walkability_score` | `derived_from_features` | no | neither |
| `walkability_class` | `derived_from_features` | no | neither |
| `accessibility_score` | `derived_from_features` | no | neither |
| `connectivity_score` | `derived_from_features` | no | neither |
| `service_diversity_score` | `derived_from_features` | no | neither |
| `network_density_score` | `derived_from_features` | no | neither |
| `allocated_population` | `analytical_input_not_outcome` | no | neither |
| `is_zero_access_15m` | `derived_from_features` | no | neither |
| `is_below_3_pois_15m` | `derived_from_features` | no | neither |
| `is_low_acc_score` | `derived_from_features` | no | neither |
| `cluster_label` | `unsupervised_label_not_ground_truth` | no | neither |
| `score_completeness` | `operational_descriptor` | no | neither |
| `data_confidence` | `operational_descriptor` | no | neither |

An **unknown** candidate (no registry entry, no feature overlap, no evidence) is
conservatively reported as `unknown_no_evidence` with `independent=False`.

**Verdict:** `NOT YET SCIENTIFICALLY FEASIBLE — VALID INDEPENDENT TARGET REQUIRED`.

---

## 5. Leakage and validation design

`design_decision`. Nine leakage kinds are checked explicitly (`LEAKAGE_KINDS`):

| Kind | Check | Severity when detected |
| --- | --- | --- |
| `target_feature_overlap` | `check_target_feature_overlap` | blocking |
| `direct_mathematical_derivation` | `check_direct_derivation` | blocking |
| `proxy_leakage` | `check_proxy_leakage` | high |
| `spatial_leakage` | `check_spatial_leakage` | high |
| `temporal_leakage` | `check_temporal_compatibility` | high |
| `geographic_matching_risk` | `check_geographic_matching` | high |
| `insufficient_target_coverage` | `check_target_coverage` | high |
| `duplicate_or_conflicting_observations` | `check_duplicate_target_observations` | high |
| `incompatible_measurement_periods` | `check_measurement_period_consistency` | high |

`run_leakage_suite` aggregates the findings **fail-closed**. Instead of a bare
boolean it reports a **tri-state** status (`leakage_status ∈ LEAKAGE_STATUSES`):

| Status | Meaning |
| --- | --- |
| `no_leakage_detected` | Every **required** check actually ran and returned "no leakage". This is the *only* status for which `leakage_free = True`. |
| `leakage_detected` | A check that ran positively detected leakage at `blocking` or `high` severity. |
| `unable_to_assess` | No detection, but a **required** check was skipped or could not be evaluated (no target frame; missing `origin_id`/target column; unknown measurement year). This is **never** a pass. |

The two properties this guarantees:

- **A skipped check is never a success.** A check whose required evidence is
  unavailable returns a `LeakageFinding` with `evaluated = False`, which is neither a
  detection nor a pass; the suite then reports `unable_to_assess`.
- **`leakage_free = True` is impossible without an actual assessment.** It holds only
  when `leakage_status == no_leakage_detected`. The absence of a detection does not, by
  itself, produce `leakage_free = True`.

Required and optional checks are declared explicitly and reported in every suite result
as `required_checks` / `optional_checks`, `skipped_required_checks` /
`skipped_optional_checks`, and `unevaluated_required_checks` /
`unevaluated_optional_checks`:

- **Required (gating) checks** — `REQUIRED_LEAKAGE_CHECKS`: target/feature overlap,
  direct derivation, proxy leakage, spatial leakage, temporal compatibility, geographic
  matching risk, insufficient coverage, duplicate/conflicting observations. If any
  cannot be evaluated, the suite returns `unable_to_assess`.
- **Optional (advisory) checks** — `OPTIONAL_LEAKAGE_CHECKS`: only
  `incompatible_measurement_periods`. The gate-bearing `temporal_leakage` check already
  compares the candidate's reference year with the feature period; within-target period
  consistency is an additional signal that needs per-observation years, which are often
  unavailable. Not evaluating it is recorded and disclosed but does not by itself
  invalidate the leakage-free claim — a *detection* from it still blocks.

Checks that require a target frame are **skipped and reported** when no frame is
supplied, so the suite works both as a pure concept audit and against a concrete
candidate observation table — and in the no-frame case it reports `unable_to_assess`
rather than `leakage_free = True`.

**Spatial validation is reused.** An origin-level target (keyed by `origin_id`) can reuse
the Phase 8.3 spatial blocks; a target keyed only by a coarser unit cannot, and risks
pseudo-replication. Documented spatial autocorrelation (Moran's I: nasr 0.852, obour
0.688, heliopolis 0.550) means origins are **not independent observations** and random
splits are disallowed. Temporal compatibility is judged against the documented feature
range (OSM live 2026, WorldPop 2020, HDX/CAPMAS 2017) with a `max_measurement_year_gap`
of 3 years. Areas are kept separate; `obour_city_nuca` is never loaded.

---

## 6. External target data opportunities

`design_decision` (candidate **concepts** only).

`EXTERNAL_TARGET_INVENTORY` documents five candidate concepts. **None is verified or
held.** The `potential_source` field names provider *categories* to look for; the
`candidate_named_sources` field lists concrete provider / dataset / programme **names as
proposals for separate verification**. Neither field asserts that a specific dataset
exists, is downloadable, is licensed, or covers the study areas — every name is prefixed
as *proposed, unverified*, no URL is recorded, and no dataset is downloaded.

| # | Target concept | Unit | Supported task | Independence |
| --- | --- | --- | --- | --- |
| 1 | Observed pedestrian counts / activity | pedestrians per unit time | regression | potentially independent (behaviour, not OSM) — verify |
| 2 | Independent mobility / travel-survey observations | household/person trip indicators | regression | conditional (coarser spatial support) — verify |
| 3 | Independently measured accessibility outcome | external index (unit varies) | regression | conditional (proxy risk) — verify |
| 4 | Observed service usage / facility utilization | visits/footfall per facility | regression | conditional (confounding, coverage) — verify |
| 5 | Independently collected neighbourhood urban indicators | neighbourhood index (varies) | classification | conditional (coarse support) — verify |

For each candidate the inventory records: measurement unit, potential source,
`candidate_named_sources` (concrete but *unverified* provider/dataset leads), geographic
coverage requirement, spatial-resolution requirement, temporal coverage/frequency, join
key / matching strategy, expected sample-size requirement, potential biases, an
independence assessment, the supported task, and the verification status.

The inventory preserves the distinction between **independent observed targets**
(behavioural/observed outcomes the project does not hold) and **derived analytical
indicators** (the project's own composite, dimension scores, cluster labels and equity
flags, which remain non-targets — see `NON_TARGET_COLUMNS`).

`VERIFIED_SOURCES_NOT_INDEPENDENT` records the three sources the project already
consumes — OpenStreetMap, WorldPop 2020, and geoBoundaries/HDX-CAPMAS boundaries. They
are **verified to exist** but are **not independent** of the project features and can
never serve as external validation targets.

All candidates carry `verification_status = proposed_candidate_not_verified`.

---

## 7. Readiness classification

`design_decision`. Four statuses with explicit criteria (`READINESS_CRITERIA`):

| Status | When it applies |
| --- | --- |
| `ready` | Independent target whose leakage status is certified `no_leakage_detected` (every required leakage check ran); coverage ≥ recommended (0.80); observations ≥ minimum (50); period compatible; spatially aware validation strategy defined. Many features/rows are **not** sufficient, and an unknown / `unable_to_assess` leakage status never counts as a pass. |
| `conditionally_ready` | Independent, `no_leakage_detected` target at ≥ minimum coverage/observations, but one **non-blocking** condition is unmet (coverage below recommended, or validation strategy only partially defined). |
| `not_ready` | A blocking condition is established: no independent target; a `leakage_detected` target; coverage/observations below the required minimum; or an incompatible measurement period. |
| `insufficient_evidence` | An independent target may exist but a required determination (coverage, observation count, measurement period) is **unknown**, or the leakage status is `unable_to_assess` (a required leakage check was skipped or unevaluable). Readiness is never granted. |

The classifier is rule-based and conservative. The **mandatory gate** is the independent
target with a **certified `no_leakage_detected` leakage status**. The classifier consumes
the tri-state `leakage_status` (not merely a boolean) via `_effective_leakage_status`,
which is **fail-closed and never returns `None`**:

- an **explicit, valid** `leakage_status` is authoritative (`leakage_detected` →
  `not_ready`; `unable_to_assess` → `insufficient_evidence`; only
  `no_leakage_detected` can reach `ready`);
- when `leakage_status` is **absent**, a legacy `leakage_free = False` resolves
  conservatively to `leakage_detected` (a detection is always safe to honour);
- when `leakage_status` is **absent**, `leakage_free = True` (or `None`/absent) resolves
  to **`unable_to_assess`** → `insufficient_evidence`. A bare boolean can never
  *establish* a certified `no_leakage_detected`, so **`leakage_free = True` alone can
  never produce `ready`**;
- an unrecognised `leakage_status` string is rejected outright
  (`SupervisedFeasibilityError`).

`leakage_free` is preserved **only as a derived reporting field** (it is `True` iff the
resolved status is `no_leakage_detected`, and `False` for `unable_to_assess`), never as
authoritative evidence.

A missing determination downgrades to `insufficient_evidence` rather than passing. The
**project status is the worst area status** (`not_ready` dominates `insufficient_evidence`
dominates `conditionally_ready` dominates `ready`); areas are never pooled. Each per-area
assessment carries both its **study-area-specific** caveats (`caveats.area`, from
`SOURCE_LIMITATION_CONTEXT` + `VALIDATION_CAVEATS[area]`) and the **project-wide (global)**
caveats (`caveats.global`, from `VALIDATION_CAVEATS["global"]`), verbatim; the consolidated
readiness JSON repeats both under `validation_caveats.global` / `validation_caveats.per_area`
and the Markdown report renders them in §7.

Current project state: no independent observed target exists, so every area is
`not_ready` and the project-level verdict is `not_ready`.

---

## 8. Outputs

`design_decision`. All output lives under `data/processed/ml/phase8_7/`:

| Artifact | Writer |
| --- | --- |
| `phase8_7_target_feasibility_assessment.json` | `write_target_feasibility_assessment` |
| `phase8_7_external_target_inventory.{csv,json}` | `write_external_target_inventory` |
| `phase8_7_leakage_assessment.json` | `write_leakage_assessment` |
| `phase8_7_area_readiness.{csv,json}` | `write_readiness_outputs` |
| `phase8_7_assessment_metadata.json` | `write_assessment_metadata` |
| `phase8_7_feasibility_report.md` | `write_feasibility_report_markdown` |

Every JSON artifact carries the `FEASIBILITY_SAFEGUARDS` block; the metadata artifact
records the methodology, thresholds, assumptions, limitations, documented eligible-origin
counts, Moran's I references, and the read-only input manifest. The external inventory
CSV/JSON clearly marks unverified candidates.

---

## 9. Tests

`design_decision`. `tests/test_phase8_7_supervised_feasibility.py` is authored (not
executed). Coverage:

- derived-target rejection; `walkability_score` rejection as an independent target;
  cluster-label ground-truth rejection;
- target-feature leakage detection (overlap, derivation, proxy);
- **fail-closed leakage semantics**: `evaluated = False` for unevaluable checks; an
  unassessed / frame-less suite yields `leakage_status = unable_to_assess` with
  `leakage_free = False`; `leakage_free = True` only for a fully-assessed
  `no_leakage_detected`; explicit required-vs-optional check partitioning;
- missing target and insufficient coverage; duplicate/conflicting observations;
- invalid geographic (no shared id) and temporal (incompatible year / mixed periods)
  matching;
- per-area readiness classification and project-level worst-area aggregation;
- **readiness consumes the tri-state status**: `unable_to_assess` and unknown/absent
  leakage evidence cannot yield `ready`; `leakage_detected` yields `not_ready`; a bare
  `leakage_free = True` **without** an explicit `leakage_status` cannot produce `ready`
  (it resolves to `unable_to_assess`); a legacy `leakage_free = False` remains
  conservatively handled as `leakage_detected`; an explicit tri-state status is
  authoritative over the legacy boolean; an unknown status value is rejected;
- **`cluster_label` registry rejection is independent of the leakage suite**: the suite
  cannot positively classify the unsupervised label as a derivation, yet the target
  registry rejects it as supervised ground truth (`unsupervised_label_not_ground_truth`);
- **global + per-area validation caveats** are present, verbatim, in both the per-area
  payload (`caveats.global` / `caveats.area`) and the consolidated readiness payload
  (`validation_caveats.global` / `validation_caveats.per_area`);
- **named external sources** are present and marked *proposed/unverified*, with no URLs;
- thresholds are documented as project conventions;
- consolidated output schemas (feasibility, leakage, readiness, metadata);
- exclusion of the forbidden study area;
- preservation of the Phase 8.1–8.6 source artifacts (byte-for-byte snapshot).

The synthetic on-disk fixture writes only Phase 8.1 cohort metadata and stand-in Phase
8.2–8.6 files inside `tmp_path`; no real project artifact is read or written.

---

## 10. Thresholds

| Threshold | Value | Rationale |
| --- | --- | --- |
| `min_required_coverage_fraction` | 0.60 | below this, no within-area model can be contemplated |
| `recommended_coverage_fraction` | 0.80 | coverage condition fully satisfied |
| `min_required_target_observations` | 50 | minimum distinct observations |
| `reference_measurement_year` | 2020 | WorldPop reference year of the features |
| `max_measurement_year_gap` | 3 | maximum compatible \|target_year − reference_year\| |
| `gaps_m` | (0, 500) | Phase 8.5 sensitivity configurations referenced |

These are **project-chosen conventions, not empirical estimates**.

---

## 11. Limitations

- The external inventory is a set of **unverified** data opportunities (including the
  *proposed, unverified* named providers); no candidate is confirmed to exist, be
  downloadable or be licensed.
- Readiness thresholds are conventions, not empirical estimates.
- Leakage is assessed **fail-closed**: an `unable_to_assess` status (a skipped or
  unevaluable required check) is never treated as leakage-free and cannot yield a
  `ready` classification.
- Strong spatial autocorrelation means origins are not independent observations and
  random splits are disallowed.
- `heliopolis` (140 origins) and `obour_city` (217 origins) are small-n; `obour_city`
  additionally has severe OSM POI under-coverage.
- `obour_city_nuca` remains unavailable (boundary pending) and is never assessed.
- Both project-wide (global) and study-area-specific validation caveats are carried
  verbatim into the consolidated readiness outputs; neither set is dropped or paraphrased.
- No predictive performance is claimed — no valid independent target exists.

---

## 12. Decisions requiring review

1. Threshold values (0.60 / 0.80 / 50 / gap 3) are **project-chosen conventions, not
   empirically validated values**; confirm they match the project's scientific intent.
2. The external inventory now lists, alongside provider categories, concrete named
   providers/datasets explicitly marked **proposed, unverified** (no URLs, no availability,
   coverage or licence asserted). Confirm the named leads are appropriate and delete any
   that are not defensible.
3. (Resolved) `build_area_readiness_assessment` now carries **both** the per-area caveats
   (`caveats.area`) and the project-wide global caveats (`caveats.global`); the consolidated
   readiness JSON and Markdown report render both verbatim.
4. The readiness classifier hard-codes the "no independent target" gate for the present
   data; wiring concrete external-target evaluation into `build_area_readiness_assessment`
   is deferred until a verified independent target exists.

`requires_manual_runtime_verification`: all thresholds, the leakage suite and the
readiness classifier must be validated by running the test suite.
