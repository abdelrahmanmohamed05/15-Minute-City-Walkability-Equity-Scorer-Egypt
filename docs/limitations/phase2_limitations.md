# Phase 2 Data Limitations & Methodological Caveats

1. **Uneven OpenStreetMap Completeness**:
   - OSM mapping density varies substantially across Greater Cairo and Qalyubia. Heliopolis has high road and POI mapping density, whereas `obour_city` (`EG1413`) has only 19 mapped POIs (0 in `education` and `public_transport`).
   - **Absence of a facility or tag in OSM does not prove real-world absence.**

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
