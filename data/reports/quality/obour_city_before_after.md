# Obour City — Before / After Re-run (2026-12-12)

Scope: **`obour_city` only**. POI collection was re-pulled for this area, and every downstream
artifact that consumes Obour POIs was regenerated (dedup → pedestrian network → POI snapping →
accessibility → walkability → equity → Phase 8.1–8.7). `heliopolis` and `nasr_city` served outputs
were **not** modified: their derived Phase-4 inputs were rebuilt in memory only so the cross-area
ML summaries could run, and every regenerated heliopolis/nasr ML file was byte-compared against the
served copy first (identical except generation timestamps / recorded input paths).

| Item | Value |
|---|---|
| "Before" source | Snapshot of served artifacts taken before the re-run: `D:\obour_snapshot_pre_rereun_2026-12-12` (92 files, outside the repository) |
| "After" source | Served artifacts in `data/processed/**` and `data/reports/**` after this run |
| OSM data vintage (`osm3s.timestamp_osm_base`) | `2026-12-12T16:07:01Z` |
| Retrieval timestamp (UTC) | `2026-12-12T16:07:31Z` |
| Overpass mirror | `https://z.overpass-api.de/api` (`https://z.overpass-api.de/api/interpreter`) |
| Attribution | © OpenStreetMap contributors (ODbL 1.0) |
| Boundary rule (official) | POI **centroid inside** the verified polygon (`قسم العبور`, EG1413) |
| Network / origins / population | Unchanged: 3,694 nodes / 11,270 directed edges, 279 origins (217 valid), WorldPop 2020 Constrained, 53,548.52 allocated population |

Why the numbers move: the previous served Obour pull returned **zero** education features, so education
access was structurally 0.0 and the composite accessibility/service-diversity dimensions were depressed.
The fresh pull returns 5 education footprints that intersect the boundary; 4 have centroids inside and
are included, 1 (The Continental School of Cairo) is excluded by the boundary rule — see
`obour_city_continental_sensitivity.md`. The education tag rules were also widened earlier
(`building=school`, `amenity=language_school`, `amenity=kindergarten`, `amenity=university|college`)
but this pull's 4 included schools are all `amenity=school`, so the gain comes from the successful
re-pull, not from the tag widening.

## 1. POIs per category

| Category | Before | After | Δ |
|---|---:|---:|---:|
| education | 0 | 4 | **+4** |
| grocery | 16 | 16 | 0 |
| healthcare | 1 | 1 | 0 |
| parks_recreation | 2 | 2 | 0 |
| public_transport | 0 | 0 | 0 |
| **Total mapped POIs** | **19** | **23** | **+4** |
| Category coverage | 3 / 5 | 4 / 5 | +1 |

Subcategory detail after the run: `education/school` 4, `grocery/supermarket` 14, `grocery/grocery_store` 2,
`healthcare/clinic` 1, `parks_recreation/recreational_space` 2.

Included schools: Oxford Modern School (`way/1593680962`), STEM High School Qalyubia (`node/14484025161`),
New Castle Language School (`node/14484025162`), Othman Ben Affan Language School (`node/14484025163`).

Boundary-rule effect: 24 features intersect the boundary; 1 is dropped because its centroid falls
**55.5 m outside** (`way/1593680961`, The Continental School of Cairo, 15,293 m² footprint, 9.7% inside).
The raw archive at `data/raw/osm/obour_city/pois/obour_city_pois_raw.gpkg` keeps all 24 rows, and
`download_metadata.json` now records the rule, the excluded feature and its geometry.

## 2. Accessibility

| Metric | Before | After | Δ |
|---|---:|---:|---:|
| Valid origins | 217 | 217 | 0 |
| Origins with **no** reachable service | 53 | **38** | −15 |
| Avg reachable POIs within 5 min | 0.27 | 0.33 | +0.06 |
| Avg reachable POIs within 10 min | 0.99 | 1.32 | +0.33 |
| Avg reachable POIs within 15 min | 2.04 | 2.73 | +0.69 |

