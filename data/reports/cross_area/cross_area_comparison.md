# Cross-Area Preliminary Comparison Report

## Methodological Guardrails
- **Denominator for all density metrics**: Total verified administrative area in km² (`EPSG:32636`).
- **Raw counts vs. normalized indicators**: Raw POI counts reflect district size and OSM mapping completeness; they do **not** directly measure service quality or accessibility.
- **Scope**: This report covers Phase 2 data exploration only. No 15-minute accessibility, isochrone, or walkability scores are computed here.

## 1. Summary Metrics

| Study Area | Area (km²) | Physical Length (km) | Physical Density (km/km²) | Directed Length (km, diag.) | Total POIs | POI Density (/km²) | Sidewalk (%) | Surface (%) | Lit (%) | Missing POI Name (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Nasr City | 91.00 | 1589.76 | 17.47 | 3179.52 | 1,785 | 19.62 | 1.5% | 1.9% | 2.1% | 78.2% |
| Heliopolis (Misr El Gedida) | 9.15 | 222.34 | 24.29 | 444.67 | 253 | 27.64 | 1.4% | 24.6% | 30.9% | 45.9% |
| Obour City | 16.93 | 337.36 | 19.93 | 674.72 | 19 | 1.12 | 0.0% | 0.0% | 0.0% | 0.0% |

## 2. POI Counts by Category (Raw vs. Density per km²)

| Study Area | Healthcare (raw / per km²) | Education (raw / per km²) | Grocery (raw / per km²) | Parks & Rec (raw / per km²) | Public Transport (raw / per km²) |
| --- | --- | --- | --- | --- | --- |
| Nasr City | 79 (0.87) | 65 (0.71) | 208 (2.29) | 1383 (15.20) | 50 (0.55) |
| Heliopolis (Misr El Gedida) | 50 (5.46) | 28 (3.06) | 46 (5.02) | 114 (12.45) | 15 (1.64) |
| Obour City | 1 (0.06) | 0 (0.00) | 16 (0.95) | 2 (0.12) | 0 (0.00) |

## 3. Visualizations
- Comparison Chart: `data/reports/figures/cross_area_comparison.png`
- CSV Table: `data/reports/cross_area/cross_area_comparison.csv`
