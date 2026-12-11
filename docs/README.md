# Documentation index

All written documentation lives here, grouped by topic rather than by the phase number. Each document is a plain Markdown file with its own scope note, version line and reproduction commands, so it can be read on its own.

| Folder | Purpose | Documents |
| --- | --- | --- |
| `methodology/` | How inputs were sourced and how each analytical stage is computed | [Phase 2 data sources](methodology/phase2_data_sources.md) · [Phase 3 accessibility & isochrones](methodology/phase3_methodology.md) · [Phase 4 walkability scoring](methodology/phase4_methodology.md) · [Phase 5 equity](methodology/phase5_methodology.md) |
| `limitations/` | Known gaps that qualify the results | [Phase 2 data limitations](limitations/phase2_limitations.md) |
| `api/` | HTTP contract of the read-only backend | [Phase 6 API reference](api/phase6_api_documentation.md) |
| `frontend/` | Interface architecture and delivery reports | [Phase 7.1 architecture plan](frontend/phase7_1_frontend_architecture_plan.md) · [Phase 7.2 report](frontend/phase7_2_implementation_report.md) · [Phase 7.3 plan](frontend/phase7_3_implementation_plan.md) / [report](frontend/phase7_3_implementation_report.md) · [Phase 7.4 plan](frontend/phase7_4_implementation_plan.md) / [report](frontend/phase7_4_implementation_report.md) · [Phase 7.8 Next.js 16 migration](frontend/phase7_8_next16_migration_report.md) |
| `ml/` | Exploratory ML programme: readiness, features, clustering, explainability, feasibility | [Phase 8.0 readiness audit](ml/phase8_0_ml_readiness_audit.md) · [Phase 8.1 feature matrix](ml/phase8_1_feature_matrix.md) · [Phase 8.2 feature quality](ml/phase8_2_feature_quality_analysis.md) · [Phase 8.3 validation design](ml/phase8_3_spatial_validation_design.md) · [Phase 8.3.1 gap audit](ml/phase8_3_1_spatial_gap_consolidated_audit.md) / [remediation](ml/phase8_3_1_spatial_gap_remediation.md) · [Phase 8.4 clustering](ml/phase8_4_clustering_implementation.md) · [Phase 8.5 validation](ml/phase8_5_clustering_validation.md) · [Phase 8.6 explainability](ml/phase8_6_explainability.md) · [Phase 8.7 supervised feasibility](ml/phase8_7_supervised_feasibility.md) |

## Reading order

1. **New to the project** — start with the repository [README](../README.md), then `methodology/phase3_methodology.md` and `methodology/phase4_methodology.md` to see how the walkability score is built.
2. **Using the interface or the API** — `api/phase6_api_documentation.md` lists every endpoint, its artifact source and its schema; `frontend/phase7_1_frontend_architecture_plan.md` explains how the pages consume it.
3. **Interpreting the numbers** — `limitations/phase2_limitations.md` and the "Data limitations" section of the root README state what the data cannot support.
4. **Extending the analysis** — `ml/` documents the feature matrix, the clustering results and the supervised-feasibility verdict, including what is explicitly out of scope.

## Conventions

- Documents are historical records: a report keeps the numbers it was written with, and the root README carries the current status.
- Paths are written relative to the repository root (`docs/methodology/...`, `data/processed/...`) so they can be copied into a shell.
- Generated reports, figures and per-area JSON stay under `data/reports/`; only curated prose belongs in `docs/`.
