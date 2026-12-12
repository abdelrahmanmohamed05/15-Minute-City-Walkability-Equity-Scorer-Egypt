# Validation Report: `obour_city`

## 1. Boundary Checks
- **input_count**: 1
- **output_count**: 1
- **crs**: EPSG:4326
- **crs_consistent**: True
- **empty_or_null_removed**: 0
- **invalid_repaired**: 0
- **invalid_removed**: 0
- **unexpected_geom_type_removed**: 0
- **non_finite_coords_removed**: 0
- **area_sqkm**: 16.92994861367418

## 2. Pedestrian Road Network Checks
- **nodes_validation**: {'input_count': 3694, 'output_count': 3694, 'crs': 'epsg:4326', 'crs_consistent': True, 'empty_or_null_removed': 0, 'invalid_repaired': 0, 'invalid_removed': 0, 'unexpected_geom_type_removed': 0, 'non_finite_coords_removed': 0}
- **edges_validation**: {'input_count': 11270, 'output_count': 11270, 'crs': 'epsg:4326', 'crs_consistent': True, 'empty_or_null_removed': 0, 'invalid_repaired': 0, 'invalid_removed': 0, 'unexpected_geom_type_removed': 0, 'non_finite_coords_removed': 0}
- **connectivity**: {'nodes': 3694, 'edges': 11270, 'weakly_connected_components': 24, 'largest_component_nodes': 3456, 'largest_component_node_pct': 93.56, 'isolated_nodes': 0, 'dead_end_nodes': 226}
- **physical_metrics**: {'physical_segment_count': 5635, 'physical_length_km': 337.359, 'physical_density_km_per_sqkm': 19.927, 'directed_edge_count': 11270, 'directed_length_km': 674.718, 'directed_density_km_per_sqkm': 39.854, 'reciprocal_edges_collapsed': 5635}
- **custom_filter**: ["highway"]["area"!~"yes"] ["highway"!~"abandoned|bridleway|bus_guideway|construction|corridor|cycleway|elevator|escalator|motor|motorway|motorway_link|planned|platform|proposed|raceway|rest_area|services|trunk|trunk_link"] ["foot"!~"no|private"] ["access"!~"private|no"]

## 3. POI Checks
- **raw_feature_count**: 23
- **unclassified_removed**: 0
- **geometry_validation**: {'input_count': 23, 'output_count': 23, 'crs': 'EPSG:4326', 'crs_consistent': True, 'empty_or_null_removed': 0, 'invalid_repaired': 0, 'invalid_removed': 0, 'unexpected_geom_type_removed': 0, 'non_finite_coords_removed': 0}
- **duplicate_osm_id_removed**: 0
- **confirmed_same_name_duplicates_removed**: 0
- **duplicate_candidates_flagged**: 0
- **final_poi_count**: 23
- **counts_by_category**: {'grocery': 16, 'education': 4, 'parks_recreation': 2, 'healthcare': 1}
- **tag_completeness**: {'roads': {'road_sidewalk_any_pct': 0.0, 'road_sidewalk_explicit_no_pct': 0.0, 'road_sidewalk_missing_pct': 100.0, 'road_highway_pct': 100.0, 'road_name_pct': 56.45, 'road_foot_pct': 0.0, 'road_footway_pct': 0.0, 'road_surface_pct': 0.0, 'road_smoothness_pct': 0.0, 'road_lit_pct': 0.0, 'road_access_pct': 1.31, 'road_access_explicit_no_pct': 0.0, 'road_crossing_pct': 0.0, 'road_width_pct': 0.0, 'road_incline_pct': 0.0, 'road_service_pct': 0.23}, 'nodes': {'node_crossing_count': 0, 'node_crossing_pct': 0.0, 'node_highway_count': 5, 'node_highway_pct': 0.14, 'node_traffic_signals_count': 0, 'node_traffic_signals_pct': 0.0, 'node_kerb_count': 0, 'node_kerb_pct': 0.0, 'node_tactile_paving_count': 0, 'node_tactile_paving_pct': 0.0}, 'pois': {'poi_name_pct': 100.0, 'poi_name:ar_pct': 43.48, 'poi_name:en_pct': 34.78, 'poi_addr:street_pct': 21.74, 'poi_opening_hours_pct': 17.39}}

## 4. Logged Removals (0)
- None.

## 5. Warnings (1)
- Road network has 24 connected components (largest covers 93.56% of nodes).
