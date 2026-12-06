# Exploratory Data Analysis: Obour City (`obour_city`)

- **Arabic Name**: مدينة العبور (قسم العبور)
- **Governorate**: Qalyubia
- **Admin Definition**: Official Egyptian ADM2 unit 'قسم العبور' (EG1413); cross-checked against OSM municipal boundary
- **Verified Area**: 16.93 km² (measured in `EPSG:32636`)

## 1. Pedestrian Road Network Statistics
- **Total Road Length**: 674.72 km
- **Road Network Density**: 39.85 km/km² (denominator: total administrative area)
- **Nodes**: 3,694 | **Edges**: 11,270
- **Connected Components**: 24 (largest component: 93.56% of nodes)
- **Isolated Nodes**: 0 | **Dead-End Nodes**: 226

### Sidewalk & Pedestrian Tag Coverage
- `sidewalk` present: 0 edges (0.0%)
- `foot` present: 0 edges (0.0%)
- `surface` present: 0 edges (0.0%)
- `lit` present: 0 edges (0.0%)

### Top Road Types (by length)
- `residential`: 423.17 km (7,470 edges)
- `tertiary`: 79.15 km (1,076 edges)
- `service`: 70.54 km (936 edges)
- `footway`: 46.56 km (1,292 edges)
- `secondary`: 36.72 km (238 edges)
- `unclassified`: 14.74 km (138 edges)
- `tertiary_link`: 2.50 km (76 edges)
- `secondary_link`: 1.34 km (44 edges)

## 2. POI Statistics
- **Total Deduplicated Facilities**: 19
- **Facility Density**: 1.12 POIs/km²
- **Duplicate OSM IDs Removed**: 0
- **Spatial Duplicates Merged**: 0
- **POIs Missing `name`**: 0 (0.0%)

### Counts by Category
- **healthcare**: 1 (0.06 / km²)
- **education**: 0 (0.00 / km²)
- **grocery**: 16 (0.95 / km²)
- **parks_recreation**: 2 (0.12 / km²)
- **public_transport**: 0 (0.00 / km²)

### Counts by Subcategory
- `supermarket`: 14
- `recreational_space`: 2
- `grocery_store`: 2
- `clinic`: 1

## 3. Visualizations
- Network Map: `data/reports/figures/obour_city_network_map.png`
- POI Map: `data/reports/figures/obour_city_poi_map.png`
- Category Map: `data/reports/figures/obour_city_poi_categories_map.png`
- Summary Charts: `data/reports/figures/obour_city_summary_charts.png`

> **Note**: OSM data completeness varies across Egyptian districts. Missing facilities or sidewalk tags in OSM do not prove real-world absence.
