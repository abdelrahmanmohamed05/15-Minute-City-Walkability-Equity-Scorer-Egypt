# Phase 8.7 — Supervised Prediction Feasibility Assessment

> Assessment only. No supervised model is trained, no target is fabricated, and no external dataset is downloaded.

## 1. Verdict

**NOT YET SCIENTIFICALLY FEASIBLE — VALID INDEPENDENT TARGET REQUIRED**

### Why supervised prediction is blocked

- walkability_score is an exact weighted sum of the four dimension scores (formula reconstruction, not prediction).
- The four dimension scores are deterministic aggregations of the features.
- walkability_class and the equity flags are rule-derived.
- Phase 8.4 cluster labels are an exploratory grouping, not ground truth.
- allocated_population is a modelled analytical input, not an outcome.
- No externally observed walkability / footfall / access-outcome dataset is held.

### What would be required

- An independently observed outcome with defensible spatial alignment to the 250 m origin grid.
- A measurement period compatible with the documented feature range (Features mix OSM live extracts (retrieved 2026) with WorldPop 2020 and HDX/CAPMAS COD-AB v01 (2017). No single feature 'year' exists; temporal compatibility must be judged against this documented range.).
- A licence permitting research use.
- A spatially aware validation strategy (Phase 8.3 blocks / leave-one-area-out).

## 2. Project-level readiness

**Status: `not_ready`**

A blocking condition is established: no independent target exists, or the target is leakage_detected (derivation / overlap / proxy), or coverage / observation count is below the required minimum, or the measurement period is incompatible.

No independent observed target exists; every area is blocked until one is acquired, verified and aligned.

| Study Area | Status | Eligible Origins | Independent Target |
| --- | --- | ---: | --- |
| heliopolis | `not_ready` | 140 | False |
| nasr_city | `not_ready` | 1045 | False |
| obour_city | `not_ready` | 217 | False |

## 3. Candidate targets (project-internal)

| Target | Verdict | Independent | Supports | Rationale |
| --- | --- | --- | --- | --- |
| `walkability_score` | derived_from_features | False | neither | Exact deterministic weighted sum of the four dimension scores. Any model predicting it from those components is performing formula reconstruction, not independent predictive validation. |
| `walkability_class` | derived_from_features | False | neither | Discretised form of the composite walkability_score; carries the same circularity and adds only threshold-boundary artefacts. |
| `accessibility_score` | derived_from_features | False | neither | Deterministic capped-ratio aggregation of the accessibility time-band indicators, which are themselves features. |
| `connectivity_score` | derived_from_features | False | neither | Deterministic aggregation of five connectivity indicators that are themselves features. |
| `service_diversity_score` | derived_from_features | False | neither | Deterministic function of active_categories_15m, which is a feature. |
| `network_density_score` | derived_from_features | False | neither | Deterministic function of the local network length / density indicators, which are features. |
| `allocated_population` | analytical_input_not_outcome | False | neither | A WorldPop-derived analytical *input* used to weight accessibility, not an observed outcome. Predicting it from accessibility inverts causality and is not a walkability target. |
| `is_zero_access_15m` | derived_from_features | False | neither | Rule-derived from the accessibility signal; predicting it from the same accessibility features is reconstruction. |
| `is_below_3_pois_15m` | derived_from_features | False | neither | Rule-derived accessibility threshold flag, not an observation. |
| `is_low_acc_score` | derived_from_features | False | neither | Rule-derived accessibility-score flag, not an observation. |
| `cluster_label` | unsupervised_label_not_ground_truth | False | neither | An exploratory Phase 8.4 clustering label. It is produced by an unsupervised algorithm over the same features and is never ground truth; using it as a classification target would be circular. |
| `score_completeness` | operational_descriptor | False | neither | A data-quality descriptor, not an outcome. |
| `data_confidence` | operational_descriptor | False | neither | An operational provenance descriptor, not an outcome. |

## 4. External target data opportunities (unverified)

