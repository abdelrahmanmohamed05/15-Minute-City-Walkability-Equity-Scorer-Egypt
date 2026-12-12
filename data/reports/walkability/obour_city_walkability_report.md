# Phase 4 Walkability Report: Obour City (`obour_city`)

- **Governorate**: Qalyubia
- **Data Confidence**: Low (Sparse OSM POIs)
- **Complete Origins**: 217 / 279 (77.78%)

## 1. Composite Walkability Summary (Unweighted Origin Grid)
- **Mean Score**: 44.25
- **Median Score**: 40.78
- **Std / Min / Max**: 13.01 / 10.33 / 69.44

> **Note**: These are unweighted 250 m spatial origin-grid summaries, **not** population-weighted city scores or equity measures.

### Score Classification Distribution
- **Low**: 92
- **Moderate**: 87
- **Incomplete**: 62
- **High**: 33
- **Very Low**: 5

## 2. Dimension Averages (0–100)
- **accessibility**: 12.21
- **connectivity**: 96.56
- **service_diversity**: 19.17
- **network_density**: 81.09

## 3. Pedestrian Infrastructure Diagnostic (Excluded from Composite)
- **Sidewalk Observed**: 0.0% (explicit `no`: 0.0%, missing: 100.0%)
- **Surface Observed**: 0.0%
- **Lighting (`lit`) Observed**: 0.0%
- **Reason Excluded**: Observed sidewalk (0.0%) and/or surface (0.0%) coverage is below minimum threshold (50.0%). Missing tags are not imputed as negative.

## 4. Data Quality Warnings
- Low OSM POI coverage in 'obour_city': 23 mapped POIs across 4/5 categories. Accessibility and Service Diversity scores may under-represent real-world facilities.
- Pedestrian infrastructure excluded from composite score: sidewalk observed on 0.0% and surface on 0.0% of physical edges.
