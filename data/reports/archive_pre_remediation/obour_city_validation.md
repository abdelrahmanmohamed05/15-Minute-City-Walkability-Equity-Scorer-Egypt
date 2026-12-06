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
- **custom_filter**: ["highway"]["area"!~"yes"] ["highway"!~"abandoned|bridleway|bus_guideway|construction|corridor|cycleway|elevator|escalator|motor|motorway|motorway_link|planned|platform|proposed|raceway|rest_area|services|trunk|trunk_link"] ["foot"!~"no|private"] ["access"!~"private|no"]

## 3. POI Checks
- **raw_feature_count**: 19
- **unclassified_removed**: 0
- **geometry_validation**: {'input_count': 19, 'output_count': 19, 'crs': 'EPSG:4326', 'crs_consistent': True, 'empty_or_null_removed': 0, 'invalid_repaired': 0, 'invalid_removed': 0, 'unexpected_geom_type_removed': 0, 'non_finite_coords_removed': 0}
- **duplicate_osm_id_removed**: 0
- **spatial_duplicate_removed**: 0
- **final_poi_count**: 19
- **counts_by_category**: {'grocery': 16, 'parks_recreation': 2, 'healthcare': 1}
- **tag_completeness**: {'roads': {'road_highway_pct': 100.0, 'road_name_pct': 56.45, 'road_sidewalk_pct': 0.0, 'road_foot_pct': 0.0, 'road_surface_pct': 0.0, 'road_lit_pct': 0.0}, 'pois': {'poi_name_pct': 100.0, 'poi_name:ar_pct': 47.37, 'poi_name:en_pct': 21.05, 'poi_addr:street_pct': 26.32, 'poi_opening_hours_pct': 21.05}}

## 4. Logged Removals (0)
- None.

## 5. Warnings (1)
- Road network has 24 connected components (largest covers 93.56% of nodes).
