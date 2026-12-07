# Phase 5 — Independent Final Verification Audit

**Audit Date**: 2026-12-07  
**Mode**: Read-Only Independent Verification (no source files, configs, or datasets modified).

---

## 1. Executive Verdict
**PASS WITH WARNINGS**

All population validation, conservation, Voronoi allocation, population-weighted accessibility, and inequality calculations (`Gini`, `Theil T`, `Atkinson eps=0.5`, `Lorenz`, `Bottom/Top 20%`) were independently recomputed from raw/processed artifacts and matched 100% to 3–4 decimal places. Phase 2–4 integrity is 100% intact (`75/75` SHA-256 checksums matched) and all `33/33` tests pass. Warnings stem from external data limitations (WorldPop 2020 modeled estimates without CAPMAS/GHSL cross-source validation, and Obour City's sparse 19-POI OSM coverage inside `EG1413`).

---

## 2. Source & Raster Verification
- **Dataset**: `egy_ppp_2020_UNadj_constrained.tif` (`WorldPop Egypt 2020 Constrained UN-Adjusted, BSGM, 100m`).
- **Metadata Verified**: `EPSG:4326`, resolution `(0.00083333°, 0.00083333°)`, `nodata = -99999.0`, `dtype = float32`, `units = people_per_pixel` (`counts`), `CC BY 4.0`, reference year `2020`.
- **Units & Clipping Verified** (`geospatial/equity/population_validation.py`): Pixel values are **not** multiplied by cell area; partial boundary cells are projected to `EPSG:32636` and weighted by exact `intersection_area / full_cell_area`. Zero negative values in all three areas.

---

## 3. Population Conservation Results (Independent Recompute)

| Study Area | Valid Cells (Partial) | Clipped Boundary Pop | Allocated to Valid Origins | Unassigned (Unsnapped Catchments) | Sliver Residual | Reconciliation Error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Nasr City** | 9,073 (497) | 666,310.15 | 624,115.83 | 42,194.32 (6.33%) | -0.0008 | 0.00000% |
| **Heliopolis** | 1,360 (243) | 131,725.88 | 126,177.86 | 5,548.02 (4.21%) | +0.0004 | 0.00000% |
| **Obour City** | 1,737 (137) | 59,691.46 | 53,548.52 | 6,142.94 (10.29%) | -0.0003 | 0.00000% |

- **`reconciliation_error_pct` Definition**: `abs((allocated_valid + unassigned) - total_boundary_pop) / total_boundary_pop * 100`.
- **Why Obour City Has Higher Unassigned Population (10.29%)**: `62 / 279` (`22.2%`) of Obour's 250 m grid origins are `unsnapped_beyond_max_distance` (>150 m from any mapped pedestrian node, largely in industrial/peripheral blocks of `EG1413`). Because all 279 origins participate in the Voronoi tessellation, WorldPop cells falling in those 62 unsnapped catchments (`6,142.94` people) are preserved as unassigned rather than forced onto distant valid origins.

---

## 4. Voronoi Allocation Audit
- **Verified** (`geospatial/equity/population_allocation.py`):
  - Voronoi polygons are built in `EPSG:32636` from original grid coordinates (`orig_lon`, `orig_lat`) of **all** Phase 3 origins (valid + unsnapped) and clipped to the verified study boundary.
  - Because `250 m` grid points are non-overlapping and include unsnapped catchments, Voronoi catchments form a mutually exclusive, collectively exhaustive partition of each boundary without nearest-origin fallback.
  - **Limitation**: Euclidean Voronoi catchments ignore physical barriers (highways, walls) and assume uniform residential density within each ~100 m pixel intersection.

---

## 5. Population-Weighted Metric Verification (Independent Recompute)
All metrics use `valid_allocated_population` as the denominator (excluding unassigned population in unsnapped origin catchments). Score completeness is `100.0%` on valid allocated origins in all three areas:

| Area | PW 5m / 10m / 15m POIs | PW Acc. Score | PW Walkability (vs Unweighted) | 15m $\ge 1$ / $\ge 3$ POIs | Zero-Access Pop |
| --- | --- | ---: | ---: | ---: | ---: |
| **Nasr City** | 4.595 / 18.148 / 42.806 | 45.967 | 65.123 (53.292) | 89.84% / 84.20% | 63,393.74 (10.16%) |
| **Heliopolis** | 5.631 / 21.314 / 45.033 | 66.209 | 76.572 (74.716) | 98.25% / 95.72% | 2,204.92 (1.75%) |
| **Obour City** | 0.253 / 1.003 / 2.026 | 8.049 | 39.919 (40.800) | 73.93% / 28.60% | 13,960.11 (26.07%) |

*(Independent NumPy recomputations matched `*_equity_metrics.json` to all 3–4 reported decimal places.)*

---

## 6. Inequality Metric Verification (Independent Recompute)
- **Verified** (`geospatial/equity/inequality.py` vs. independent NumPy):
  - **Nasr City**: `Gini = 0.3287`, Standard `Theil T = 0.2234` (previous conditional `theil_positive_access_only = 0.1163`, `10.16%` zero-value pop), `Atkinson (eps=0.5) = 0.1607`, `eps=1.0 = None` (undefined at zero).
  - **Heliopolis**: `Gini = 0.1910`, Standard `Theil T = 0.0799` (previous conditional `theil_positive_access_only = 0.0622`, `1.75%` zero-value pop), `Atkinson (eps=0.5) = 0.0518`, `eps=1.0 = None`.
  - **Obour City**: `Gini = 0.5255`, Standard `Theil T = 0.5064` (previous conditional `theil_positive_access_only = 0.2043`, `26.07%` zero-value pop), `Atkinson (eps=0.5) = 0.3354`, `eps=1.0 = None`.
  - Bottom/Top 20% quantiles are weighted by cumulative population, not origin count; Lorenz curves are monotonic from `(0, 0)` to `(1, 1)`.

---

## 7. Per-Area Reliability Assessment
- **Heliopolis (`EG0128`)**: **High-Moderate Reliability** — 95.79% population assigned, 5/5 POI categories, low Gini (`0.1910`).
- **Nasr City (`EG0126`+`EG0127`)**: **Moderate Reliability** — 93.67% population assigned, 5/5 POI categories; internal east-west inequality is genuine, though eastern/southern OSM completeness is lower and Phase 3 isochrones used a 250-origin sample.
- **Obour City (`EG1413`)**: **Low Reliability for Service Deprivation Claims** — Only **19 mapped POIs** across **3/5 categories** (0 mapped schools or transit stops) inside the narrow `16.93 km²` Qism boundary (`obour_city_nuca` remains pending).
  - **Recommended Wording**: State *"26.07% of allocated 2020 WorldPop residents in Qism Al Obour (`EG1413`) have zero mapped OSM facilities within 15 minutes"* rather than claiming real-world service deprivation.

---

## 8. Critical Issues Ranked by Severity
1. **Medium (Data Coverage)**: Only one population dataset (`WorldPop 2020 Constrained`) is locally acquired; cross-source sensitivity (CAPMAS / GHS-POP) could not be evaluated.
2. **Medium (Data Coverage)**: `obour_city` (`EG1413`) has only 19 mapped POIs and excludes the wider NUCA urban extent (`obour_city_nuca` pending).
3. **Low (Methodological)**: Euclidean Voronoi allocation ignores physical barriers (highways/walls) and WorldPop 2020 lags 2026 urban growth.

---

## 9. Exact Recommended Report Corrections
- In `data/reports/phase5/obour_city_equity_report.md` and `phase5_final_report.md`, ensure any downstream Phase 6 UI/API labels for `obour_city` explicitly display `"OSM Mapped POIs Only (19 POIs, EG1413 Qism)"` alongside `Zero-Access Pop (%)` so users do not misinterpret OSM sparsity as real-world absence.

---

## 10. Integrity, Regression & Phase 6 Readiness
- **Phase 2–4 Integrity**: `75/75` SHA-256 checksums verified (`0` mismatches).
- **Test Suite**: `33 passed in 7.28s` (`test_phase2_pipeline.py`, `test_phase3_pipeline.py`, `test_phase4_pipeline.py`, `test_phase5_pipeline.py`).
- **`obour_city_nuca`**: Confirmed `pending_boundary` and skipped.
- **Ready for Phase 6 (Product Surface / API & Frontend Integration)?**: **YES** — Phase 5 outputs (`data/processed/population/`, `data/processed/equity/`, `data/reports/phase5/`) are mathematically verified, conserved, and ready to be persisted to PostGIS and exposed via FastAPI in Phase 6, provided data-quality/confidence warnings are surfaced alongside the scores.
