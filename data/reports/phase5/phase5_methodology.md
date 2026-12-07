# Phase 5 Methodology: Spatial Equity Analysis

## 1. Population Source Selection & Limitations
- **Primary Dataset**: WorldPop 2020 Constrained UN-Adjusted (`egy_ppp_2020_UNadj_constrained.tif`, `CC BY 4.0`, ~100 m resolution, `EPSG:4326`, units = `people per pixel`).
- **Rationale**: Constrained BSGM masking restricts disaggregation to built settlements rather than smearing population onto uninhabited desert/military land.
- **Limitations**: Values are modeled 2020 estimates, not 2026 official CAPMAS census counts; post-2020 urban growth in Obour City and eastern Nasr City is not reflected.

## 2. Population Validation & Partial-Cell Clipping
- `validate_and_clip_population` verifies CRS, resolution, `nodata` (`-99999.0`), non-negativity, and `units="counts"`.
- Partially intersecting boundary cells are clipped in `EPSG:32636` and weighted by exact area fraction (`intersection_area / full_cell_area`).

## 3. Population Allocation Methodology
- **Primary (`voronoi_area_weighted`)**: Voronoi polygons are constructed from **all** Phase 3 origin grid points (valid + unsnapped) and clipped to the verified study boundary in `EPSG:32636`. Valid ~100 m population cells are intersected with Voronoi catchments using area-weighted shares. Population in unsnapped origin catchments is preserved as `unassigned_population` (never forced onto distant valid origins).
- **Sensitivity (`nearest_valid_origin_300m`)**: Alternative centroid-to-nearest-valid-origin assignment within `300 m`.
- **Conservation**: $\text{Pop}_{\text{valid}} + \text{Pop}_{\text{unassigned}} \approx \text{Pop}_{\text{boundary}}$ within `< 0.5%` tolerance.

## 4. Population-Weighted Accessibility & Coverage
- **Population-Weighted Mean**: $A_w = \frac{\sum_i P_i A_i}{\sum_i P_i}$ over valid allocated origins.
- **Population Coverage**: Share of valid population with $\ge 1$ reachable POI and $\ge 3$ reachable POIs at `5`, `10`, and `15` minutes.
- **Walkability Comparison**: Reports both population-weighted mean and unweighted origin mean on complete Phase 4 scores, explicitly reporting excluded incomplete-score population.

## 5. Spatial Inequality Metrics
- **Gini Coefficient**: Population-weighted Gini in $[0, 1]$ computed from the sorted Lorenz curve of Phase 4 Accessibility Score (and 15m reachable POIs); zero values are included.
- **Lorenz Curve**: Monotonic sorted `(cum_pop_share, cum_access_share)` exported as `{area}_lorenz_curve.csv`.
- **Theil T Index**: Standard population-weighted Theil T across all valid observations (including zero-access population in total population $W = \sum_i w_i$ and mean $\mu = \frac{\sum_i w_i v_i}{W}$, with $0 \cdot \ln(0) = 0$):
  $$T = \sum_{i: v_i > 0} \frac{w_i}{W} \frac{v_i}{\mu} \ln\left(\frac{v_i}{\mu}\right)$$
  The zero-access population share (`zero_value_pop_pct`) is reported separately. *(Note: `theil_positive_access_only` is also exposed as a conditional diagnostic; previously published Theil values in pre-correction equity JSONs were conditional positive-access values and must not be presented as standard population-wide Theil T.)*
- **Atkinson Index**: Evaluated at $\epsilon = 0.5$ (and $\epsilon = 1.0$ where no zero values exist; returns `None` if undefined at zero).
- **Quantile Gap**: Bottom 20% vs. Top 20% population-weighted mean and ratio.

## 6. Underserved Population, Uncertainty & Causality
- Multiple configurable scenarios (`zero_access_15m`, `below_minimum_service_target`, `low_accessibility_score`, `low_walkability_and_poor_access`).
- Results reflect OSM mapping completeness (especially Obour City `EG1413` with 19 POIs) and 2020 modeled WorldPop counts; all comparisons are descriptive, not causal.

## 7. Reproduction
```powershell
geospatial\.venv\Scripts\python.exe scripts\run_phase5_pipeline.py --area all
geospatial\.venv\Scripts\python.exe -m pytest tests\test_phase2_pipeline.py tests\test_phase3_pipeline.py tests\test_phase4_pipeline.py tests\test_phase5_pipeline.py -v
```
