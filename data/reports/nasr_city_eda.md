# Exploratory Data Analysis: Nasr City (`nasr_city`)

- **Arabic Name**: مدينة نصر (قسم أول وثان مدينة نصر)
- **Governorate**: Cairo
- **Admin Definition**: Union of official Egyptian ADM2 units 'قسم أول مدينة نصر' (EG0126) and 'قسم ثان مدينة نصر' (EG0127)
- **Verified Area**: 91.00 km² (measured in `EPSG:32636`)

## 1. Pedestrian Road Network Statistics
- **Unique Physical Road Length**: 1589.76 km (32,473 undirected physical segments)
- **Physical Road Density**: 17.47 km/km² (denominator: total verified administrative area)
- **Directed Graph (Diagnostic / Routing)**: 23,413 nodes | 64,946 directed edges | 3179.52 km directed length (32,473 reciprocal edges collapsed for physical length)
- **Connected Components**: 162 (largest component: 87.34% of nodes)
- **Isolated Nodes**: 0 | **Dead-End Nodes**: 3747

### Sidewalk & Pedestrian Tag Coverage (Missing != Negative)
- `sidewalk*` present: 1.48% (explicit `no`: 1.17%, missing: 98.52%)
- `surface` present: 1.95% | `smoothness`: 0.0%
- `lit` (lighting) present: 2.14% (explicit `no`: 0.05%)
- `access` present: 23.2% (explicit `no`/`private`: 0.0%)
- `foot` present: 0.3% | `footway`: 0.24%
- `crossing` on edges: 0.0% | `crossing` on nodes: 262 (1.12%)

### Top Road Types (by physical length)
- `residential`: 556.39 km (11,049 segments)
- `service`: 488.13 km (10,568 segments)
- `footway`: 183.92 km (6,030 segments)
- `tertiary`: 164.39 km (2,301 segments)
- `primary`: 84.70 km (1,004 segments)
- `secondary`: 51.94 km (590 segments)
- `unclassified`: 18.25 km (153 segments)
- `['footway', 'steps']`: 9.33 km (255 segments)
- `tertiary_link`: 6.17 km (171 segments)
- `primary_link`: 3.17 km (74 segments)

## 2. POI Statistics
- **Total Retained Facilities**: 1,785
- **Facility Density**: 19.62 POIs/km²
- **Duplicate OSM IDs Removed**: 0
- **Confirmed Same-Name Duplicates Removed**: 6
- **Duplicate Candidates Flagged (Preserved)**: 1833
- **POIs Missing `name`**: 1,395 (78.15%)

### Counts by Category
- **healthcare**: 79 (0.87 / km²)
- **education**: 65 (0.71 / km²)
- **grocery**: 208 (2.29 / km²)
- **parks_recreation**: 1,383 (15.20 / km²)
- **public_transport**: 50 (0.55 / km²)

### Counts by Subcategory
- `garden`: 1,011
- `recreational_space`: 312
- `supermarket`: 172
- `park`: 53
- `school`: 47
- `hospital`: 35
- `pharmacy`: 27
- `bus_station`: 24
- `grocery_store`: 18
- `university`: 18
- `clinic`: 17
- `bus_stop`: 17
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
