# Documentation index

All written documentation lives here, grouped by topic rather than by the phase number. Each document is a plain Markdown file with its own scope note, version line and reproduction commands, so it can be read on its own.

| Folder | Purpose | Documents |
| --- | --- | --- |
| `methodology/` | How inputs were sourced and how each analytical stage is computed | [Phase 2 data sources](methodology/data_sources.md) · [Phase 3 accessibility & isochrones](methodology/accessibility_and_isochrones.md) · [Phase 4 walkability scoring](methodology/walkability_scoring.md) · [Phase 5 equity](methodology/equity_analysis.md) |
| `limitations/` | Known gaps that qualify the results | [Phase 2 data limitations](limitations/data_limitations.md) |
| `api/` | HTTP contract of the read-only backend | [Phase 6 API reference](api/rest_api_reference.md) |
| `frontend/` | Interface architecture and delivery reports | [Phase 7.1 architecture plan](frontend/architecture_plan.md) · [Phase 7.2 report](frontend/shared_client_and_dashboard.md) · [Phase 7.3 plan](frontend/city_explorer_plan.md) / [report](frontend/city_explorer_report.md) · [Phase 7.4 plan](frontend/analytics_pages_plan.md) / [report](frontend/analytics_pages_report.md) · [Phase 7.8 Next.js 16 migration](frontend/nextjs16_migration.md) |
| `ml/` | Exploratory ML programme: readiness, features, clustering, explainability, feasibility | [Phase 8.0 readiness audit](ml/readiness_audit.md) · [Phase 8.1 feature matrix](ml/feature_matrix.md) · [Phase 8.2 feature quality](ml/feature_quality.md) · [Phase 8.3 validation design](ml/spatial_validation_design.md) · [Phase 8.3.1 gap audit](ml/spatial_gap_audit.md) / [remediation](ml/spatial_gap_remediation.md) · [Phase 8.4 clustering](ml/clustering.md) · [Phase 8.5 validation](ml/clustering_validation.md) · [Phase 8.6 explainability](ml/explainability.md) · [Phase 8.7 supervised feasibility](ml/supervised_feasibility.md) |

## Reading order

1. **New to the project** — start with the repository [README](../README.md), then `methodology/accessibility_and_isochrones.md` and `methodology/walkability_scoring.md` to see how the walkability score is built.
2. **Using the interface or the API** — `api/rest_api_reference.md` lists every endpoint, its artifact source and its schema; `frontend/architecture_plan.md` explains how the pages consume it.
3. **Interpreting the numbers** — `limitations/data_limitations.md` and the "Data limitations" section of the root README state what the data cannot support.
4. **Extending the analysis** — `ml/` documents the feature matrix, the clustering results and the supervised-feasibility verdict, including what is explicitly out of scope.

## Conventions

- Documents are historical records: a report keeps the numbers it was written with, and the root README carries the current status.
- Paths are written relative to the repository root (`docs/methodology/...`, `data/processed/...`) so they can be copied into a shell.
- Generated reports, figures and per-area JSON stay under `data/reports/`; only curated prose belongs in `docs/`.
