# Pre-Phase 5 Repository Cleanup Audit

**Audit Date**: 2026-12-07  
**Scope**: Read-only inspection prior to Phase 5 (Spatial Equity Analysis).

---

## Findings

| # | Area | File Path(s) | Severity | Finding | Recommended Action |
| --- | --- | --- | --- | --- | --- |
| 1 | Outdated README & Phase Status | `README.md` | High | Still states Phase 3 is current status, claims Phase 4 walkability scoring is not implemented, lists `geospatial/` and `docs/` as empty/placeholder, and omits Phase 4 pipeline/modules. | Update `README.md` to mark Phases 1–3 Completed, Phase 4 Implemented, Phase 5 Not Started, Phases 6–7 Planned, and document actual modules. |
| 2 | Tracked Runtime Cache | `cache/`, `.gitignore` | High | `cache/` contains 61 OSMnx/Overpass HTTP JSON files (`25.93 MB`) currently tracked by Git (`git ls-files cache`), and `/cache/` is missing from `.gitignore`. | Add `/cache/` to `.gitignore`, preserve local `cache/` files, and do not rewrite Git history. |
| 3 | Study Area Status Consistency | `geospatial/config/study_areas.yaml` | Medium | `nasr_city` and `heliopolis` still have `collection_status: "pending"` while `obour_city` has `"verified"` and `obour_city_nuca` has `"pending_boundary"`. | Update `nasr_city` and `heliopolis` to `collection_status: "verified"` without altering boundaries, IDs, or `obour_city_nuca`. |
| 4 | Duplicate Methodology Doc | `docs/phase4_methodology.md`, `data/reports/phase4/phase4_methodology.md` | Low | `data/reports/phase4/phase4_methodology.md` is an exact duplicate of `docs/phase4_methodology.md`. | Keep `docs/phase4_methodology.md` as canonical; replace `data/reports/phase4/phase4_methodology.md` with a concise pointer to `docs/phase4_methodology.md`. |
| 5 | Data Licensing & Attribution | `README.md`, `data/README.md`, `docs/data_sources/phase2_data_sources.md` | Medium | `README.md` License section only states MIT without distinguishing OSM ODbL 1.0, geoBoundaries CC BY 4.0, HDX COD-AB CC BY-IGO, and external population datasets (CAPMAS, WorldPop, GHS-POP). | Clarify source-code (MIT) vs. OSM/boundary/population data licenses in `README.md` and `data/README.md`. |
| 6 | Phase 2–4 Output Integrity | `data/processed/**`, `data/raw/**`, `geospatial/scoring/**` | Info | All Phase 2–4 datasets and analytical code are complete and verified. | Preserve all Phase 2–4 datasets and analytical code untouched. |