All candidates below are **unverified** data opportunities. No availability, coverage or licence is asserted. `candidate_named_sources` lists concrete provider / dataset names only as **proposals for separate verification** — presence on this list does not imply that a dataset exists, is downloadable, is licensed, or covers the study areas.

### Observed pedestrian counts / pedestrian activity

- **Unit:** pedestrians per unit time (e.g. counts/hour) at a point or screenline
- **Potential source (category):** Municipal/transport-authority manual or automated count programmes (provider to be verified); academic field campaigns
- **Proposed named sources (unverified):** Strava Metro (aggregated active-travel counts) — proposed, unverified; Egypt coverage in the study areas is not asserted.; Telraam citizen-science traffic counters — proposed, unverified; device coverage in the study areas is not asserted.; Municipal / Greater Cairo transport-authority pedestrian count campaigns — proposed, unverified; existence and access not asserted.
- **Geographic coverage required:** Must cover the same three study areas; separate coverage per area.
- **Spatial resolution required:** Point or short-segment counts that can be attributed to the 250 m origin grid (or aggregated to explicit origin buffers).
- **Temporal coverage / frequency:** Averaged observation window comparable to the feature period; repeated counts preferred. Availability unverified.
- **Join key / matching:** No shared origin_id expected; precise coordinates + a documented nearest-origin or buffer rule. Spatial matching risk must be assessed.
- **Sample size requirement:** Enough counted locations to train/evaluate within an area; heliopolis (140 origins) is the binding small-n constraint.
- **Potential biases:** Count locations are rarely random (busy streets over-sampled).; Season/weather/time-of-day bias.; Coverage may differ systematically between neighbourhoods (equity bias).
- **Independence:** Potentially independent (observes behaviour, not OSM structure) — but only if not derived from the same OSM network; must be verified.
- **Supported task:** regression
- **Verification status:** `proposed_candidate_not_verified`
- **Notes:** Strongest candidate concept; requires a verified holder and licence before use.

### Independent mobility / travel-survey observations

- **Unit:** household- or person-level trip/transport indicators (survey instrument)
- **Potential source (category):** National statistics office household travel/mobility survey (provider and Egypt coverage to be verified)
- **Proposed named sources (unverified):** CAPMAS (Egypt Central Agency for Public Mobilization and Statistics) household / mobility survey rounds — proposed, unverified; the existence of a usable travel module and its access terms are not asserted.; World Bank / ITDP urban-mobility studies for Greater Cairo — proposed, unverified; availability and granularity not asserted.
- **Geographic coverage required:** Sub-district granularity sufficient to map to study areas; city-level tables are too coarse for origin-level modelling.
- **Spatial resolution required:** District/qism/shiyakha level at best; would require an explicit, documented aggregation and accept ecological-fallacy risk.
- **Temporal coverage / frequency:** Survey rounds are infrequent; the available round may not match the feature period. Availability unverified.
- **Join key / matching:** Area-name / P-code join to study-area boundaries — approximate and not origin-level.
- **Sample size requirement:** Survey samples are usually far smaller than the origin count; power is a concern for origin-level regression.
- **Potential biases:** Self-reported mobility and recall bias.; Sampling frames under-represent informal settlements.; Spatial aggregation hides within-district variation.
- **Independence:** Potentially independent of project features, but only at a coarser spatial support; independence is conditional and unverified.
- **Supported task:** regression
- **Verification status:** `proposed_candidate_not_verified`
- **Notes:** Spatial-support mismatch is the main scientific obstacle.

### Independently measured accessibility outcome

