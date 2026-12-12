# Exploratory Data Analysis: Obour City (`obour_city`)

- **Arabic Name**: مدينة العبور (قسم العبور)
- **Governorate**: Qalyubia
- **Admin Definition**: Official Egyptian ADM2 unit 'قسم العبور' (EG1413, 16.93 km2); represents the core administrative Qism, narrower than the full NUCA master-plan extent.
- **Verified Area**: 16.93 km² (measured in `EPSG:32636`)

## 1. Pedestrian Road Network Statistics
- **Unique Physical Road Length**: 337.36 km (5,635 undirected physical segments)
- **Physical Road Density**: 19.93 km/km² (denominator: total verified administrative area)
- **Directed Graph (Diagnostic / Routing)**: 3,694 nodes | 11,270 directed edges | 674.72 km directed length (5,635 reciprocal edges collapsed for physical length)
- **Connected Components**: 24 (largest component: 93.56% of nodes)
- **Isolated Nodes**: 0 | **Dead-End Nodes**: 226

### Sidewalk & Pedestrian Tag Coverage (Missing != Negative)
- `sidewalk*` present: 0.0% (explicit `no`: 0.0%, missing: 100.0%)
- `surface` present: 0.0% | `smoothness`: 0.0%
- `lit` (lighting) present: 0.0% (explicit `no`: 0.0%)
- `access` present: 1.31% (explicit `no`/`private`: 0.0%)
- `foot` present: 0.0% | `footway`: 0.0%
- `crossing` on edges: 0.0% | `crossing` on nodes: 0 (0.0%)

### Top Road Types (by physical length)
- `residential`: 211.59 km (3,735 segments)
- `tertiary`: 39.50 km (536 segments)
- `service`: 35.02 km (466 segments)
- `footway`: 22.84 km (641 segments)
- `secondary`: 18.36 km (119 segments)
- `unclassified`: 7.37 km (69 segments)
- `tertiary_link`: 1.25 km (38 segments)
- `secondary_link`: 0.67 km (22 segments)
- `['footway', 'steps']`: 0.30 km (4 segments)
- `['service', 'residential']`: 0.25 km (2 segments)

## 2. POI Statistics
- **Total Retained Facilities**: 23
- **Facility Density**: 1.36 POIs/km²
- **Duplicate OSM IDs Removed**: 0
- **Confirmed Same-Name Duplicates Removed**: 0
- **Duplicate Candidates Flagged (Preserved)**: 0
- **POIs Missing `name`**: 0 (0.0%)

### Counts by Category
- **healthcare**: 1 (0.06 / km²)
- **education**: 4 (0.24 / km²)
- **grocery**: 16 (0.95 / km²)
- **parks_recreation**: 2 (0.12 / km²)
- **public_transport**: 0 (0.00 / km²)

### Counts by Subcategory
- `supermarket`: 14
- `school`: 4
- `recreational_space`: 2
- `grocery_store`: 2
- `clinic`: 1

## 3. Visualizations
- Network Map: `data/reports/figures/obour_city_network_map.png`
- POI Map: `data/reports/figures/obour_city_poi_map.png`
- Category Map: `data/reports/figures/obour_city_poi_categories_map.png`
- Summary Charts: `data/reports/figures/obour_city_summary_charts.png`

> **Note**: OSM data completeness varies across Egyptian districts. Missing facilities or sidewalk tags in OSM do not prove real-world absence.
