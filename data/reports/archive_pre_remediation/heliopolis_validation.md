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
- **custom_filter**: ["highway"]["area"!~"yes"] ["highway"!~"abandoned|bridleway|bus_guideway|construction|corridor|cycleway|elevator|escalator|motor|motorway|motorway_link|planned|platform|proposed|raceway|rest_area|services|trunk|trunk_link"] ["foot"!~"no|private"] ["access"!~"private|no"]

## 3. POI Checks
- **raw_feature_count**: 254
- **unclassified_removed**: 0
- **geometry_validation**: {'input_count': 254, 'output_count': 254, 'crs': 'EPSG:4326', 'crs_consistent': True, 'empty_or_null_removed': 0, 'invalid_repaired': 0, 'invalid_removed': 0, 'unexpected_geom_type_removed': 0, 'non_finite_coords_removed': 0}
- **duplicate_osm_id_removed**: 0
- **spatial_duplicate_removed**: 36
- **final_poi_count**: 218
- **counts_by_category**: {'parks_recreation': 82, 'healthcare': 50, 'grocery': 46, 'education': 26, 'public_transport': 14}
- **tag_completeness**: {'roads': {'road_highway_pct': 100.0, 'road_name_pct': 60.88, 'road_sidewalk_pct': 0.0, 'road_foot_pct': 0.0, 'road_surface_pct': 0.0, 'road_lit_pct': 0.0}, 'pois': {'poi_name_pct': 62.84, 'poi_name:ar_pct': 46.79, 'poi_name:en_pct': 32.11, 'poi_addr:street_pct': 21.56, 'poi_opening_hours_pct': 4.59}}

