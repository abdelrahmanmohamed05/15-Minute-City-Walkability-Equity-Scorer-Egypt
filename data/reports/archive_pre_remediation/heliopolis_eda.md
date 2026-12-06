# Exploratory Data Analysis: Heliopolis (Misr El Gedida) (`heliopolis`)

- **Arabic Name**: مصر الجديدة (قسم مصر الجديدة)
- **Governorate**: Cairo
- **Admin Definition**: Official Egyptian ADM2 unit 'قسم مصر الجديدة' (EG0128); excludes adjacent Al-Nozha Qism
- **Verified Area**: 9.15 km² (measured in `EPSG:32636`)

## 1. Pedestrian Road Network Statistics
- **Total Road Length**: 444.67 km
- **Road Network Density**: 48.57 km/km² (denominator: total administrative area)
- **Nodes**: 3,137 | **Edges**: 9,100
- **Connected Components**: 17 (largest component: 95.15% of nodes)
- **Isolated Nodes**: 0 | **Dead-End Nodes**: 335

### Sidewalk & Pedestrian Tag Coverage
- `sidewalk` present: 0 edges (0.0%)
- `foot` present: 0 edges (0.0%)
- `surface` present: 0 edges (0.0%)
- `lit` present: 0 edges (0.0%)

### Top Road Types (by length)
- `residential`: 213.32 km (3,168 edges)
- `primary`: 55.03 km (1,400 edges)
- `footway`: 51.58 km (2,092 edges)
- `service`: 49.86 km (964 edges)
- `tertiary`: 45.60 km (730 edges)
- `secondary`: 24.21 km (644 edges)
- `primary_link`: 2.51 km (44 edges)
- `secondary_link`: 1.28 km (28 edges)
- `tertiary_link`: 0.71 km (24 edges)
- `unclassified`: 0.42 km (2 edges)

## 2. POI Statistics
- **Total Deduplicated Facilities**: 218
- **Facility Density**: 23.81 POIs/km²
- **Duplicate OSM IDs Removed**: 0
- **Spatial Duplicates Merged**: 36
- **POIs Missing `name`**: 81 (37.16%)

### Counts by Category
- **healthcare**: 50 (5.46 / km²)
- **education**: 26 (2.84 / km²)
- **grocery**: 46 (5.02 / km²)
- **parks_recreation**: 82 (8.96 / km²)
- **public_transport**: 14 (1.53 / km²)

### Counts by Subcategory
- `garden`: 44
- `supermarket`: 41
- `school`: 25
- `recreational_space`: 25
- `pharmacy`: 19
- `clinic`: 17
- `hospital`: 14
- `park`: 8
- `bus_station`: 6
- `playground`: 5
- `bus_stop`: 4
- `metro_station`: 4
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