- **Unit:** externally computed accessibility index or observed access rate (unit varies)
- **Potential source (category):** Independent research/urban-observatory accessibility index (holder to be located and verified)
- **Proposed named sources (unverified):** ITDP 'Pedestrians First' walkability index — proposed, unverified; Egypt coverage at origin level is not asserted.; Walk Score-style commercial accessibility indices — proposed, unverified; Egypt coverage and licence are not asserted.; Independent research / urban-observatory accessibility indices — proposed, unverified; holder and access terms not asserted.
- **Geographic coverage required:** Same three study areas, area-separate.
- **Spatial resolution required:** Origin-level or finer to align with the 250 m grid; coarser support introduces spatial leakage.
- **Temporal coverage / frequency:** A single, dated release is acceptable if its reference year is documented. Availability unverified.
- **Join key / matching:** Prefer a shared identifier; otherwise precise coordinates with a documented matching rule.
- **Sample size requirement:** One value per origin at minimum to permit spatial-block validation.
- **Potential biases:** Index construction choices may themselves depend on OSM inputs (a proxy-leakage risk that must be checked before use).; Different methodology can make the index non-comparable to project outputs.
- **Independence:** Independent only if its construction does not reuse OSM/WorldPop inputs; this must be verified — otherwise it is a proxy for features.
- **Supported task:** regression
- **Verification status:** `proposed_candidate_not_verified`
- **Notes:** High proxy-leakage risk; verify the index's input sources before use.

### Observed service usage / facility utilization

- **Unit:** observed utilization (visits/footfall per facility per period)
- **Potential source (category):** Facility operators or municipal records (provider to be verified)
- **Proposed named sources (unverified):** Facility-operator visit / footfall records (e.g. school, clinic, retail operators) — proposed, unverified; access terms not asserted.; Municipal service-utilization registers — proposed, unverified; existence and granularity not asserted.; Aggregated mobility-platform 'popular times'-style signals — proposed, unverified; terms of use and coverage not asserted.
- **Geographic coverage required:** Facilities must be linkable to origins within the three areas only.
- **Spatial resolution required:** Per-facility values attributed to origins via network access; a supply-side observation, not an origin outcome.
- **Temporal coverage / frequency:** Operational records vary in period and completeness. Unverified.
- **Join key / matching:** Facility location/identifier → origin access mapping; multiple origins share a facility (pseudo-replication risk).
- **Sample size requirement:** As many facilities as exist (19 POIs in obour_city is far too few).
- **Potential biases:** Utilization reflects capacity, pricing and opening hours, not only accessibility — confounding is severe.; obour_city's sparse OSM POIs make coverage acutely incomplete.
- **Independence:** Potentially independent (demand-side), but confounded and coverage-limited; independence is conditional and unverified.
- **Supported task:** regression
- **Verification status:** `proposed_candidate_not_verified`
- **Notes:** Confounding and obour_city coverage make this weak without extra controls.

### Independently collected neighbourhood-level urban indicators

- **Unit:** neighbourhood indicator (e.g. audit score, quality-of-life index; unit varies)
- **Potential source (category):** Independent urban audits / research programmes (holder to be verified)
- **Proposed named sources (unverified):** UN-Habitat Global Urban Observatory / urban indicator programme — proposed, unverified; Egypt coverage and granularity not asserted.; WHO urban-health indicator sets — proposed, unverified; availability at study-area granularity not asserted.; Independent field urban-audit programmes (e.g. research-university neighbourhood audits) — proposed, unverified; holder not asserted.
- **Geographic coverage required:** Study-area or finer, area-separate.
- **Spatial resolution required:** Neighbourhood units are usually coarser than 250 m origins; an explicit aggregation with ecological-fallacy caveats is required.
- **Temporal coverage / frequency:** Single audits; period must be documented.
- **Join key / matching:** Area/neighbourhood name or polygon overlay; not origin-level.
- **Sample size requirement:** One value per neighbourhood; may be too few units for within-area validation.
- **Potential biases:** Neighbourhood delineations differ from the project's single-polygon areas and may not nest.; Ecological fallacy when projected to origins.
- **Independence:** Potentially independent if collected by field audit rather than from OSM; must be verified.
- **Supported task:** classification
- **Verification status:** `proposed_candidate_not_verified`
- **Notes:** Coarse support limits use to aggregated, not origin-level, tasks.