## 4. Logged Removals (36)
- `pois` | id=`node/8269531226` | reason=`spatial_duplicate_facility` | Merged into way/921844785 (education/school, dist=18.2m, name_kept='مدرسة نوتردام ديزابوتر', name_dropped='مدرسة نوتردام')
- `pois` | id=`way/29975077` | reason=`spatial_duplicate_facility` | Merged into node/741702652 (education/school, dist=10.5m, name_kept='القلب المقدس', name_dropped='')
- `pois` | id=`way/33166333` | reason=`spatial_duplicate_facility` | Merged into node/976137264 (education/school, dist=15.2m, name_kept='مدرسة الكمال الإبتدائية', name_dropped='')
- `pois` | id=`way/1482841732` | reason=`spatial_duplicate_facility` | Merged into way/1482841733 (parks_recreation/garden, dist=18.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1482841730` | reason=`spatial_duplicate_facility` | Merged into way/1482841733 (parks_recreation/garden, dist=23.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1482827370` | reason=`spatial_duplicate_facility` | Merged into way/1482841733 (parks_recreation/garden, dist=26.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1482853355` | reason=`spatial_duplicate_facility` | Merged into way/1482841733 (parks_recreation/garden, dist=18.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1482853353` | reason=`spatial_duplicate_facility` | Merged into way/1482841733 (parks_recreation/garden, dist=21.9m, name_kept='', name_dropped='')
- `pois` | id=`way/1482853348` | reason=`spatial_duplicate_facility` | Merged into way/1482841733 (parks_recreation/garden, dist=23.6m, name_kept='', name_dropped='')
- `pois` | id=`way/1482841735` | reason=`spatial_duplicate_facility` | Merged into way/1482841733 (parks_recreation/garden, dist=26.9m, name_kept='', name_dropped='')
- `pois` | id=`way/1482841736` | reason=`spatial_duplicate_facility` | Merged into way/1482841731 (parks_recreation/garden, dist=28.7m, name_kept='', name_dropped='')
- `pois` | id=`way/1225662910` | reason=`spatial_duplicate_facility` | Merged into way/1225662911 (parks_recreation/garden, dist=21.2m, name_kept='', name_dropped='')
- `pois` | id=`way/1225662904` | reason=`spatial_duplicate_facility` | Merged into way/1225662911 (parks_recreation/garden, dist=9.6m, name_kept='', name_dropped='')
- `pois` | id=`way/1225662920` | reason=`spatial_duplicate_facility` | Merged into way/1225662919 (parks_recreation/garden, dist=20.4m, name_kept='', name_dropped='')
- `pois` | id=`way/1225662922` | reason=`spatial_duplicate_facility` | Merged into way/1225662921 (parks_recreation/garden, dist=21.0m, name_kept='', name_dropped='')
- `pois` | id=`way/1225662923` | reason=`spatial_duplicate_facility` | Merged into way/1225662921 (parks_recreation/garden, dist=27.7m, name_kept='', name_dropped='')
- `pois` | id=`way/1228836307` | reason=`spatial_duplicate_facility` | Merged into way/1228836306 (parks_recreation/garden, dist=21.9m, name_kept='', name_dropped='')
- `pois` | id=`way/1228836305` | reason=`spatial_duplicate_facility` | Merged into way/1228836304 (parks_recreation/garden, dist=10.0m, name_kept='', name_dropped='')
- `pois` | id=`way/1225662908` | reason=`spatial_duplicate_facility` | Merged into way/1225662909 (parks_recreation/garden, dist=21.1m, name_kept='', name_dropped='')
- `pois` | id=`way/1482827373` | reason=`spatial_duplicate_facility` | Merged into way/1490134565 (parks_recreation/garden, dist=20.2m, name_kept='', name_dropped='')
- `pois` | id=`way/1482827374` | reason=`spatial_duplicate_facility` | Merged into way/1490134565 (parks_recreation/garden, dist=13.5m, name_kept='', name_dropped='')
- `pois` | id=`way/1482853347` | reason=`spatial_duplicate_facility` | Merged into way/1490134565 (parks_recreation/garden, dist=20.7m, name_kept='', name_dropped='')
- `pois` | id=`way/1482827371` | reason=`spatial_duplicate_facility` | Merged into way/1484267764 (parks_recreation/garden, dist=22.7m, name_kept='', name_dropped='')
- `pois` | id=`way/1482827372` | reason=`spatial_duplicate_facility` | Merged into way/1484267764 (parks_recreation/garden, dist=26.1m, name_kept='', name_dropped='')
- `pois` | id=`way/1482853352` | reason=`spatial_duplicate_facility` | Merged into way/1482841729 (parks_recreation/garden, dist=21.2m, name_kept='', name_dropped='')
- `pois` | id=`way/1482853351` | reason=`spatial_duplicate_facility` | Merged into way/1482841729 (parks_recreation/garden, dist=3.7m, name_kept='', name_dropped='')
- `pois` | id=`way/1482853346` | reason=`spatial_duplicate_facility` | Merged into way/1482841728 (parks_recreation/garden, dist=10.9m, name_kept='', name_dropped='')
- `pois` | id=`way/1228836316` | reason=`spatial_duplicate_facility` | Merged into way/1228836315 (parks_recreation/garden, dist=11.1m, name_kept='', name_dropped='')
- `pois` | id=`way/1482841734` | reason=`spatial_duplicate_facility` | Merged into way/1482853354 (parks_recreation/garden, dist=8.3m, name_kept='', name_dropped='')
- `pois` | id=`way/162381947` | reason=`spatial_duplicate_facility` | Merged into way/162381977 (parks_recreation/recreational_space, dist=1.5m, name_kept='gehaz el reyada stadium', name_dropped='')
- `pois` | id=`way/614812724` | reason=`spatial_duplicate_facility` | Merged into way/162381977 (parks_recreation/recreational_space, dist=1.0m, name_kept='gehaz el reyada stadium', name_dropped='')
- `pois` | id=`way/636851292` | reason=`spatial_duplicate_facility` | Merged into way/24886000 (parks_recreation/recreational_space, dist=1.7m, name_kept='', name_dropped='')
- `pois` | id=`way/1534526306` | reason=`spatial_duplicate_facility` | Merged into way/1534526305 (parks_recreation/recreational_space, dist=25.9m, name_kept='', name_dropped='')
- `pois` | id=`way/1482168902` | reason=`spatial_duplicate_facility` | Merged into way/1482168901 (parks_recreation/recreational_space, dist=10.4m, name_kept='', name_dropped='')
- `pois` | id=`node/13594911539` | reason=`spatial_duplicate_facility` | Merged into node/13594911540 (parks_recreation/recreational_space, dist=6.1m, name_kept='', name_dropped='')
- `pois` | id=`node/8837788703` | reason=`spatial_duplicate_facility` | Merged into node/5750024833 (public_transport/metro_station, dist=3.9m, name_kept='', name_dropped='')

## 5. Warnings (1)
- Road network has 17 connected components (largest covers 95.15% of nodes).
