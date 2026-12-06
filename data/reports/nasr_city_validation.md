# Validation Report: `nasr_city`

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
- **area_sqkm**: 90.99601971203637

## 2. Pedestrian Road Network Checks
- **nodes_validation**: {'input_count': 23413, 'output_count': 23413, 'crs': 'epsg:4326', 'crs_consistent': True, 'empty_or_null_removed': 0, 'invalid_repaired': 0, 'invalid_removed': 0, 'unexpected_geom_type_removed': 0, 'non_finite_coords_removed': 0}
- **edges_validation**: {'input_count': 64946, 'output_count': 64946, 'crs': 'epsg:4326', 'crs_consistent': True, 'empty_or_null_removed': 0, 'invalid_repaired': 0, 'invalid_removed': 0, 'unexpected_geom_type_removed': 0, 'non_finite_coords_removed': 0}
- **connectivity**: {'nodes': 23413, 'edges': 64946, 'weakly_connected_components': 162, 'largest_component_nodes': 20449, 'largest_component_node_pct': 87.34, 'isolated_nodes': 0, 'dead_end_nodes': 3747}
- **physical_metrics**: {'physical_segment_count': 32473, 'physical_length_km': 1589.758, 'physical_density_km_per_sqkm': 17.471, 'directed_edge_count': 64946, 'directed_length_km': 3179.516, 'directed_density_km_per_sqkm': 34.941, 'reciprocal_edges_collapsed': 32473}
- **custom_filter**: ["highway"]["area"!~"yes"] ["highway"!~"abandoned|bridleway|bus_guideway|construction|corridor|cycleway|elevator|escalator|motor|motorway|motorway_link|planned|platform|proposed|raceway|rest_area|services|trunk|trunk_link"] ["foot"!~"no|private"] ["access"!~"private|no"]

## 3. POI Checks
- **raw_feature_count**: 1791
- **unclassified_removed**: 0
- **geometry_validation**: {'input_count': 1791, 'output_count': 1791, 'crs': 'EPSG:4326', 'crs_consistent': True, 'empty_or_null_removed': 0, 'invalid_repaired': 0, 'invalid_removed': 0, 'unexpected_geom_type_removed': 0, 'non_finite_coords_removed': 0}
- **duplicate_osm_id_removed**: 0
- **confirmed_same_name_duplicates_removed**: 6
- **duplicate_candidates_flagged**: 1833
- **final_poi_count**: 1785
- **counts_by_category**: {'parks_recreation': 1383, 'grocery': 208, 'healthcare': 79, 'education': 65, 'public_transport': 50}
- **tag_completeness**: {'roads': {'road_sidewalk_any_pct': 1.48, 'road_sidewalk_explicit_no_pct': 1.17, 'road_sidewalk_missing_pct': 98.52, 'road_highway_pct': 100.0, 'road_name_pct': 31.59, 'road_foot_pct': 0.3, 'road_foot_explicit_no_pct': 0.0, 'road_footway_pct': 0.24, 'road_surface_pct': 1.95, 'road_smoothness_pct': 0.0, 'road_lit_pct': 2.14, 'road_lit_explicit_no_pct': 0.05, 'road_access_pct': 23.2, 'road_access_explicit_no_pct': 0.0, 'road_crossing_pct': 0.0, 'road_width_pct': 0.0, 'road_incline_pct': 0.12, 'road_service_pct': 0.7}, 'nodes': {'node_crossing_count': 262, 'node_crossing_pct': 1.12, 'node_highway_count': 309, 'node_highway_pct': 1.32, 'node_traffic_signals_count': 2, 'node_traffic_signals_pct': 0.01, 'node_kerb_count': 0, 'node_kerb_pct': 0.0, 'node_tactile_paving_count': 0, 'node_tactile_paving_pct': 0.0}, 'pois': {'poi_name_pct': 21.85, 'poi_name:ar_pct': 17.59, 'poi_name:en_pct': 9.92, 'poi_addr:street_pct': 4.09, 'poi_opening_hours_pct': 1.12}}

## 4. Logged Removals (6)
- `pois` | id=`node/5134665939` | reason=`confirmed_same_name_duplicate` | Merged into way/774909376 (education/school, dist=32.6m, name_kept='مدرسة المنهل الخاصة', name_dropped='مدرسة المنهل الخاصة')
- `pois` | id=`node/13117051501` | reason=`confirmed_same_name_duplicate` | Merged into node/13117053401 (education/university, dist=0.0m, name_kept='الجامعة المصرية الصينية فرع مدينة نصر', name_dropped='الجامعة المصرية الصينية فرع مدينة نصر')
- `pois` | id=`node/13473149901` | reason=`confirmed_same_name_duplicate` | Merged into node/6785012987 (grocery/supermarket, dist=22.3m, name_kept='زيدان', name_dropped='سوبر ماركت زيدان')
- `pois` | id=`node/4362086147` | reason=`confirmed_same_name_duplicate` | Merged into way/32694180 (healthcare/hospital, dist=6.9m, name_kept='مستشفى العاملين بقطاع البترول', name_dropped='مستشفى العاملين بقطاع البترول')
- `pois` | id=`node/442338232` | reason=`confirmed_same_name_duplicate` | Merged into way/959167734 (parks_recreation/recreational_space, dist=48.2m, name_kept='دار الأرقم', name_dropped='دار الأرقم')
- `pois` | id=`way/24959847` | reason=`confirmed_same_name_duplicate` | Merged into way/763170942 (parks_recreation/recreational_space, dist=4.4m, name_kept='إستاد القاهرة الدولي', name_dropped='إستاد القاهرة الدولي')

## 5. Warnings (1)
- Road network has 162 connected components (largest covers 87.34% of nodes).
