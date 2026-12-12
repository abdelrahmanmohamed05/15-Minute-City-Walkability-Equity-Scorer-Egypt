# Obour City — Continental School Sensitivity (official vs. with-Continental)

| Item | Value |
|---|---|
| Study area | `obour_city` (`قسم العبور`, EG1413) |
| Official result | POI **centroid inside** the verified boundary — Continental School **excluded** |
| Sensitivity variant | The same pipeline with that one school re-included |
| Variant location | `data/processed/sensitivity/obour_city_continental/` |
| Served by the API | **No.** Every endpoint resolves fixed `data/processed/<dataset>/<area>_<artifact>` paths, so this folder is unreachable from the API and from the frontend |
| Served artifacts modified by this variant | None |
| OSM data vintage | `2026-12-12T16:07:01Z` (`osm3s.timestamp_osm_base`), mirror `https://z.overpass-api.de/api` |
| Boundary rule provenance | Recorded in `data/raw/osm/obour_city/download_metadata.json` → `pois.boundary_rule*` |

## The edge-straddling case

`way/1593680961` — *The Continental School of Cairo* (`amenity=school`, footprint 15,293.2 m²):

| Property | Value |
|---|---|
| Centroid inside the boundary | **no** |
| Centroid distance outside the boundary | **55.5 m** |
| Share of footprint inside the boundary | **9.7%** |
| Nearest official Obour POI | 1,038.0 m (`way/773688361`, AutoVroom) |
| Duplicate of any official POI (same name / <50 m) | no |
| Classification | `education` / `school` |

It is a genuine, independently mapped school that the official rule drops because the rule is
centroid-based. It is large enough, and close enough to the boundary, that its exclusion is worth
quantifying rather than assuming.

The variant was produced by re-running the accessibility and equity chain with 24 POIs instead of 23,
on the same pedestrian graph, origins, population allocation and cost model. Nothing else differs.

## Independent verification

| Check | Result |
|---|---|
| The 23 official POIs snap to the same status/node in the sensitivity harness | 23/23, 0 mismatches |
| Max snap-distance difference for the official POIs | 0.00 m |
| Official side recomputed through this harness vs. served accessibility | 0 mismatched origins across all 6 reachable-count columns (`5/10/15 min` total and education) |
| POI counts | 23 official → 24 with Continental; education 4 → 5 |
| Snapping of the variant set | 24/24 snapped, 21 virtual nodes; education mean snap distance 40.46 m |

Because the harness reproduces the served result exactly when the school is removed, the differences
below are attributable to that single POI.

## Education access (5 / 10 / 15 min)

| Threshold | % origins with access (official → with-Continental) | Δ | Mean reachable per origin | Δ | Population-weighted reachable | Δ |
|---|---:|---:|---:|---:|---:|---:|
| 5 min | 5.99 → 6.45 | +0.46 | 0.060 → 0.065 | +0.005 | 0.067 → 0.070 | +0.003 |
| 10 min | 22.58 → 24.42 | +1.84 | 0.327 → 0.346 | +0.019 | 0.352 → 0.369 | +0.017 |
| 15 min | 35.94 → 40.09 | **+4.15** | 0.691 → 0.733 | +0.042 | 0.733 → 0.773 | +0.040 |

Origins with education access at 15 min: 78 → 87 (+9 of 217).
Share of population with education access at 15 min: 36.79% → 40.80%.
Median nearest education time: 8.73 → 8.81 min (the new facility serves a north-eastern pocket that
was already partly served, so the median is essentially unchanged while the tail improves).

## Average accessibility and zero access

| Metric | Official | With-Continental | Δ |
|---|---:|---:|---:|
| Avg accessibility score (unweighted, 217 valid origins) | 12.214 | 12.485 | +0.271 |
| Population-weighted accessibility score | 12.235 | 12.490 | +0.255 |
| Residents with zero access in 15 min | **18.51%** (9,912.12) | **17.59%** (9,420.62) | −0.92 pp (−491.50) |
| Origins with zero access in 15 min | 38 | 35 | −3 |
| Residents with limited access (<3 POIs in 15 min) | 62.51% (33,470.95) | 62.51% (33,470.95) | 0.00 pp |
| Gini (accessibility score, population-weighted) | 0.5241 | 0.5095 | −0.0146 |

## Interpretation

- The official result is **conservative for education**: excluding Continental understates education
  access at 15 min by 4.15 percentage points of origins (36.79% → 40.80% of population) and
  understates the district's average accessibility score by ~0.27 points (≈2.2% of the score).
- The effect is spatially tight: the 9 origins that gain 15-minute education access all lie 47–959 m
  **north / north-west** of the school, inside the same boundary-adjacent pocket. 3 of those 9 had no
  reachable POI of any category in the official run, which is why the zero-access count falls 38 → 35
  (−0.92 pp of population). None of the 9 crosses the 3-POI threshold, so the "limited access" share is
  identical (133 origins) in both variants.
- Inequality indicators improve slightly with the school included (Gini 0.5241 → 0.5095), i.e. the
  official result is also conservative about how evenly education is distributed.
- None of this reverses a conclusion: Obour remains service-sparse (education access 40.09% even with
  the school counted) and public transport remains 0 in both variants.

## Caveats

- A single-POI sensitivity, not a general re-definition of the boundary rule. A polygon-share rule
  (e.g. "include when ≥10% of the footprint is inside") would admit this school *and* require a
  systematic audit of every edge-straddling feature in all three study areas, which has not been done.
- Snapping remains Euclidean (max 100 m) with no barrier test; the school's snapped distance is 48.62 m,
  so a barrier between the footprint and the served edge would weaken the measured gain.
- The school's own access road is inside the boundary, but pupils are assumed to arrive on foot from the
  surrounding origins; no school-catchment or enrolment data exists in this project.
- Population weights are WorldPop 2020 Constrained; the allocation is identical in both variants, so the
  comparison is internally consistent but inherits the modeled-population caveat.

## Files

Written by the variant run (none served):

- `data/processed/sensitivity/obour_city_continental/obour_city_continental_sensitivity.json` — machine-readable comparison, including the verification block
- `data/processed/sensitivity/obour_city_continental/obour_city_continental_accessibility.gpkg` / `.csv` / `_accessibility_summary.json`
- `data/processed/sensitivity/obour_city_continental/obour_city_continental_snapped_pois.gpkg`
