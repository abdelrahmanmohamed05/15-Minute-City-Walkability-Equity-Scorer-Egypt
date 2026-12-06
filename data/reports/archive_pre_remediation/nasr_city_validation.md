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
- **nodes_validation**: {'input_count': 23413, 'output_count': 23413, 'reused_existing': True}
- **edges_validation**: {'input_count': 64944, 'output_count': 64944, 'reused_existing': True}
- **connectivity**: {'nodes': 23413, 'edges': 64944, 'weakly_connected_components': 162, 'largest_component_nodes': 20449, 'largest_component_node_pct': 87.34, 'isolated_nodes': 0, 'dead_end_nodes': 3749}
- **custom_filter**: ["highway"]["area"!~"yes"] ["highway"!~"abandoned|bridleway|bus_guideway|construction|corridor|cycleway|elevator|escalator|motor|motorway|motorway_link|planned|platform|proposed|raceway|rest_area|services|trunk|trunk_link"] ["foot"!~"no|private"] ["access"!~"private|no"]

## 3. POI Checks
- **raw_feature_count**: 1791
- **unclassified_removed**: 0
- **geometry_validation**: {'input_count': 1791, 'output_count': 1791, 'crs': 'EPSG:4326', 'crs_consistent': True, 'empty_or_null_removed': 0, 'invalid_repaired': 0, 'invalid_removed': 0, 'unexpected_geom_type_removed': 0, 'non_finite_coords_removed': 0}
- **duplicate_osm_id_removed**: 0
- **spatial_duplicate_removed**: 548
- **final_poi_count**: 1243
- **counts_by_category**: {'parks_recreation': 846, 'grocery': 208, 'healthcare': 78, 'education': 64, 'public_transport': 47}
- **tag_completeness**: {'roads': {'road_highway_pct': 100.0, 'road_name_pct': 31.58, 'road_sidewalk_pct': 0.0, 'road_foot_pct': 0.0, 'road_surface_pct': 0.0, 'road_lit_pct': 0.0}, 'pois': {'poi_name_pct': 31.38, 'poi_name:ar_pct': 25.26, 'poi_name:en_pct': 14.24, 'poi_addr:street_pct': 5.79, 'poi_opening_hours_pct': 1.61}}

