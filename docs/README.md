# Documentation index

All written documentation lives here, grouped by topic rather than by the order it was produced. Each document is a plain Markdown file with its own scope note, version line and reproduction commands, so it can be read on its own.

| Folder | Purpose | Documents |
| --- | --- | --- |
| `methodology/` | How inputs were sourced and how each analytical stage is computed | [Data sources](methodology/data_sources.md) · [Accessibility & isochrones](methodology/accessibility_and_isochrones.md) · [Walkability scoring](methodology/walkability_scoring.md) · [Equity analysis](methodology/equity_analysis.md) |
| `limitations/` | Known gaps that qualify the results | [Data limitations](limitations/data_limitations.md) |
| `api/` | HTTP contract of the read-only backend | [REST API reference](api/rest_api_reference.md) |
| `frontend/` | Interface architecture and delivery reports | [Architecture plan](frontend/architecture_plan.md) · [Shared client & dashboard report](frontend/shared_client_and_dashboard.md) · [City Explorer plan](frontend/city_explorer_plan.md) / [report](frontend/city_explorer_report.md) · [Analytics pages plan](frontend/analytics_pages_plan.md) / [report](frontend/analytics_pages_report.md) · [Next.js 16 migration](frontend/nextjs16_migration.md) |
| `ml/` | Exploratory ML programme: readiness, features, clustering, explainability, feasibility | [Readiness audit](ml/readiness_audit.md) · [Feature matrix](ml/feature_matrix.md) · [Feature quality](ml/feature_quality.md) · [Spatial validation design](ml/spatial_validation_design.md) · [Spatial gap audit](ml/spatial_gap_audit.md) / [remediation](ml/spatial_gap_remediation.md) · [Clustering](ml/clustering.md) · [Clustering validation](ml/clustering_validation.md) · [Explainability](ml/explainability.md) · [Supervised feasibility](ml/supervised_feasibility.md) |

## Reading order

1. **New to the project** — start with the repository [README](../README.md), then `methodology/accessibility_and_isochrones.md` and `methodology/walkability_scoring.md` to see how the walkability score is built.
2. **Using the interface or the API** — `api/rest_api_reference.md` lists every endpoint, its artifact source and its schema; `frontend/architecture_plan.md` explains how the pages consume it.
3. **Interpreting the numbers** — `limitations/data_limitations.md` and the "Data limitations" section of the root README state what the data cannot support.
4. **Extending the analysis** — `ml/` documents the feature matrix, the clustering results and the supervised-feasibility verdict, including what is explicitly out of scope.

## Conventions

- Documents are historical records: a report keeps the numbers it was written with, and the root README carries the current status.
- Paths are written relative to the repository root (`docs/methodology/...`, `data/processed/...`) so they can be copied into a shell.
- Generated reports, figures and per-area JSON stay under `data/reports/`; only curated prose belongs in `docs/`.
