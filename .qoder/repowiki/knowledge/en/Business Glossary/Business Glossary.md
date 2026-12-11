---
kind: business_term
name: Business Glossary
category: business_term
scope:
    - '**'
---

### Walkability
- Definition：The composite 0–100 score combining Accessibility (40%), Street Connectivity (20%), Service Diversity (20%), and Network Density (20%), reported with a grade band (Excellent ≥80, Good ≥65, Fair ≥50, Poor ≥35, Very poor below).
- Aliases：walkability score

### Access to daily needs
- Definition：The accessibility metric measuring how many everyday places (schools, healthcare, food, parks, transport) can be reached within 5, 10, or 15 minutes of walking.
- Aliases：accessibility score

### Residents with no services within a 15-minute walk
- Definition：Zero-access population — residents whose origin has no reachable POIs within a 15-minute walk.
- Aliases：zero-access population

### Residents with limited access
- Definition：Low-accessibility population — residents who have some reach but insufficient access to daily services.
- Aliases：low-accessibility population

### Fairness of access
- Definition：The equity dimension expressed as a Gini-based label (Fair / Uneven / Very uneven); raw coefficients (Gini, Theil T, Atkinson ε=0.5) and Lorenz curves are internal diagnostics.
- Aliases：equity、spatial inequality

### Areas with limited access
- Definition：The underserved map layer highlighting neighborhoods where residents lack sufficient walking access to daily services.
- Aliases：underserved layer

### Neighborhood types
- Definition：Cluster-derived categories shown to users (renamed from ML clusters), each given a human name derived deterministically from average dimension values, a color, a one-sentence description, and "% of the city"; noise points are hidden.
- Aliases：clusters、ML insights、neighborhood profiles

### What shapes walkability here
- Definition：The explainability view showing the top 3–4 factors (Access to services, Street connectivity, Variety of services, Street density) as simple bars without raw SHAP/importance numbers.
- Aliases：explainability、feature importance

### Study area
- Definition：A pilot Egyptian locality analyzed by the pipeline; current examples are `nasr_city`, `heliopolis`, and `obour_city`, with `obour_city_nuca` held as `pending_boundary` because its boundary is unavailable.
- Aliases：area、pilot area

### Qism
- Definition：An Egyptian administrative subdivision level used as the geographic unit for boundary and population analysis (e.g., `EG1413` Qism for Obour City).
- Aliases：qism/shiyakha

### ADM2
- Definition：Second-level administrative units from geoBoundaries EGY used as the primary boundary reference, cross-referenced with HDX/OCHA COD-AB.
- Aliases：administrative boundaries、EGY ADM2

### POI
- Definition：Points of interest — categorized destinations such as schools, healthcare, food, parks, and transport, collected from OpenStreetMap and snapped to the pedestrian network.
- Aliases：places、services

### Voronoi allocation
- Definition：Area-weighted Voronoi catchments used to assign WorldPop 2020 population to origins, preserving unassigned population separately.
- Aliases：population allocation、Voronoi

### Isochrone
- Definition：Network-derived walking isochrones representing the area reachable within a given walking time (5/10/15 minutes).
- Aliases：walking isochrones

### Origin
- Definition：A 250 m grid cell serving as the starting point for shortest-path accessibility computation.
- Aliases：origin points

### Data quality warning codes
- Definition：Backend codes such as `POPULATION_MODELED_2020`, `OSM_SIDEWALK_TAGS_MISSING`, `*_OSM_SPARSITY`, `VORONOI_UNASSIGNED_POPULATION`, `UNSNAPPED_POIS_EXCLUDED`, and `ISOCHRONE_ORIGIN_SAMPLE` that drive the user-facing "About this data" disclosure.
- Aliases：warning codes、quality codes