Per-category (share of valid origins with ≥1 facility and mean reachable at 15 min):

| Category | % origins with access (before → after) | Median nearest time (min) | Mean reachable @15 min |
|---|---|---|---:|
| education | **0.00 → 35.94** | none → 8.73 | **0.00 → 0.69** |
| grocery | 64.52 → 64.52 | 9.16 | 1.65 |
| healthcare | 15.21 → 15.21 | 10.63 | 0.15 |
| parks_recreation | 23.96 → 23.96 | 10.72 | 0.24 |
| public_transport | 0.00 → 0.00 | none | 0.00 |

Only education changes; every other category is bit-identical to the snapshot, as expected from a
single-category addition.

## 3. Walkability

| Metric | Before | After | Δ |
|---|---:|---:|---:|
| Mean walkability score | 40.80 | **44.25** | +3.45 |
| Median walkability score | 40.00 | 40.78 | +0.78 |
| Dimension: accessibility (0.40) | 8.26 | **12.21** | +3.95 |
| Dimension: service_diversity (0.20) | 9.83 | **19.17** | +9.34 |
| Dimension: connectivity (0.20) | 96.56 | 96.56 | 0.00 |
| Dimension: network_density (0.20) | 81.09 | 81.09 | 0.00 |

Classification distribution (217 complete-score origins):

| Class | Before | After |
|---|---:|---:|
| Very Low | 5 | 5 |
| Low | 100 | 92 |
| Moderate | 112 | 87 |
| High | 0 | 33 |
| Incomplete | 62 | 62 |

Connectivity and network density are unchanged because the pedestrian network was rebuilt
deterministically from the preserved raw graph (identical node/edge counts and origin snapping),
so the entire walkability change is attributable to the newly mapped education facilities.

One diagnostic-only value moved: the infrastructure diagnostic (`infrastructure_diagnostic`)
records observed sidewalk coverage of **0.02% → 0.00%** (a single edge carried `sidewalk=*` in the
prior road layer). This diagnostic is excluded from the composite score
(`included_in_composite: false`) because observed coverage is below the 50% threshold, and
surface/lit/foot coverage was already 0% before the re-run, so it does not affect any score above.

## 4. Equity

| Metric | Before | After | Δ |
|---|---:|---:|---:|
| Population-weighted accessibility score | 8.049 | **12.235** | +4.19 |
| Population-weighted reachable POIs (5 / 10 / 15 min) | 0.253 / 1.003 / 2.026 | 0.320 / 1.355 / 2.760 | +0.067 / +0.352 / +0.734 |
| Residents with **zero** access in 15 min | **26.07%** (13,960.11) | **18.51%** (9,912.12) | −7.56 pp (−4,047.99) |
| Origins with zero access in 15 min | 53 | 38 | −15 |
| Residents with **limited** access (<3 POIs in 15 min) | **71.40%** (38,233.21) | **62.51%** (33,470.95) | −8.89 pp (−4,762.26) |
| Origins with limited access | 153 | 133 | −20 |
| Accessibility score < 30 | 99.41% (53,233.07) | 88.42% (47,346.10) | −10.99 pp |
| Low walkability **and** poor access | 51.97% (27,829.24) | 48.50% (25,969.34) | −3.47 pp |
| Gini (accessibility score, population-weighted) | 0.5255 | **0.5241** | −0.0014 |
| Gini (reachable POIs @15 min) | 0.5620 | 0.5414 | −0.0206 |
| Theil T (accessibility score) | 0.506396 | 0.482184 | −0.0242 |
| Atkinson (ε = 0.5) | 0.3354 | 0.2972 | −0.0382 |
| Population-weighted education POIs @15 min | 0.00 | **0.733** | +0.733 |

Gini barely moves while shares move sharply: the improvement is concentrated in the underserved tail
(zero-access and <3-POI origins), which is what lifts the bottom of the distribution without changing
overall concentration much.

### Education access at 5 / 10 / 15 minutes (official result)

