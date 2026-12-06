# Phase 4 Methodology: Walkability Scoring

## 1. Purpose of Walkability Scoring
Phase 4 transforms Phase 3 network-based accessibility outputs and pedestrian street graphs into transparent, reproducible, origin-level and area-level **Walkability Scores** on a standardized `0–100` scale across `nasr_city`, `heliopolis`, and `obour_city` (`obour_city_nuca` remains `pending_boundary`).

## 2. Distinction Between Walkability and Spatial Equity
- **Walkability Score (Phase 4)** measures built-environment and service-access conditions at spatial grid origins (`250 m` grid snapped to pedestrian nodes).
- **Spatial Equity (Phase 5, not implemented here)** joins walkability scores to population counts and demographic groups. Unweighted origin averages in Phase 4 are **not** population-weighted city scores and do **not** measure population equity.

## 3. Core Dimensions & Mathematical Formulas

### Dimension 1 — Accessibility (`A`, Baseline Weight: 40%)
Uses cumulative reachable POI counts from Phase 3 (`reachable_{cat}_{5m,10m,15m}`) across the 5 categories (`healthcare`, `education`, `grocery`, `parks_recreation`, `public_transport`), with time-band weights `w_5 = 0.20`, `w_10 = 0.30`, `w_15 = 0.50` and equal category weights `w_c = 0.20`.
- Category targets: `healthcare = 2`, `education = 2`, `grocery = 3`, `parks_recreation = 2`, `public_transport = 3`.
- For each category $c$ and time band $t \in \{5, 10, 15\}$:
  $$\text{cat\_score}(c, t) = \min\left(\frac{\text{reachable}(c, t)}{\text{target}(c)}, 1.0\right) \times 100$$
- Time-band score: $\text{band\_score}(t) = \sum_c w_c \cdot \text{cat\_score}(c, t)$
- Accessibility Dimension: $A = \sum_t w_t \cdot \text{band\_score}(t)$
- Note: Because Phase 3 counts are cumulative, $A$ is a weighted average of attainment across time bands—never a sum of cumulative counts as independent facilities.

### Dimension 2 — Street Connectivity (`C`, Baseline Weight: 20%)
Computed on the undirected physical street network (`ox.convert.to_undirected(ped_graph)`, excluding virtual POI nodes) in `EPSG:32636` within a `500 m` local Euclidean buffer ($\text{area} = \pi \cdot 0.5^2 \approx 0.7854\text{ km}^2$) around each valid origin:
1. **Physical Intersection Density** ($\text{deg}_{\text{undir}} \ge 3$ per $\text{km}^2$): capped-ratio normalized to `120 / km²` (weight `0.50`).
2. **Three-Way-or-Higher Proportion** ($\text{\% of real nodes with deg}_{\text{undir}} \ge 3$): capped-ratio normalized to `85%` (weight `0.30`).
3. **Non-Dead-End Proportion** ($\text{\% of real nodes with deg}_{\text{undir}} \ne 1$): capped-ratio normalized to `90%` (weight `0.20`).
$$C = 0.50 \cdot \text{norm}(\text{int\_density}) + 0.30 \cdot \text{norm}(\text{three\_way\_pct}) + 0.20 \cdot \text{norm}(\text{non\_dead\_end\_pct})$$

### Dimension 3 — Service Diversity (`D`, Baseline Weight: 20%)
Normalized Shannon Diversity Index over the $K = 5$ eligible POI categories reachable within `15 minutes`:
$$H = -\sum_{i: p_i > 0} p_i \ln(p_i), \qquad D = \frac{H}{\ln(K)} \times 100$$
where $p_i = \text{count}_i / \sum_j \text{count}_j$. If total reachable POIs within `15 min` is `0`, $D = 0.0$.

### Dimension 4 — Network Density (`N`, Baseline Weight: 20%)
Physical pedestrian network length density ($\text{km}/\text{km}^2$) on the undirected physical street network clipped to the `500 m` local buffer ($\text{area} \approx 0.7854\text{ km}^2$) in `EPSG:32636`, capped-ratio normalized against `25.0 km/km²`:
$$N = \min\left(\frac{\text{local\_physical\_length\_km} / 0.785398}{25.0}, 1.0\right) \times 100$$

### Pedestrian Infrastructure Diagnostic (Excluded from Composite)
More than `98.5%` of OSM edges lack `sidewalk*` tags. Missing tags are never treated as `sidewalk=no` or penalized. The diagnostic module reports observed vs. negative vs. missing tag percentages separately and remains excluded from the composite score until observed coverage meets the `50.0%` threshold.

## 4. Normalization & Composite Score
- **Reference-Threshold Capped Ratio**: All indicators use fixed, cross-city reference thresholds in `geospatial/config/walkability.yaml` (never city-specific min-max normalization).
- **Composite Score**:
  $$W = 0.40 A + 0.20 C + 0.20 D + 0.20 N$$
- **Classifications**: `Very Low` (`0–19.99`), `Low` (`20–39.99`), `Moderate` (`40–59.99`), `High` (`60–79.99`), `Very High` (`80–100`).
- **Missing-Data Policy (`conservative_incomplete`)**: If any of `{A, C, D, N}` is missing/NaN (e.g., `unsnapped_beyond_max_distance` origins), `composite_score` is `NaN`, `classification` is `"Incomplete"`, and `missing_dimensions` records which dimensions were unavailable. Weights are never silently redistributed and missing dimensions are never imputed as `0`.

## 5. Data Quality, Confidence & Sensitivity Analysis
- Data quality/confidence (`{area}_data_quality.json`) is reported **separately** from the walkability score: category coverage, snapped POI share, valid origin share, score completeness, sidewalk/surface tag coverage, and explicit warnings (e.g., Obour City's `19` mapped POIs; Nasr City's `250`-origin Phase 3 isochrone sample).
- Sensitivity analysis evaluates 6 weight scenarios (`baseline`, `equal_weights`, `accessibility_heavy`, `connectivity_heavy`, `diversity_heavy`, `network_density_heavy`) using Spearman rank correlation ($\rho$) against the baseline at the origin level.

## 6. Limitations
- Does not measure pedestrian safety, sidewalk quality, accessibility for disabled pedestrians, or population equity.
- Unweighted `250 m` origin grid averages do not reflect population density.
- OSM POI sparsity (especially `obour_city` `EG1413` with 19 POIs) lowers $A$ and $D$ without proving real-world absence.

## 7. Reproduction
```powershell
geospatial\.venv\Scripts\python.exe scripts\run_phase4_pipeline.py --area all
geospatial\.venv\Scripts\python.exe -m pytest tests\test_phase2_pipeline.py tests\test_phase3_pipeline.py tests\test_phase4_pipeline.py -v
```
