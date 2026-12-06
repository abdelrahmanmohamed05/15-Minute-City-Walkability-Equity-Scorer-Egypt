# POI Network Snapping Report: `nasr_city`

- **Total POIs**: 1,785
- **Successfully Snapped POIs**: 1,766
- **Unsnapped POIs (retained)**: 19
- **Suspicious Snaps (>60.0m)**: 84
- **Virtual Edge-Split Nodes Created**: 1,434 (across 1,116 original edges)
- **Mean / Median / Max Snap Distance (m)**: 15.56 / 9.91 / 99.21

> **Limitation**: Euclidean snapping up to max_snap_distance_m does not check for physical barriers (fences, walls, highways, canals) and does not guarantee unobstructed pedestrian access.

## Snapping Statistics by Category

| Category | Total | Snapped | Unsnapped | Suspicious | Mean (m) | Median (m) | Max (m) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| education | 65 | 65 | 0 | 9 | 33.3 | 30.36 | 92.68 |
| grocery | 208 | 205 | 3 | 4 | 9.12 | 7.18 | 66.9 |
| healthcare | 79 | 79 | 0 | 1 | 17.69 | 15.6 | 72.07 |
| parks_recreation | 1383 | 1367 | 16 | 70 | 15.81 | 9.9 | 99.21 |
| public_transport | 50 | 50 | 0 | 0 | 8.76 | 6.17 | 48.19 |
