# Phase 2 Data Sources & Population Data Preparation

## 1. Administrative Boundaries

| Dataset | Source | License | Spatial Coverage | Reference Year / Version | Notes |
| --- | --- | --- | --- | --- | --- |
| `geoBoundaries-EGY-ADM2.geojson` | [geoBoundaries](https://www.geoboundaries.org/) | CC BY 4.0 | Egypt ADM2 (365 units) | v6 | Primary geometry source for `Misr al-Gadida`, `Nasr City`, `Madinat Nasr-2`, and `Abour`. |
| `egy_admin_boundaries.xlsx` | HDX / OCHA Common Operational Datasets (COD-AB), aligned with CAPMAS | CC BY-IGO | Egypt ADM0–ADM3 | v01 (valid from 2017-04-21) | Official Arabic names, P-codes (`EG0126`, `EG0127`, `EG0128`, `EG1413`), and reference area (`area_sqkm`). |
| OpenStreetMap Administrative Boundaries | OpenStreetMap / Nominatim | ODbL 1.0 | Global | Live query (2026-12-06) | Cross-check against geoBoundaries ADM2 polygons. |

### Pilot Area Boundary Definitions
1. **`nasr_city`** (`91.00 km²`): Union of `قسم أول مدينة نصر` (`EG0126`, 73.71 km²) and `قسم ثان مدينة نصر` (`EG0127`, 17.31 km²), Cairo Governorate.
2. **`heliopolis`** (`9.15 km²`): `قسم مصر الجديدة` (`EG0128`), Cairo Governorate. Excludes adjacent `قسم النزهة` (Al-Nozha).
3. **`obour_city`** (`16.93 km²`): `قسم العبور` (`EG1413`), Qalyubia Governorate. Represents the core administrative *Qism*, which is narrower than the full NUCA master-plan extent.
4. **`obour_city_nuca`** (`pending_boundary`): Placeholder configuration for the wider Obour City New Urban Communities Authority (NUCA) urban community boundary. Kept strictly separate from `obour_city` (`EG1413`) until an official GOPP/NUCA GIS boundary is verified.

---

## 2. OpenStreetMap (Pedestrian Network & POIs)

- **Source**: OpenStreetMap via Overpass API / OSMnx `2.2.0` (cached responses preserved under `cache/`).
- **Attribution**: `© OpenStreetMap contributors`.
- **License**: Open Database License (ODbL 1.0).
- **Extraction & Tag Retention**: Configured in `geospatial/config/osm_tags.yaml` and registered with `ox.settings.useful_tags_way` and `ox.settings.useful_tags_node` (`sidewalk`, `sidewalk:left/right/both`, `foot`, `footway`, `crossing`, `surface`, `smoothness`, `lit`, `width`, `incline`, `access`, `service`, `highway`, `name`).
- **Physical Road Length vs. Directed Graph**:
  - Directed `MultiDiGraph` (`data/processed/roads/*_walk.graphml`) is preserved for routing.
  - Physical road length and density are computed by converting the graph via `ox.convert.to_undirected(graph)` (collapsing reciprocal directed edges `(u, v)` and `(v, u)` while preserving one-way streets and distinct parallel segments) and measuring projected lengths in `EPSG:32636`.

---

## 3. Population Data Preparation & Ingestion Workflow

> **Policy**: No population values are fabricated, and governorate-level totals are **never** assigned to districts. Different reference years are **never** mixed without explicit documentation and temporal alignment notes.

### Candidate Sources & Metadata

| Source | Spatial Resolution | Reference Year | Geographic Coverage | Availability & License | Download Date | Limitations |
| --- | --- | --- | --- | --- | --- | --- |
| **CAPMAS Census** (Central Agency for Public Mobilization and Statistics) | ADM2 (`qism`) & ADM3 (`shiyakha`) | 2017 (full census); 2023–2025 estimates | All Egypt (`EG0126`, `EG0127`, `EG0128`, `EG1413`) | Official government tables (PDF/yearbooks); requires manual acquisition. | Pending | Not distributed as open bulk GIS tables; must match P-codes carefully (`nasr_city` = `EG0126` + `EG0127`). |
| **WorldPop** (Constrained / Unconstrained UN-adjusted) | ~100 m × 100 m (3 arc-sec) | 2020 | Egypt (national GeoTIFF) | Open download via [WorldPop Hub](https://hub.worldpop.org/) / HDX; CC BY 4.0. | Pending | Top-down dasymetric disaggregation of 2017/2006 projections; may lag rapid growth in Obour City. |
| **GHS-POP** (JRC Global Human Settlement Layer) | 100 m × 100 m | 2020 (and 2025/2030 epochs) | Global / Egypt | Open download via [GHSL](https://human-settlement.emergency.copernicus.eu/); CC BY 4.0. | Pending | Built-up surface allocation can place residential population in commercial/industrial zones if unmasked. |

### Documented Ingestion Workflow (for Phase 5 Preparation)
1. **CAPMAS Qism/Shiyakha Tables**:
   - Place raw CSV/XLSX extracts in `data/raw/population/capmas/` with a JSON sidecar recording source URL/publication, reference year, and download date.
   - Join strictly on verified P-codes (`EG0126` + `EG0127` for `nasr_city`; `EG0128` for `heliopolis`; `EG1413` for `obour_city`).
2. **WorldPop / GHS-POP Gridded Rasters**:
   - Store original national GeoTIFFs in `data/raw/population/worldpop/` or `data/raw/population/ghspop/` (gitignored) with download metadata.
   - Clip to verified `data/processed/boundaries/<area>.gpkg` polygons in `EPSG:32636` (or equal-area projection) and validate zonal sums against CAPMAS ADM2 totals when available.
   - Never mix 2017 CAPMAS counts with 2020/2025 gridded rasters in the same denominator without explicit adjustment/documentation.