| Threshold | % origins with access (before → after) | Mean reachable per origin | Pop-weighted reachable |
|---|---|---:|---:|
| 5 min | 0.00 → **5.99** | 0.000 → 0.060 | 0.000 → 0.067 |
| 10 min | 0.00 → **22.58** | 0.000 → 0.327 | 0.000 → 0.352 |
| 15 min | 0.00 → **35.94** | 0.000 → 0.691 | 0.000 → 0.733 |

Median nearest education time after the run: **8.73 min** (was undefined — no education POI existed).

## 5. Neighborhood-type breakdown (Phase 8.4 / 8.5)

Dimension-level clustering keeps **k = 3** (k-means, standard scaling, seed 42) but the profile of the
types shifts with the new education facilities. Profiles below are cluster means of the four
walkability dimensions.

| Type | Before (n, %) | After (n, %) | Accessibility | Service diversity | Connectivity | Network density |
|---|---|---:|---:|---:|---:|---:|
| A — connected residential interior, no services mapped nearby | 130 (59.9%) | 109 (50.2%) | 5.79 → 6.74 | 0.00 → 0.76 | 99.02 → 98.74 | 82.59 → 79.55 |
| B — served, well-connected core | 59 (27.2%) | 81 (37.3%) | 16.85 → **23.03** | 36.15 → **50.33** | 99.95 → 99.97 | 96.88 → 96.79 |
| C — sparsely connected periphery | 28 (12.9%) | 27 (12.4%) | 1.62 → 1.86 | 0.00 → 0.00 | 77.98 → 77.56 | 40.91 → 40.23 |

Reading: type B absorbs 22 more origins (the origins that gained education access), type A loses 21
(the same origins re-classified), and the peripheral type C is stable. No neighborhood changes
its connectivity/density character — only its service-side profile.

| Clustering summary | Before | After |
|---|---|---|
| Dimension level: algorithm / k / silhouette | kmeans / 3 / 0.54243 | kmeans / 3 / 0.51340 |
| Indicator level: algorithm / k / silhouette | kmeans / 2 / 0.33980 | kmeans / 2 / 0.37343 |
| Indicator-level cluster sizes | 88 / 129 | 86 / 131 |
| Spatial-fold held-out ARI vs reference (gap 0 m / 500 m) — dimension | 0.9086 / 0.9241 | 0.9166 / 0.9326 |
| Spatial-fold held-out ARI vs reference (gap 0 m / 500 m) — indicator | 0.8968 / 0.8227 | 0.9525 / 0.8354 |
| Stability confidence — dimension | supported_across_folds | supported_across_folds |
| Stability confidence — indicator | partially_supported | partially_supported |

## 6. Cross-area summaries refreshed

These include Obour and were regenerated in the same run (heliopolis/nasr rows unchanged):

- `data/reports/cross_area/cross_area_comparison.{md,csv}` and `data/reports/figures/cross_area_comparison.png`
- `data/reports/walkability/cross_area_walkability_summary.{md,csv}`
- `data/reports/equity/final_report.md`
- `data/processed/ml/feature_matrix_summary.{json,md}`, `data/processed/ml/feature_quality/*`
- `data/processed/ml/clusters/summary.json`, `data/processed/ml/validation/{summary.json,sensitivity_comparison.csv}`,
  `data/processed/ml/explainability/{cross_area_explainability_summary.json,cluster_summary.csv,explainability_summary.json}`,
  `data/processed/ml/feasibility/*`

## 7. Caveats

- Still a sparse-OSM district: 23 mapped POIs across 4/5 categories, so accessibility and service
  diversity remain under-representations of the real facility stock (public transport is still 0).
- Snapping is Euclidean to the nearest pedestrian edge (max 100 m, education mean 38.61 m) and does
  not test barriers (walls, fences, the Cairo–Ismailia desert road corridor).
- Population is WorldPop 2020 Constrained (modeled), not a 2026 CAPMAS count; 10.29% of boundary
  population stays unassigned to valid origins.
- The Continental School of Cairo is excluded by the documented boundary rule; its effect is quantified
  separately in `obour_city_continental_sensitivity.md` and in `docs/limitations`.
