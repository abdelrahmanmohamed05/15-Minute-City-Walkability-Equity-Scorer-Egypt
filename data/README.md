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

Raw extracts, generated datasets, and database dumps are gitignored. Empty folders are kept with `.gitkeep`. Add a data dictionary in `docs/data_sources` before sharing any derived file.
