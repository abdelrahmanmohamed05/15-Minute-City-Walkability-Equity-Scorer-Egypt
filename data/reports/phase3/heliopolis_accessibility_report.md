# Phase 3 Accessibility & Isochrone Report: Heliopolis (Misr El Gedida) (`heliopolis`)

- **Governorate**: Cairo
- **Admin Definition**: Official Egyptian ADM2 unit 'قسم مصر الجديدة' (EG0128); excludes adjacent Al-Nozha Qism

## 1. Pedestrian Network Summary
- **Nodes**: 3,137
- **Input Directed Edges**: 9,100
- **Eligible Pedestrian Edges**: 9,100
- **Excluded Edges**: 0
- **Uncertain / Conditional Edges (Preserved)**: 0
- **Weakly Connected Components**: 17 (largest: 95.15%)
- **Isolated Nodes**: 0

## 2. POI Snapping Summary
- **Total POIs**: 253
- **Successfully Snapped**: 248
- **Unsnapped (Retained)**: 5
- **Suspicious Snaps**: 13
- **Snap Distance (mean / median / max m)**: 16.23 / 10.22 / 82.01

## 3. Network Accessibility Summary
- **Walking Speed Assumption**: 4.8 km/h (modeling assumption)
- **Valid Origins**: 140 / 147
- **Origins with Zero Reachable Services (15m)**: 4
- **Average Reachable POIs (5 / 10 / 15 min)**: {'5m': 5.55, '10m': 20.72, '15m': 43.29}

| Category | Origins with >=1 Access (15m) | Median Nearest Time (min) | Mean Reachable (15m) |
| --- | ---: | ---: | ---: |
| healthcare | 92.14% | 4.24 | 9.74 |
| education | 84.29% | 6.1 | 5.26 |
| grocery | 82.86% | 4.85 | 8.52 |
| parks_recreation | 90.0% | 5.8 | 16.56 |
| public_transport | 74.29% | 7.68 | 3.2 |

- **Sensitivity (excluding 40 `duplicate_candidate` POIs)**: avg reachable (5/10/15m) = {'5m': 4.8, '10m': 18.15, '15m': 37.84}

## 4. Isochrone Summary
- **Method**: `network_edge_buffer` (edge buffer: 35.0 m)
- **Origins Processed**: 140 / 140 (sampled=False)
- **Polygons Generated**: 420
- **Invalid Geometries Repaired**: 0
- **Disconnected MultiPolygons**: 0
- **Generation Failures**: 0

| Threshold | Polygon Count | Mean Area (km²) | Median Area (km²) | Max Area (km²) |
| --- | ---: | ---: | ---: | ---: |
| 5m | 140 | 0.2065 | 0.2034 | 0.3709 |
| 10m | 140 | 0.6836 | 0.7096 | 1.3343 |
| 15m | 140 | 1.3705 | 1.3931 | 2.5756 |

## 5. Limitations & Caveats
- **OSM Coverage**: Mapping completeness varies by district (e.g., Obour City `EG1413` has only 19 mapped POIs and 0 mapped schools/transit stops). Absence in OSM does not prove real-world absence.
- **Sidewalk & Surface Tags**: Over 98.5% of edges lack `sidewalk*` tags; missing tags are never treated as `sidewalk=no` or penalized.
- **Travel-Speed Assumption**: Baseline 4.8 km/h (80 m/min) is a modeling assumption, not a measured Egyptian pedestrian walking speed; heat, crossings, and sidewalk quality are not penalized.
- **Origin & Isochrone Approximation**: 250 m grid centroids snapped to the network represent spatial samples, and edge-buffered network isochrones (`35 m` corridor) approximate street-frontage reachability rather than parcel-level door-to-door access.
- **Barrier-Free Access Not Guaranteed**: Euclidean POI snapping up to `100 m` does not detect physical barriers (fences, compound walls, highways, canals) and does not guarantee unobstructed pedestrian access to every snapped facility.
- **Population & Equity**: No population weighting, composite walkability score, or equity comparison is computed in Phase 3.
