# Phase 7.4 — Dedicated Accessibility, Equity & Reports Pages Implementation Plan

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt  
**Scope:** `/accessibility`, `/equity`, `/reports` + Phase 7.3 minor audit remediations

---

## 1. Endpoint-to-Component Metric Mapping

### `/accessibility` (`frontend/features/accessibility/AccessibilityClient.tsx`)
Consumes `useAccessibility(areaId)` (`GET /api/v1/areas/{area_id}/accessibility`) and `useAreaOverview(areaId)` (for `area` header metadata):
- **KPIs**: `walking_speed_kmh` (`4.8 km/h`), `valid_origins / total_origins`, `origins_with_no_reachable_services`, `avg_reachable_pois_cumulative["5m" | "10m" | "15m"]`.
- **Cumulative Chart**: `CumulativeAccessibilityChart` (`5m`, `10m`, `15m`) with explicit cumulative-threshold explanation.
- **Category Comparison Chart & Table**: `by_category` (`healthcare`, `education`, `grocery`, `parks_recreation`, `public_transport`) -> `pct_origins_with_access`, `median_nearest_time_min` (preserving `null` as `Unavailable`), `mean_reachable_15m`.
- **Snapping & Sensitivity Cards**: `poi_snapping_summary` (`total_pois`, `snapped_pois`, `unsnapped_pois`, `mean_snap_distance_m`) and `sensitivity_excluding_duplicate_candidates` (`pois_included`, `pois_excluded_as_candidates`, `avg_reachable_pois`).
- **Spatial Link**: Direct link to `/city-explorer?area={area_id}`.

### `/equity` (`frontend/features/equity/EquityClient.tsx`)
Consumes `useEquity(areaId)` (`GET /api/v1/areas/{area_id}/equity`) and `useAreaOverview(areaId)`:
- **KPIs**: `population_weighted_accessibility_score`, `zero_access_population` & `zero_access_population_pct`, `low_accessibility_population_pct`, `gini_accessibility_score`, `atkinson_eps_0_5`, `atkinson_eps_1_0`.
- **Theil Separation**: `standard_theil_t` (full population denominator, `0 * ln(0) = 0`) vs `theil_positive_access_only` (positive-access `v_i > 0` diagnostic) in separate cards with explicit definitions.
- **Quantile Gap Chart**: `quantile_gap_accessibility_20pct` (`bottom_mean`, `top_mean`, `abs_gap`, `top_to_bottom_ratio`).
- **Population Coverage & Underserved Scenarios**: `population_coverage` (`5m`, `10m`, `15m` -> `pct_with_ge_1_poi`, `pct_with_ge_target_pois`, `pop_without_access`) and `underserved_scenarios` (`zero_access_15m`, `below_minimum_service_target`, `low_accessibility_score`, `low_walkability_and_poor_access`).
- **Limitations Panel**: WorldPop 2020 modeled estimates, area-weighted Voronoi catchments, unassigned population (`unassigned_population`, `unassigned_population_pct`) excluded from valid denominator, Euclidean barrier caveat, and OSM completeness caveat.

### `/reports` (`frontend/features/reports/ReportsClient.tsx`)
Consumes `useAreaOverviewsComparison` (`GET /api/v1/areas/{area_id}/overview`), `useWalkability`, `useAccessibility`, `useEquity`, and `useSelectedArea`:
- **Three-Area Comparison Table**: `nasr_city`, `heliopolis`, `obour_city` (plus `obour_city_nuca` pending row), failing independently per area. Fields: `admin_definition`, `mean_walkability_score`, `score_completeness_pct`, `avg_reachable_pois_cumulative["15m"]`, `population_weighted_walkability_score`, `population_weighted_accessibility_score`, `zero_access_population_pct`, `gini_accessibility_score`, `standard_theil_t`, `theil_positive_access_only`, `dimension_averages.network_density`.
- **Selected-Area Printable Report**: Study-area definition, walkability, accessibility, equity, `DataQualityBanner`, methodology & data sources summary, generation timestamp, and `window.print()` print button (`print:hidden` controls, `@media print` styling).

---

## 2. Phase 7.3 Minor Audit Remediations

1. `WalkabilityMap.tsx`: Decouple `showBoundary` visibility update from `map.fitBounds()` so toggling boundary visibility does not unexpectedly re-center the viewport.
2. `WalkabilityMap.tsx`: Clear `basemapError` on `sourcedata` when external tiles recover.
3. `city-explorer.test.tsx`: Wait for `SiteHeader` health badge resolution inside the Browser Back test to eliminate React `act(...)` warnings.
