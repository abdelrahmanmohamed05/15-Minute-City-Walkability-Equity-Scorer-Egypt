# Data directory

This tree holds the geospatial inputs and the exact artifacts the web application serves. The served artifacts, the reference boundary extract and the clipped population rasters are tracked in Git so that a fresh clone runs the interface without re-running the pipeline; the large raw downloads stay local and the regenerable pipeline intermediates are not kept at all.

| Directory | Contents | Committed |
| --- | --- | --- |
| `raw/` | OSM protocol-buffer/XML extracts, WorldPop rasters, original boundary downloads | no (size and upstream terms) |
| `external/` | `geoBoundaries-EGY-ADM2.geojson` reference extract + the ADM table workbook used for boundary verification | yes |
| `interim/` | Population clipped to each study-area boundary (`population/{area}_population_clipped.gpkg`) | yes |
| `processed/` | Analysis tables, scores, geometries and ML bundles produced by the pipelines | the served subset only |
| `reports/` | Per-analysis reports, audits, logs and figures | yes |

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
| `processed/ml/manifests/*.json` + `processed/ml/{clusters,validation,explainability,feasibility}` | 167 files | `/ml/availability|clusters|explainability|validation`, `/ml/supervised-feasibility` |
| `reports/accessibility/{area}_snapping_report.json` (+ the rest of `reports/` as project evidence) | 90 files | `/overview`, `/accessibility` |

Input data that ships with the repository (5 files, ~12.5 MB): `external/geoboundaries/geoBoundaries-EGY-ADM2.geojson` with `external/egy_admin_boundaries.xlsx`, and `interim/population/{area}_population_clipped.gpkg`.

`reports/` is organised by analysis: `accessibility/`, `walkability/`, `equity/`, `api/`, `ml/` (pipeline runs), plus `eda/`, `validation/`, `quality/`, `cross_area/`, `logs/` and `figures/`.

**Local inputs, never committed:** `raw/` (OSM extracts, WorldPop rasters, original boundary downloads).

**Not kept (regenerate by re-running the pipeline):** `processed/roads/`, `processed/pedestrian_networks/`, `processed/snapped_pois/`, the ML feature matrix at the `processed/ml/` root and `processed/ml/feature_quality` / `processed/ml/spatial_validation*`. The CSV / GeoPackage duplicates the API does not read were removed as well.

## Licensing & Attribution

The repository's MIT License applies to **source code only**, not external geospatial or statistical datasets:
- **OpenStreetMap**: `© OpenStreetMap contributors` (ODbL 1.0).
- **Administrative boundaries**: geoBoundaries (`CC BY 4.0`) and HDX COD-AB (`CC BY-IGO`).
- **Population datasets (population allocation pending)**: Governed by their respective licenses (CAPMAS terms; WorldPop / GHS-POP `CC BY 4.0`). See [docs/methodology/data_sources.md](../docs/methodology/data_sources.md).
