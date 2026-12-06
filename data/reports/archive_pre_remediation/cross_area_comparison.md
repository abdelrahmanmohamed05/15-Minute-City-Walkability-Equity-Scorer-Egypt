# Cross-Area Preliminary Comparison Report

## Methodological Guardrails
- **Denominator for all density metrics**: Total verified administrative area in km² (`EPSG:32636`).
- **Raw counts vs. normalized indicators**: Raw POI counts reflect district size and OSM mapping completeness; they do **not** directly measure service quality or accessibility.
- **Scope**: This report covers Phase 2 data exploration only. No 15-minute accessibility, isochrone, or walkability scores are computed here.

## 1. Summary Metrics

| Study Area | Area (km²) | Road Length (km) | Road Density (km/km²) | Total POIs (Raw) | POI Density (POIs/km²) | Sidewalk Tag (%) | Missing POI Name (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Nasr City | 91.00 | 3175.51 | 34.90 | 1,243 | 13.66 | 0.0% | 68.6% |
| Heliopolis (Misr El Gedida) | 9.15 | 444.67 | 48.57 | 218 | 23.81 | 0.0% | 37.2% |
| Obour City | 16.93 | 674.72 | 39.85 | 19 | 1.12 | 0.0% | 0.0% |

## 2. POI Counts by Category (Raw vs. Density per km²)

| Study Area | Healthcare (raw / per km²) | Education (raw / per km²) | Grocery (raw / per km²) | Parks & Rec (raw / per km²) | Public Transport (raw / per km²) |
| --- | --- | --- | --- | --- | --- |
| Nasr City | 78 (0.86) | 64 (0.70) | 208 (2.29) | 846 (9.30) | 47 (0.52) |
| Heliopolis (Misr El Gedida) | 50 (5.46) | 26 (2.84) | 46 (5.02) | 82 (8.96) | 14 (1.53) |
| Obour City | 1 (0.06) | 0 (0.00) | 16 (0.95) | 2 (0.12) | 0 (0.00) |

## 3. Visualizations
- Comparison Chart: `data/reports/figures/cross_area_comparison.png`
- CSV Table: `data/reports/cross_area_comparison.csv`
