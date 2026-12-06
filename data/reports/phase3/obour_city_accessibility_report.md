# Phase 3 Accessibility & Isochrone Report: Obour City (`obour_city`)

- **Governorate**: Qalyubia
- **Admin Definition**: Official Egyptian ADM2 unit 'قسم العبور' (EG1413, 16.93 km2); represents the core administrative Qism, narrower than the full NUCA master-plan extent.

## 1. Pedestrian Network Summary
- **Nodes**: 3,694
- **Input Directed Edges**: 11,270
- **Eligible Pedestrian Edges**: 11,270
- **Excluded Edges**: 0
- **Uncertain / Conditional Edges (Preserved)**: 0
- **Weakly Connected Components**: 24 (largest: 93.56%)
- **Isolated Nodes**: 0

## 2. POI Snapping Summary
- **Total POIs**: 19
- **Successfully Snapped**: 19
- **Unsnapped (Retained)**: 0
- **Suspicious Snaps**: 1
- **Snap Distance (mean / median / max m)**: 16.33 / 11.2 / 64.31

## 3. Network Accessibility Summary
- **Walking Speed Assumption**: 4.8 km/h (modeling assumption)
- **Valid Origins**: 217 / 279
- **Origins with Zero Reachable Services (15m)**: 53
- **Average Reachable POIs (5 / 10 / 15 min)**: {'5m': 0.27, '10m': 0.99, '15m': 2.04}

| Category | Origins with >=1 Access (15m) | Median Nearest Time (min) | Mean Reachable (15m) |
| --- | ---: | ---: | ---: |
| healthcare | 15.21% | 10.63 | 0.15 |
| education | 0.0% | None | 0.0 |
| grocery | 64.52% | 9.16 | 1.65 |
| parks_recreation | 23.96% | 10.72 | 0.24 |
| public_transport | 0.0% | None | 0.0 |

- **Sensitivity (excluding 0 `duplicate_candidate` POIs)**: avg reachable (5/10/15m) = {'5m': 0.27, '10m': 0.99, '15m': 2.04}

## 4. Isochrone Summary
- **Method**: `network_edge_buffer` (edge buffer: 35.0 m)
- **Origins Processed**: 217 / 217 (sampled=False)
- **Polygons Generated**: 651
- **Invalid Geometries Repaired**: 0
- **Disconnected MultiPolygons**: 0
- **Generation Failures**: 0

| Threshold | Polygon Count | Mean Area (km²) | Median Area (km²) | Max Area (km²) |
| --- | ---: | ---: | ---: | ---: |
| 5m | 217 | 0.1946 | 0.1966 | 0.3496 |
| 10m | 217 | 0.6264 | 0.6059 | 1.2501 |
| 15m | 217 | 1.2283 | 1.2181 | 2.4571 |

## 5. Limitations & Caveats
- **OSM Coverage**: Mapping completeness varies by district (e.g., Obour City `EG1413` has only 19 mapped POIs and 0 mapped schools/transit stops). Absence in OSM does not prove real-world absence.
- **Sidewalk & Surface Tags**: Over 98.5% of edges lack `sidewalk*` tags; missing tags are never treated as `sidewalk=no` or penalized.
- **Travel-Speed Assumption**: Baseline 4.8 km/h (80 m/min) is a modeling assumption, not a measured Egyptian pedestrian walking speed; heat, crossings, and sidewalk quality are not penalized.
- **Origin & Isochrone Approximation**: 250 m grid centroids snapped to the network represent spatial samples, and edge-buffered network isochrones (`35 m` corridor) approximate street-frontage reachability rather than parcel-level door-to-door access.
- **Barrier-Free Access Not Guaranteed**: Euclidean POI snapping up to `100 m` does not detect physical barriers (fences, compound walls, highways, canals) and does not guarantee unobstructed pedestrian access to every snapped facility.
- **Population & Equity**: No population weighting, composite walkability score, or equity comparison is computed in Phase 3.
