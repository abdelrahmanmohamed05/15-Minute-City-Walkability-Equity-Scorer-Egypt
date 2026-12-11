# Phase 3 Methodology: Pedestrian Network Preparation & Accessibility Analysis

## 1. Pedestrian Network Preparation & Access Classification
- **Input**: Directed OSMnx `MultiDiGraph` from Phase 2 (`data/processed/roads/{area}_walk.graphml`), preserved untouched.
- **Configurable Access Rules** (`geospatial/config/accessibility.yaml`, `geospatial/network_analysis/pedestrian_filter.py`):
  - Multi-value OSM tags (`;`, `|`, `,`) are parsed into normalized token sets.
  - Explicit `foot=no` / `foot=private` excludes edges from pedestrian routing.
  - Motor-only highways (`motorway`, `trunk`, `raceway`, `bus_guideway`) are excluded unless an explicit `foot=yes/designated/permissive` override is present.
  - Explicit `access=no/private` excludes edges unless overridden by `foot=yes/designated/permissive`.
  - `highway=steps` is classified separately (`ped_is_steps=True`) and included in the baseline scenario (`include_steps_in_default: true`) so future scenarios can toggle stair-free routing.
  - Ambiguous/conditional tags (`foot:conditional`, `access:conditional`, unrecognized highway values) are **preserved** with `ped_is_uncertain=True`.
  - **Missing != Negative**: Missing `sidewalk` or `surface` tags are never treated as `sidewalk=no` or penalized.
- **Validation**: `network_validator.py` reports weakly and strongly connected components (without requiring strong connectivity), isolated nodes, geometry/length checks, boundary coverage, and missing attribute percentages (`data/reports/accessibility/{area}_network_validation.{json,md}`).

## 2. Network Weighting
- **Speed Scenarios** (`accessibility.yaml`):
  - Baseline: `4.8 km/h` (`80.0 m/min`)
  - Slow alternative: `3.0 km/h` (`50.0 m/min`)
  - Fast alternative: `5.5 km/h` (`91.67 m/min`)
- **Edge Weight Formula**:
  $$\text{travel\_time\_min} = \frac{\text{length\_m}}{\text{walking\_speed\_m\_per\_min}}$$
  where `length_m` is taken from validated edge lengths or projected `EPSG:32636` geometry. These speeds are modeling assumptions, not measured Egyptian pedestrian speeds.

## 3. POI Network Snapping
- **Metric CRS**: `EPSG:32636` (`geospatial/accessibility/poi_snapping.py`).
- **Node vs. Edge Snapping & Multi-POI Segment Registry**:
  - Candidate targets and distances are evaluated **before** any graph mutation; POIs exceeding `max_snap_distance_m` (`100 m`) or with invalid geometries are **retained** as unsnapped (`unsnapped_beyond_max_distance` or `failed_invalid_geometry`) without creating virtual nodes or splitting edges.
  - POIs within `node_snap_tolerance_m` (`5 m`) of a node snap directly to that node.
  - Otherwise, if closer to an edge interior (`> 1 m` closer than nearest node), the POI is registered against the canonical original edge `(u, v, k)` at its projected fraction (`[0.02, 0.98]`). Multiple POIs targeting the same original edge (or its reciprocal) are sorted by fraction and split cleanly into `m + 1` consecutive segments with negative-integer virtual nodes (`-1000001`, ...), preserving directionality, parallel edges, reciprocal edges, total `length_m`, and total `travel_time_min` (order-independent; POIs within `0.5 m` along the same edge share a virtual node to avoid zero-length edges).
  - Snaps beyond `suspicious_snap_distance_m` (`60 m`) are flagged (`is_suspicious_snap=True`).
  - **Barrier Limitation**: Euclidean snapping up to `100 m` does not check for physical barriers (fences, compound walls, highways, canals) and therefore does **not** guarantee unobstructed pedestrian access.

## 4. Origin Generation
- **Default Method** (`geospatial/accessibility/origin_generation.py`): Regular `250 m` grid in `EPSG:32636`, clipped strictly to the verified administrative boundary and snapped to real (non-virtual) pedestrian nodes within `150 m`.
- **Deduplication**: When multiple grid points snap to the same node, the closest grid point is retained (`deduplicate_same_node: true`), yielding unique network origin nodes with deterministic `origin_id`s.
- **Alternative Method**: `network_nodes` mode is supported for node-level testing.

## 5. Shortest-Path Methodology & Accessibility Metrics
- **Algorithm**: NetworkX `single_source_dijkstra_path_length` on the directed, parallel-edge-preserving `MultiDiGraph` (`{area}_pedestrian_snapped.graphml`) with `weight="travel_time_min"` and `cutoff=15.0` min, processed in configurable batches (`batch_size=200`).
- **Metrics** (`5`, `10`, `15` minutes):
  - Total reachable POIs and counts per category (`healthcare`, `education`, `grocery`, `parks_recreation`, `public_transport`).
  - Nearest reachable facility travel time (`min`) and network distance (`m`).
  - Preserved `duplicate_candidate` POIs are included in primary counts, with a sensitivity comparison excluding candidates reported in `{area}_accessibility_summary.json`.

## 6. Isochrone Generation
- **Method** (`geospatial/isochrones/isochrones.py`): Network-derived edge-corridor polygons (`network_edge_buffer`), **not** circular buffers around origins.
- For each threshold (`5, 10, 15` min), reachable edges and interpolated partial edges (where `t_u <= T < t_v`) are buffered by `35.0 m` in `EPSG:32636` and unioned, preserving holes and disconnected reachable components, then exported in `EPSG:4326`.
- For areas exceeding `250` valid origins (`nasr_city`), a deterministic spatial stride sample of `250` origins is used and explicitly documented in `{area}_isochrone_summary.json`.

## 7. CRS Handling
- All distance, area, grid, snapping, and buffer operations run in `EPSG:32636` (WGS 84 / UTM zone 36N).
- All persisted vector datasets (`GPKG`, `GeoJSON`) are exported in `EPSG:4326`.

## 8. Reproduction Commands
```powershell
geospatial\.venv\Scripts\python.exe scripts\run_accessibility.py --step all --area all
geospatial\.venv\Scripts\python.exe -m pytest tests\test_accessibility.py -v
```
