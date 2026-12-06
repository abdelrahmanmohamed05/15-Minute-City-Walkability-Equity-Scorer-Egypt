# Validation Report: `heliopolis`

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
- **area_sqkm**: 9.15448318651626

## 2. Pedestrian Road Network Checks
- **nodes_validation**: {'input_count': 3137, 'output_count': 3137, 'crs': 'epsg:4326', 'crs_consistent': True, 'empty_or_null_removed': 0, 'invalid_repaired': 0, 'invalid_removed': 0, 'unexpected_geom_type_removed': 0, 'non_finite_coords_removed': 0}
- **edges_validation**: {'input_count': 9100, 'output_count': 9100, 'crs': 'epsg:4326', 'crs_consistent': True, 'empty_or_null_removed': 0, 'invalid_repaired': 0, 'invalid_removed': 0, 'unexpected_geom_type_removed': 0, 'non_finite_coords_removed': 0}
- **connectivity**: {'nodes': 3137, 'edges': 9100, 'weakly_connected_components': 17, 'largest_component_nodes': 2985, 'largest_component_node_pct': 95.15, 'isolated_nodes': 0, 'dead_end_nodes': 335}
- **physical_metrics**: {'physical_segment_count': 4550, 'physical_length_km': 222.336, 'physical_density_km_per_sqkm': 24.287, 'directed_edge_count': 9100, 'directed_length_km': 444.671, 'directed_density_km_per_sqkm': 48.574, 'reciprocal_edges_collapsed': 4550}
- **custom_filter**: ["highway"]["area"!~"yes"] ["highway"!~"abandoned|bridleway|bus_guideway|construction|corridor|cycleway|elevator|escalator|motor|motorway|motorway_link|planned|platform|proposed|raceway|rest_area|services|trunk|trunk_link"] ["foot"!~"no|private"] ["access"!~"private|no"]

## 3. POI Checks
- **raw_feature_count**: 254
- **unclassified_removed**: 0
- **geometry_validation**: {'input_count': 254, 'output_count': 254, 'crs': 'EPSG:4326', 'crs_consistent': True, 'empty_or_null_removed': 0, 'invalid_repaired': 0, 'invalid_removed': 0, 'unexpected_geom_type_removed': 0, 'non_finite_coords_removed': 0}
- **duplicate_osm_id_removed**: 0
- **confirmed_same_name_duplicates_removed**: 1
- **duplicate_candidates_flagged**: 76
- **final_poi_count**: 253
- **counts_by_category**: {'parks_recreation': 114, 'healthcare': 50, 'grocery': 46, 'education': 28, 'public_transport': 15}
- **tag_completeness**: {'roads': {'road_sidewalk_any_pct': 1.41, 'road_sidewalk_explicit_no_pct': 0.79, 'road_sidewalk_missing_pct': 98.59, 'road_highway_pct': 100.0, 'road_name_pct': 60.88, 'road_foot_pct': 0.04, 'road_foot_explicit_no_pct': 0.0, 'road_footway_pct': 0.18, 'road_surface_pct': 24.62, 'road_smoothness_pct': 0.0, 'road_lit_pct': 30.9, 'road_lit_explicit_no_pct': 0.0, 'road_access_pct': 10.44, 'road_access_explicit_no_pct': 0.0, 'road_crossing_pct': 0.0, 'road_width_pct': 0.0, 'road_incline_pct': 0.0, 'road_service_pct': 0.09}, 'nodes': {'node_crossing_count': 497, 'node_crossing_pct': 15.84, 'node_highway_count': 511, 'node_highway_pct': 16.29, 'node_traffic_signals_count': 0, 'node_traffic_signals_pct': 0.0, 'node_kerb_count': 0, 'node_kerb_pct': 0.0, 'node_tactile_paving_count': 0, 'node_tactile_paving_pct': 0.0}, 'pois': {'poi_name_pct': 54.15, 'poi_name:ar_pct': 40.32, 'poi_name:en_pct': 27.67, 'poi_addr:street_pct': 18.58, 'poi_opening_hours_pct': 3.95}}

## 4. Logged Removals (1)
- `pois` | id=`node/8269531226` | reason=`confirmed_same_name_duplicate` | Merged into way/921844785 (education/school, dist=18.2m, name_kept='مدرسة نوتردام ديزابوتر', name_dropped='مدرسة نوتردام')

## 5. Warnings (1)
- Road network has 17 connected components (largest covers 95.15% of nodes).
