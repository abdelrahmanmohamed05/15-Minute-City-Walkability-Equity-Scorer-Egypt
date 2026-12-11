# Data directory

This tree holds the geospatial inputs and the exact artifacts the web application serves. The served artifacts are tracked in Git so that a fresh clone runs the interface without re-running the pipeline; the raw inputs stay local and the regenerable pipeline intermediates are not kept at all.

| Directory | Intended contents |
| --- | --- |
| `raw/osm` | OpenStreetMap extracts, such as protocol-buffer or XML dumps |
| `raw/population` | Census or gridded population tables |
| `raw/boundaries` | Administrative or neighborhood boundaries |
| `interim` | Cleaned extracts that are not yet analysis-ready |
| `processed` | Analysis tables, scores, and geometries produced by later pipelines |
| `external` | Reference files that come from outside the project pipelines |

**Tracked in Git — this is exactly what the API reads (206 files, ~103 MB):**

| Path | Files per area | Read by |
| --- | --- | --- |
| `processed/boundaries/{area}.geojson` + `{area}_metadata.json` | 2 | `/areas`, `/overview`, `layers/boundary` |
| `processed/pois/{area}_pois.geojson` | 1 | `layers/pois` |
| `processed/origins/{area}_origins.gpkg` | 1 | `layers/origins` |
| `processed/accessibility/{area}_accessibility.gpkg` + `_summary.json` | 2 | `/accessibility`, `layers/accessibility` |
| `processed/isochrones/{area}_isochrones.geojson` + `_isochrone_summary.json` | 2 | `layers/isochrones` |
| `processed/walkability/{area}_walkability_scores.gpkg` + `_walkability_summary.json` | 2 | `/walkability`, `layers/walkability` |
| `processed/population/{area}_population_by_origin.gpkg` | 1 | `layers/population` |
| `processed/equity/{area}_underserved_population.gpkg` + `_equity_summary.json` | 2 | `/equity`, `layers/underserved` |
| `processed/ml/manifests/*.json` + `processed/ml/phase8_4` … `phase8_7` | 167 files | `/ml/availability|clusters|explainability|validation`, `/ml/supervised-feasibility` |
| `reports/phase3/{area}_snapping_report.json` (+ the rest of `reports/` as project evidence) | 90 files | `/overview`, `/accessibility` |

**Local inputs, never committed:** `raw/` (OSM extracts, WorldPop rasters, original boundaries), `interim/`, `external/`.

**Not kept (regenerate by re-running the pipeline):** `processed/roads/`, `processed/pedestrian_networks/`, `processed/snapped_pois/`, the Phase 8.1 feature matrix at the `processed/ml/` root and `processed/ml/phase8_2` … `phase8_3*`. The CSV / GeoPackage duplicates the API does not read were removed as well.

## Licensing & Attribution

The repository's MIT License applies to **source code only**, not external geospatial or statistical datasets:
- **OpenStreetMap**: `© OpenStreetMap contributors` (ODbL 1.0).
- **Administrative boundaries**: geoBoundaries (`CC BY 4.0`) and HDX COD-AB (`CC BY-IGO`).
- **Population datasets (pending Phase 5)**: Governed by their respective licenses (CAPMAS terms; WorldPop / GHS-POP `CC BY 4.0`). See [docs/methodology/phase2_data_sources.md](../docs/methodology/phase2_data_sources.md).
