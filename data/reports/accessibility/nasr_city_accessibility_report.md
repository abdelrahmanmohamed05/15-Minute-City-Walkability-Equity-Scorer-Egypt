# Phase 3 Accessibility & Isochrone Report: Nasr City (`nasr_city`)

- **Governorate**: Cairo
- **Admin Definition**: Union of official Egyptian ADM2 units 'قسم أول مدينة نصر' (EG0126) and 'قسم ثان مدينة نصر' (EG0127)

## 1. Pedestrian Network Summary
- **Nodes**: 23,413
- **Input Directed Edges**: 64,946
- **Eligible Pedestrian Edges**: 64,946
- **Excluded Edges**: 0
- **Uncertain / Conditional Edges (Preserved)**: 0
- **Weakly Connected Components**: 162 (largest: 87.34%)
- **Isolated Nodes**: 0

## 2. POI Snapping Summary
- **Total POIs**: 1,785
- **Successfully Snapped**: 1,766
- **Unsnapped (Retained)**: 19
- **Suspicious Snaps**: 84
- **Snap Distance (mean / median / max m)**: 15.56 / 9.91 / 99.21

## 3. Network Accessibility Summary
- **Walking Speed Assumption**: 4.8 km/h (modeling assumption)
- **Valid Origins**: 1,045 / 1,454
- **Origins with Zero Reachable Services (15m)**: 232
- **Average Reachable POIs (5 / 10 / 15 min)**: {'5m': 4.24, '10m': 16.46, '15m': 37.14}

| Category | Origins with >=1 Access (15m) | Median Nearest Time (min) | Mean Reachable (15m) |
| --- | ---: | ---: | ---: |
| healthcare | 43.06% | 7.61 | 1.92 |
| education | 41.15% | 7.25 | 1.57 |
| grocery | 56.46% | 6.59 | 5.15 |
| parks_recreation | 70.53% | 5.53 | 27.35 |
| public_transport | 35.79% | 9.33 | 1.15 |

- **Sensitivity (excluding 615 `duplicate_candidate` POIs)**: avg reachable (5/10/15m) = {'5m': 2.97, '10m': 11.37, '15m': 25.76}

## 4. Isochrone Summary
- **Method**: `network_edge_buffer` (edge buffer: 35.0 m)
- **Origins Processed**: 250 / 1045 (sampled=True)
- **Polygons Generated**: 750
- **Invalid Geometries Repaired**: 0
- **Disconnected MultiPolygons**: 0
- **Generation Failures**: 0

| Threshold | Polygon Count | Mean Area (km²) | Median Area (km²) | Max Area (km²) |
| --- | ---: | ---: | ---: | ---: |
| 5m | 250 | 0.1723 | 0.168 | 0.3705 |
| 10m | 250 | 0.5578 | 0.5599 | 1.2573 |
| 15m | 250 | 1.147 | 1.1114 | 2.6185 |

## 5. Limitations & Caveats
- **OSM Coverage**: Mapping completeness varies by district (e.g., Obour City `EG1413` has only 19 mapped POIs and 0 mapped schools/transit stops). Absence in OSM does not prove real-world absence.
- **Sidewalk & Surface Tags**: Over 98.5% of edges lack `sidewalk*` tags; missing tags are never treated as `sidewalk=no` or penalized.
- **Travel-Speed Assumption**: Baseline 4.8 km/h (80 m/min) is a modeling assumption, not a measured Egyptian pedestrian walking speed; heat, crossings, and sidewalk quality are not penalized.
- **Origin & Isochrone Approximation**: 250 m grid centroids snapped to the network represent spatial samples, and edge-buffered network isochrones (`35 m` corridor) approximate street-frontage reachability rather than parcel-level door-to-door access.
- **Barrier-Free Access Not Guaranteed**: Euclidean POI snapping up to `100 m` does not detect physical barriers (fences, compound walls, highways, canals) and does not guarantee unobstructed pedestrian access to every snapped facility.
- **Population & Equity**: No population weighting, composite walkability score, or equity comparison is computed in Phase 3.
