# Data Limitations & Methodological Caveats

1. **Uneven OpenStreetMap Completeness**:
   - OSM mapping density varies substantially across Greater Cairo and Qalyubia. Heliopolis has high road and POI mapping density, whereas `obour_city` (`EG1413`) has only 23 mapped POIs across 4 of 5 categories (0 in `public_transport`; `education` was 0 until the 2026-12-12 re-pull returned 4 schools).
   - **Absence of a facility or tag in OSM does not prove real-world absence.** A category count of 0 can equally mean "not mapped" or "mapped outside the district boundary" — see point 7.
   - **Unmapped categories are reported as "Not enough data", not zero.** The API derives `sparse_categories` for an area (a category whose mapped POI count in the served snapping report is 0), and the UI shows no value, no progress bar and no rank for those categories.
   - **Public transport in `obour_city`:** buses and minibuses run there, but their stops are not yet on open maps. Public transport is therefore not counted for that city, and no values have been estimated.
   - The overall scores are unchanged by this presentation rule: a sparse category still contributes no counted places to the aggregate accessibility figures.

2. **Pedestrian Attribute Gaps (Missing != Negative)**:
   - Missing `sidewalk`, `foot`, `surface`, or `lit` tags on OSM ways are **not** equivalent to `sidewalk=no` or `lit=no`. Validation and EDA reports explicitly separate missing tags from explicit negative tag values.
   - Road connectivity reflects topological street/path connectivity rather than verified sidewalk quality, shade, or pedestrian safety.

3. **Administrative vs. Urban Community Boundaries (`obour_city` vs. `obour_city_nuca`)**:
   - `obour_city` (`EG1413`, 16.93 km²) represents the official ADM2 *Qism Al Obour*, which is narrower than the full NUCA master-plan extent of Obour City.
   - `obour_city_nuca` is registered as `pending_boundary` and kept strictly separate until an official GOPP/NUCA GIS boundary is verified.

4. **Conservative POI Deduplication**:
   - Only confirmed same-OSM-ID and same-name nearby facilities are automatically merged.
   - Uncertain nearby pairs (both unnamed, or one named and one unnamed) are **preserved** and flagged (`duplicate_candidate=True`) in `data/processed/pois/*_pois.gpkg` and listed in `data/reports/*_poi_dedup_audit.md` for manual review.

5. **Physical Road Length vs. Directed Graph**:
   - Physical road length and density are computed on the undirected physical street network (`ox.convert.to_undirected`), collapsing reciprocal directed edges while preserving one-way streets and parallel segments. Directed edge length is reported separately for routing diagnostics only.

6. **Scope Boundary**:
   - Phase 2 excludes 5/10/15-minute isochrones, network distance accessibility, composite walkability scoring, and equity analysis.

7. **Edge-Straddling Facilities at the Administrative Boundary (`obour_city`)**:
   - The official membership rule is **POI centroid inside the verified polygon**. A facility whose footprint crosses the administrative edge but whose centroid falls outside is therefore **not counted**, even when a meaningful share of its footprint — and its real catchment — lies inside the district.
   - Documented case: **The Continental School of Cairo** (`way/1593680961`, `amenity=school`, footprint 15,293 m²). Its centroid lies **55.5 m outside** the `قسم العبور` boundary and **9.7% of its footprint** is inside; it is excluded from the served result. The raw archive retains the feature and `data/raw/osm/obour_city/download_metadata.json` records the rule and the exclusion with geometry.
   - Consequence: some category access figures are **conservative**. Re-including this one school raises education access within 15 min from **35.94% to 40.09%** of valid origins (population-weighted 36.79% → 40.80%) and lowers the zero-access share from **18.51% to 17.59%**; the district average accessibility score rises by 0.27 points (12.214 → 12.485). The variant is stored outside the API surface at `data/processed/sensitivity/obour_city_continental/` and documented in `data/reports/quality/obour_city_continental_sensitivity.md`.
   - The same geometric ambiguity applies to any large-footprint facility (campuses, hospitals, industrial sites, malls) near any of the study-area boundaries. No systematic audit of edge-straddling features has been performed for `heliopolis` or `nasr_city`, and the official rule is **not** replaced by a polygon-share rule.

8. **Collection Vintage Differs Between Areas**:
   - `obour_city` was re-collected on **2026-12-12** (OSM vintage `2026-12-12T16:07:01Z`) under the widened `education` tag rules and includes local OSM edits made before that date. `heliopolis` and `nasr_city` outputs are from the **2026-12-07** run.
   - The two vintages therefore apply slightly different category rules — notably `building=school` / `building=kindergarten` footprints without an `amenity` tag, which the 2026-12-07 runs did not yet include. The expected effect on cross-area comparison is small but has **not been re-measured**; treat cross-area category counts as comparable in definition, not in collection date.

9. **Known Open Item — `nasr_city` Network Count Mismatch**:
   - `tests/test_data_preparation.py::test_report_to_dataset_consistency` currently fails for `nasr_city`: the EDA report declares **64,946** directed edges, while the rebuilt local network (`data/processed/roads/nasr_city_roads.gpkg` and `nasr_city_walk.graphml`) contains **64,944**.
   - The two-edge difference predates the `obour_city` re-run and is not caused by it. It needs a decision (regenerate the `nasr_city` EDA figures from the current network, or restore the network the EDA was computed from); the test and the `nasr_city` outputs were deliberately left unchanged.

10. **Optional City Assistant — Availability and Wording**:
   - The assistant is an optional convenience layer over the same served artifacts. It runs on a third-party language model through a free-tier API, so it **may be unavailable** — switched off on a deployment, rate-limited, or answering "The assistant is busy, please try again in a minute" — without any effect on the walkability, accessibility, equity, simulator or ML results.
   - It may only restate numbers its six read-only tools returned for that request. Every number in an answer is checked against those tool results; an answer that cannot be grounded is replaced by *"I can't answer that reliably from the available data"* rather than shown.
   - For a sparse category (for example `public_transport` in `obour_city`) it says the facilities are not on open maps yet and never that residents have no access to them. What-if answers are labelled estimates, and a simulated category with no mapped services is presented as a hypothetical.
   - Questions leave this deployment and are sent to the configured model provider; no personal data is requested or forwarded. Per-IP rate limits and a short-lived answer cache keep usage inside free-tier quotas, so repeated questions are answered from cache where possible.
