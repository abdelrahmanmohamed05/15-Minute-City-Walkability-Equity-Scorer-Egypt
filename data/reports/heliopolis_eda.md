# Exploratory Data Analysis: Heliopolis (Misr El Gedida) (`heliopolis`)

- **Arabic Name**: مصر الجديدة (قسم مصر الجديدة)
- **Governorate**: Cairo
- **Admin Definition**: Official Egyptian ADM2 unit 'قسم مصر الجديدة' (EG0128); excludes adjacent Al-Nozha Qism
- **Verified Area**: 9.15 km² (measured in `EPSG:32636`)

## 1. Pedestrian Road Network Statistics
- **Unique Physical Road Length**: 222.34 km (4,550 undirected physical segments)
- **Physical Road Density**: 24.29 km/km² (denominator: total verified administrative area)
- **Directed Graph (Diagnostic / Routing)**: 3,137 nodes | 9,100 directed edges | 444.67 km directed length (4,550 reciprocal edges collapsed for physical length)
- **Connected Components**: 17 (largest component: 95.15% of nodes)
- **Isolated Nodes**: 0 | **Dead-End Nodes**: 335

### Sidewalk & Pedestrian Tag Coverage (Missing != Negative)
- `sidewalk*` present: 1.41% (explicit `no`: 0.79%, missing: 98.59%)
- `surface` present: 24.62% | `smoothness`: 0.0%
- `lit` (lighting) present: 30.9% (explicit `no`: 0.0%)
- `access` present: 10.44% (explicit `no`/`private`: 0.0%)
- `foot` present: 0.04% | `footway`: 0.18%
- `crossing` on edges: 0.0% | `crossing` on nodes: 497 (15.84%)

### Top Road Types (by physical length)
- `residential`: 106.66 km (1,584 segments)
- `primary`: 27.52 km (700 segments)
- `service`: 24.93 km (482 segments)
- `footway`: 24.85 km (1,014 segments)
- `tertiary`: 21.82 km (361 segments)
- `secondary`: 12.11 km (322 segments)
- `primary_link`: 1.07 km (21 segments)
- `['footway', 'steps']`: 0.85 km (31 segments)
- `['secondary', 'tertiary']`: 0.55 km (2 segments)
- `['service', 'tertiary']`: 0.42 km (2 segments)

## 2. POI Statistics
- **Total Retained Facilities**: 253
- **Facility Density**: 27.64 POIs/km²
- **Duplicate OSM IDs Removed**: 0
- **Confirmed Same-Name Duplicates Removed**: 1
- **Duplicate Candidates Flagged (Preserved)**: 76
- **POIs Missing `name`**: 116 (45.85%)

### Counts by Category
- **healthcare**: 50 (5.46 / km²)
- **education**: 28 (3.06 / km²)
- **grocery**: 46 (5.02 / km²)
- **parks_recreation**: 114 (12.45 / km²)
- **public_transport**: 15 (1.64 / km²)

### Counts by Subcategory
- `garden`: 70
- `supermarket`: 41
- `recreational_space`: 31
- `school`: 27
- `pharmacy`: 19
- `clinic`: 17
- `hospital`: 14
- `park`: 8
- `bus_station`: 6
- `playground`: 5
- `metro_station`: 5
- `bus_stop`: 4
- `convenience_store`: 3
- `university`: 1
- `grocery_store`: 1
- `market`: 1

## 3. Visualizations
- Network Map: `data/reports/figures/heliopolis_network_map.png`
- POI Map: `data/reports/figures/heliopolis_poi_map.png`
- Category Map: `data/reports/figures/heliopolis_poi_categories_map.png`
- Summary Charts: `data/reports/figures/heliopolis_summary_charts.png`

> **Note**: OSM data completeness varies across Egyptian districts. Missing facilities or sidewalk tags in OSM do not prove real-world absence.
