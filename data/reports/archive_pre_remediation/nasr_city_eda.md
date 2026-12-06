# Exploratory Data Analysis: Nasr City (`nasr_city`)

- **Arabic Name**: مدينة نصر (قسم أول وثان مدينة نصر)
- **Governorate**: Cairo
- **Admin Definition**: Union of official Egyptian ADM2 units 'قسم أول مدينة نصر' (EG0126) and 'قسم ثان مدينة نصر' (EG0127)
- **Verified Area**: 91.00 km² (measured in `EPSG:32636`)

## 1. Pedestrian Road Network Statistics
- **Total Road Length**: 3175.52 km
- **Road Network Density**: 34.90 km/km² (denominator: total administrative area)
- **Nodes**: 23,413 | **Edges**: 64,944
- **Connected Components**: 162 (largest component: 87.34% of nodes)
- **Isolated Nodes**: 0 | **Dead-End Nodes**: 3749

### Sidewalk & Pedestrian Tag Coverage
- `sidewalk` present: 0 edges (0.0%)
- `foot` present: 0 edges (0.0%)
- `surface` present: 0 edges (0.0%)
- `lit` present: 0 edges (0.0%)

### Top Road Types (by length)
- `residential`: 1117.52 km (22,164 edges)
- `service`: 985.97 km (21,298 edges)
- `footway`: 366.90 km (12,061 edges)
- `tertiary`: 331.25 km (4,622 edges)
- `primary`: 178.59 km (2,042 edges)
- `secondary`: 111.25 km (1,208 edges)
- `unclassified`: 36.54 km (308 edges)
- `steps`: 20.82 km (588 edges)
- `tertiary_link`: 12.34 km (342 edges)
- `primary_link`: 6.33 km (148 edges)

## 2. POI Statistics
- **Total Deduplicated Facilities**: 1,243
- **Facility Density**: 13.66 POIs/km²
- **Duplicate OSM IDs Removed**: 0
- **Spatial Duplicates Merged**: 548
- **POIs Missing `name`**: 853 (68.62%)

### Counts by Category
- **healthcare**: 78 (0.86 / km²)
- **education**: 64 (0.70 / km²)
- **grocery**: 208 (2.29 / km²)
- **parks_recreation**: 846 (9.30 / km²)
- **public_transport**: 47 (0.52 / km²)

### Counts by Subcategory
- `garden`: 576
- `recreational_space`: 210
- `supermarket`: 172
- `park`: 53
- `school`: 46
- `hospital`: 34
- `pharmacy`: 27
- `bus_station`: 24
- `grocery_store`: 18
- `university`: 18
- `clinic`: 17
- `bus_stop`: 14
- `convenience_store`: 13
- `metro_station`: 9
- `playground`: 7
- `market`: 5

## 3. Visualizations
- Network Map: `data/reports/figures/nasr_city_network_map.png`
- POI Map: `data/reports/figures/nasr_city_poi_map.png`
- Category Map: `data/reports/figures/nasr_city_poi_categories_map.png`
- Summary Charts: `data/reports/figures/nasr_city_summary_charts.png`

> **Note**: OSM data completeness varies across Egyptian districts. Missing facilities or sidewalk tags in OSM do not prove real-world absence.