## 5. Sources already used by the project (verified, NOT independent)

| Source | Role | Why it is not a target |
| --- | --- | --- |
| OpenStreetMap (OSM) | Network and POI input to the project features | OSM structure is the direct input to the connectivity / network-density / accessibility features, so an OSM-derived index would reproduce the predictors rather than validate them. |
| WorldPop 2020 | Modelled population input to population weighting | Population is an analytical input used to weight accessibility; it is modelled, not observed, and is not a walkability outcome. |
| geoBoundaries (EGY ADM2) / HDX-CAPMAS COD-AB | Administrative boundary / P-code reference | Boundaries are geometry, not an outcome; they carry no observed walkability signal. |

## 6. Leakage checks (fail-closed)

The leakage suite is **fail-closed**. It reports a tri-state status: `leakage_detected`, `unable_to_assess`, or `no_leakage_detected`. `leakage_free` is `True` only for `no_leakage_detected`; a skipped or unevaluable **required** check yields `unable_to_assess`, which is never treated as a pass.

**Required (gating) checks:** `target_feature_overlap`, `direct_mathematical_derivation`, `proxy_leakage`, `spatial_leakage`, `temporal_leakage`, `geographic_matching_risk`, `insufficient_target_coverage`, `duplicate_or_conflicting_observations`

**Optional (advisory) checks:** `incompatible_measurement_periods`

The following leakage kinds are checked explicitly:

- `target_feature_overlap`
- `direct_mathematical_derivation`
- `proxy_leakage`
- `spatial_leakage`
- `temporal_leakage`
- `geographic_matching_risk`
- `insufficient_target_coverage`
- `duplicate_or_conflicting_observations`
- `incompatible_measurement_periods`

See `phase8_7_leakage_assessment.json` for the per-target results.

## 7. Validation caveats

Both project-wide (global) and study-area-specific caveats are carried below, verbatim from `clustering_validation.VALIDATION_CAVEATS`. They are preserved, not paraphrased.

### 7.1 Global (project-wide) caveats

- Gap 500 is a sensitivity configuration, not an empirically estimated autocorrelation range.
- Spatial gaps do not prove independence of observations.
- Internal clustering metrics do not establish scientific validity.
- Cluster profiles are descriptive, not causal.
- The Walkability Score is not ground truth.
- A failed or infeasible fold must be reported, not hidden.

### 7.2 Study-area-specific caveats

**heliopolis**

- Heliopolis has 140 eligible origins.
- Only 7 spatial blocks and 2 folds exist at the selected configuration (block size 2000 m).
- At the Gap 500 sensitivity configuration the minimum retained training fraction was 0.64.
- These results may be too limited for strong generalization claims.

**nasr_city**

- Nasr City has 1,045 eligible origins.
- Isochrone coverage is limited to 250 of the 1,045 origins.
- Accessibility completeness must not be overstated.

**obour_city**

- Obour City has 217 eligible origins.
- Only 19 mapped POIs exist across 3 of the 5 service categories.
- The active boundary is EG1413 only, not the full NUCA extent.
- Low observed accessibility cannot be interpreted as proof of real-world service absence.

## 8. Safeguards

- Assessment only — no supervised model is trained.
- No target label or observation is fabricated.
- walkability_score is never a target, a feature, an explanatory variable or an importance source.
- The four dimension scores and the derived classification are analytical quantities, not independent targets.
- Phase 8.4 cluster labels are an exploratory grouping, not supervised ground truth.
- No imputation of missing target observations is performed.
- No external dataset is downloaded in this phase.
- No predictive performance is claimed without a valid independent target.
- Study areas are kept separate; obour_city_nuca is never loaded.
- Existing Phase 8.1–8.6 artifacts and Phase 2–5 outputs are read-only.

---

No supervised model was trained. No target was fabricated. No external dataset was downloaded. Phase 8.1–8.6 artifacts and Phase 2–5 outputs remain unchanged.