## 4. Logged Removals (548)
- `pois` | id=`node/5134665939` | reason=`spatial_duplicate_facility` | Merged into way/774909376 (education/school, dist=32.6m, name_kept='مدرسة المنهل الخاصة', name_dropped='مدرسة المنهل الخاصة')
- `pois` | id=`node/9625746942` | reason=`spatial_duplicate_facility` | Merged into node/9625746941 (education/school, dist=12.4m, name_kept='', name_dropped='')
- `pois` | id=`node/13117051501` | reason=`spatial_duplicate_facility` | Merged into node/13117053401 (education/university, dist=0.0m, name_kept='الجامعة المصرية الصينية فرع مدينة نصر', name_dropped='الجامعة المصرية الصينية فرع مدينة نصر')
- `pois` | id=`node/13473149901` | reason=`spatial_duplicate_facility` | Merged into node/6785012987 (grocery/supermarket, dist=22.3m, name_kept='زيدان', name_dropped='سوبر ماركت زيدان')
- `pois` | id=`node/4362086147` | reason=`spatial_duplicate_facility` | Merged into way/32694180 (healthcare/hospital, dist=6.9m, name_kept='مستشفى العاملين بقطاع البترول', name_dropped='مستشفى العاملين بقطاع البترول')
- `pois` | id=`way/1127997657` | reason=`spatial_duplicate_facility` | Merged into node/4561090493 (healthcare/hospital, dist=1.9m, name_kept='مستشفي جمال ابو العزايم', name_dropped='')
- `pois` | id=`way/1474181659` | reason=`spatial_duplicate_facility` | Merged into way/1474181658 (parks_recreation/garden, dist=28.0m, name_kept='', name_dropped='')
- `pois` | id=`way/1474181660` | reason=`spatial_duplicate_facility` | Merged into way/1474181658 (parks_recreation/garden, dist=15.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1227128461` | reason=`spatial_duplicate_facility` | Merged into way/1485318062 (parks_recreation/garden, dist=27.6m, name_kept='', name_dropped='')
- `pois` | id=`way/1227307485` | reason=`spatial_duplicate_facility` | Merged into way/1485318062 (parks_recreation/garden, dist=29.3m, name_kept='', name_dropped='')
- `pois` | id=`way/1227307482` | reason=`spatial_duplicate_facility` | Merged into way/1485318062 (parks_recreation/garden, dist=12.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1485297160` | reason=`spatial_duplicate_facility` | Merged into way/1485297161 (parks_recreation/garden, dist=19.6m, name_kept='', name_dropped='')
- `pois` | id=`way/1227111556` | reason=`spatial_duplicate_facility` | Merged into way/1485297161 (parks_recreation/garden, dist=20.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1227111554` | reason=`spatial_duplicate_facility` | Merged into way/1485297161 (parks_recreation/garden, dist=4.1m, name_kept='', name_dropped='')
- `pois` | id=`way/1227106101` | reason=`spatial_duplicate_facility` | Merged into way/1484863588 (parks_recreation/garden, dist=19.1m, name_kept='', name_dropped='')
- `pois` | id=`way/1227106100` | reason=`spatial_duplicate_facility` | Merged into way/1484863588 (parks_recreation/garden, dist=26.1m, name_kept='', name_dropped='')
- `pois` | id=`way/1227106097` | reason=`spatial_duplicate_facility` | Merged into way/1484863588 (parks_recreation/garden, dist=27.1m, name_kept='', name_dropped='')
- `pois` | id=`way/1227106096` | reason=`spatial_duplicate_facility` | Merged into way/1484863588 (parks_recreation/garden, dist=22.4m, name_kept='', name_dropped='')
- `pois` | id=`way/1227106095` | reason=`spatial_duplicate_facility` | Merged into way/1484863588 (parks_recreation/garden, dist=18.4m, name_kept='', name_dropped='')
- `pois` | id=`way/1227106116` | reason=`spatial_duplicate_facility` | Merged into way/1484863588 (parks_recreation/garden, dist=13.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1484556640` | reason=`spatial_duplicate_facility` | Merged into way/1484556645 (parks_recreation/garden, dist=26.4m, name_kept='', name_dropped='')
- `pois` | id=`way/1484556641` | reason=`spatial_duplicate_facility` | Merged into way/1484556643 (parks_recreation/garden, dist=26.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1470829072` | reason=`spatial_duplicate_facility` | Merged into way/1470829073 (parks_recreation/garden, dist=18.3m, name_kept='', name_dropped='')
- `pois` | id=`way/1470829074` | reason=`spatial_duplicate_facility` | Merged into way/1470829073 (parks_recreation/garden, dist=19.9m, name_kept='', name_dropped='')
- `pois` | id=`way/1470829069` | reason=`spatial_duplicate_facility` | Merged into way/1470829071 (parks_recreation/garden, dist=14.5m, name_kept='', name_dropped='')
- `pois` | id=`way/1470829067` | reason=`spatial_duplicate_facility` | Merged into way/1470829071 (parks_recreation/garden, dist=19.2m, name_kept='', name_dropped='')
- `pois` | id=`way/1234923574` | reason=`spatial_duplicate_facility` | Merged into relation/18344593 (parks_recreation/garden, dist=11.7m, name_kept='', name_dropped='')
- `pois` | id=`way/1234923572` | reason=`spatial_duplicate_facility` | Merged into relation/18344593 (parks_recreation/garden, dist=22.4m, name_kept='', name_dropped='')
- `pois` | id=`way/1234923571` | reason=`spatial_duplicate_facility` | Merged into relation/18344593 (parks_recreation/garden, dist=11.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1234923570` | reason=`spatial_duplicate_facility` | Merged into relation/18344593 (parks_recreation/garden, dist=22.4m, name_kept='', name_dropped='')
- `pois` | id=`way/1234923569` | reason=`spatial_duplicate_facility` | Merged into relation/18344593 (parks_recreation/garden, dist=25.1m, name_kept='', name_dropped='')
- `pois` | id=`way/1337724548` | reason=`spatial_duplicate_facility` | Merged into relation/18338785 (parks_recreation/garden, dist=29.3m, name_kept='', name_dropped='')
- `pois` | id=`way/1337724547` | reason=`spatial_duplicate_facility` | Merged into relation/18338785 (parks_recreation/garden, dist=24.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1227106109` | reason=`spatial_duplicate_facility` | Merged into relation/18323943 (parks_recreation/garden, dist=29.3m, name_kept='', name_dropped='')
- `pois` | id=`way/1227111551` | reason=`spatial_duplicate_facility` | Merged into relation/20285573 (parks_recreation/garden, dist=22.1m, name_kept='', name_dropped='')
- `pois` | id=`way/1227111549` | reason=`spatial_duplicate_facility` | Merged into relation/20285573 (parks_recreation/garden, dist=22.1m, name_kept='', name_dropped='')
- `pois` | id=`way/1227111548` | reason=`spatial_duplicate_facility` | Merged into relation/20285573 (parks_recreation/garden, dist=24.6m, name_kept='', name_dropped='')
- `pois` | id=`way/1227111547` | reason=`spatial_duplicate_facility` | Merged into relation/20285573 (parks_recreation/garden, dist=17.5m, name_kept='', name_dropped='')
- `pois` | id=`way/1227111545` | reason=`spatial_duplicate_facility` | Merged into relation/20285573 (parks_recreation/garden, dist=23.6m, name_kept='', name_dropped='')
- `pois` | id=`way/1234605608` | reason=`spatial_duplicate_facility` | Merged into relation/18329866 (parks_recreation/garden, dist=27.1m, name_kept='', name_dropped='')
- `pois` | id=`way/1225144417` | reason=`spatial_duplicate_facility` | Merged into way/1225144418 (parks_recreation/garden, dist=10.9m, name_kept='', name_dropped='')
- `pois` | id=`way/1225144419` | reason=`spatial_duplicate_facility` | Merged into way/1225144418 (parks_recreation/garden, dist=9.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1234852978` | reason=`spatial_duplicate_facility` | Merged into way/1225144418 (parks_recreation/garden, dist=21.8m, name_kept='', name_dropped='')
- `pois` | id=`way/1234852980` | reason=`spatial_duplicate_facility` | Merged into way/1225144418 (parks_recreation/garden, dist=19.0m, name_kept='', name_dropped='')
- `pois` | id=`way/1234852979` | reason=`spatial_duplicate_facility` | Merged into way/1225144418 (parks_recreation/garden, dist=17.6m, name_kept='', name_dropped='')
- `pois` | id=`way/1225144420` | reason=`spatial_duplicate_facility` | Merged into way/1225144421 (parks_recreation/garden, dist=19.7m, name_kept='', name_dropped='')
- `pois` | id=`way/1225158844` | reason=`spatial_duplicate_facility` | Merged into way/1225158845 (parks_recreation/garden, dist=29.4m, name_kept='', name_dropped='')
- `pois` | id=`way/1225158843` | reason=`spatial_duplicate_facility` | Merged into way/1225158845 (parks_recreation/garden, dist=27.1m, name_kept='', name_dropped='')
- `pois` | id=`way/1225144411` | reason=`spatial_duplicate_facility` | Merged into way/1225144413 (parks_recreation/garden, dist=19.6m, name_kept='', name_dropped='')
- `pois` | id=`way/1232973783` | reason=`spatial_duplicate_facility` | Merged into way/1225144413 (parks_recreation/garden, dist=11.2m, name_kept='', name_dropped='')
- ... and 498 more (see JSON report).

## 5. Warnings (0)
- None.
