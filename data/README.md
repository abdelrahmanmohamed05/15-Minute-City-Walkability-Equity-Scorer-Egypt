# Data directory

This tree is reserved for inputs and derived spatial tables. The initial repository does not include datasets.

| Directory | Intended contents |
| --- | --- |
| `raw/osm` | OpenStreetMap extracts, such as protocol-buffer or XML dumps |
| `raw/population` | Census or gridded population tables |
| `raw/boundaries` | Administrative or neighborhood boundaries |
| `interim` | Cleaned extracts that are not yet analysis-ready |
| `processed` | Analysis tables, scores, and geometries produced by later pipelines |
| `external` | Reference files that come from outside the project pipelines |

Raw extracts, generated datasets, and database dumps are gitignored. Empty folders are kept with `.gitkeep`.

## Licensing & Attribution

The repository's MIT License applies to **source code only**, not external geospatial or statistical datasets:
- **OpenStreetMap**: `© OpenStreetMap contributors` (ODbL 1.0).
- **Administrative boundaries**: geoBoundaries (`CC BY 4.0`) and HDX COD-AB (`CC BY-IGO`).
- **Population datasets (pending Phase 5)**: Governed by their respective licenses (CAPMAS terms; WorldPop / GHS-POP `CC BY 4.0`). See [docs/data_sources/phase2_data_sources.md](../docs/data_sources/phase2_data_sources.md).
