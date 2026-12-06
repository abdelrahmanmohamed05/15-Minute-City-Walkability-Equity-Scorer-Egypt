# Phase 4 Walkability Report: Nasr City (`nasr_city`)

- **Governorate**: Cairo
- **Data Confidence**: Moderate-High (Subject to OSM sidewalk/attribute gaps)
- **Complete Origins**: 1,045 / 1,454 (71.87%)

## 1. Composite Walkability Summary (Unweighted Origin Grid)
- **Mean Score**: 53.29
- **Median Score**: 55.15
- **Std / Min / Max**: 22.57 / 0.51 / 92.55

> **Note**: These are unweighted 250 m spatial origin-grid summaries, **not** population-weighted city scores or equity measures.

### Score Classification Distribution
- **Incomplete**: 409
- **High**: 306
- **Moderate**: 278
- **Low**: 217
- **Very High**: 142
- **Very Low**: 102

## 2. Dimension Averages (0–100)
- **accessibility**: 32.13
- **connectivity**: 90.79
- **service_diversity**: 33.55
- **network_density**: 77.87

## 3. Pedestrian Infrastructure Diagnostic (Excluded from Composite)
- **Sidewalk Observed**: 1.48% (explicit `no`: 1.17%, missing: 98.52%)
- **Surface Observed**: 1.95%
- **Lighting (`lit`) Observed**: 2.14%
- **Reason Excluded**: Observed sidewalk (1.48%) and/or surface (1.95%) coverage is below minimum threshold (50.0%). Missing tags are not imputed as negative.

## 4. Data Quality Warnings
- Pedestrian infrastructure excluded from composite score: sidewalk observed on 1.48% and surface on 1.95% of physical edges.
- Phase 3 isochrone polygons for 'nasr_city' are based on a deterministic spatial sample of 250 of 1045 valid origins.
- 19 POIs could not be snapped within max distance and were excluded from routing.
