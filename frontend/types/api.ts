/**
 * Strict TypeScript contracts mirroring Phase 6/6.1 FastAPI Pydantic schemas.
 * Nullable fields preserve backend `null` values and are never coerced to 0.
 */

export type WarningSeverity = "info" | "warning" | "high";

export type ErrorResponse = {
  error_code: string;
  message: string;
  detail: string | null;
};

export type DataQualityWarning = {
  code: string;
  severity: WarningSeverity;
  message: string;
  affected_area: string | null;
  affected_metric: string | null;
};

export type DatasetAvailability = {
  boundaries: boolean;
  accessibility: boolean;
  walkability: boolean;
  equity: boolean;
  isochrones: boolean;
};

export type HealthResponse = {
  status: string;
  service: string;
  version: string;
  environment: string;
  datasets_accessible: boolean;
  active_areas_ready: string[];
  missing_datasets: string[];
};

export type AreaSummary = {
  area_id: string;
  name: string;
  arabic_name: string;
  governorate: string;
  country: string;
  admin_level: string;
  admin_definition: string;
  source_pcodes: string[];
  boundary_status: string;
  is_active: boolean;
  area_sqkm: number | null;
  data_availability: DatasetAvailability;
};

export type AreaListResponse = {
  count: number;
  areas: AreaSummary[];
};

export type SpatialLayerMetadata = {
  layer_name: string;
  description: string;
  geometry_type: string;
  crs: string;
  feature_count: number | null;
  available: boolean;
};

export type SpatialLayerListResponse = {
  area_id: string;
  layers: SpatialLayerMetadata[];
};

export type InfrastructureDiagnostic = {
  sidewalk_observed_pct?: number | null;
  surface_observed_pct?: number | null;
  crossing_observed_pct?: number | null;
  lit_observed_pct?: number | null;
  [key: string]: number | string | boolean | null | undefined;
};

export type WalkabilityResponse = {
  area_id: string;
  name: string;
  governorate: string;
  unit: string;
  total_origins: number;
  complete_score_origins: number;
  incomplete_score_origins: number;
  score_completeness_pct: number;
  mean_walkability_score: number | null;
  median_walkability_score: number | null;
  std_walkability_score: number | null;
  min_walkability_score: number | null;
  max_walkability_score: number | null;
  dimension_averages: Record<string, number | null>;
  classification_distribution: Record<string, number>;
  dimension_weights: Record<string, number>;
  infrastructure_excluded_from_composite: boolean;
  infrastructure_diagnostic: InfrastructureDiagnostic;
  warnings: DataQualityWarning[];
};

export type CategoryAccessibilityMetrics = {
  pct_origins_with_access?: number;
  median_nearest_time_min?: number | null;
  mean_reachable_15m?: number;
  [key: string]: number | string | null | undefined;
};

export type PoiSnappingSummary = {
  total_pois?: number | null;
  snapped_pois?: number | null;
  unsnapped_pois?: number | null;
  mean_snap_distance_m?: number | null;
};

export type AccessibilityResponse = {
  area_id: string;
  name: string;
  walking_speed_kmh: number;
  thresholds_min: number[];
  total_origins: number;
  valid_origins: number;
  origins_with_no_reachable_services: number;
  avg_reachable_pois_cumulative: Record<string, number>;
  by_category: Record<string, CategoryAccessibilityMetrics>;
  sensitivity_excluding_duplicate_candidates: Record<string, unknown> | null;
  poi_snapping_summary: PoiSnappingSummary;
  warnings: DataQualityWarning[];
};

export type UnderservedScenario = {
  description?: string;
  underserved_population?: number;
  pct_of_valid_population?: number;
  origin_count?: number;
  [key: string]: number | string | boolean | null | undefined;
};

export type EquityResponse = {
  area_id: string;
  name: string;
  admin_definition: string;
  population_source: string;
  population_reference_year: number;
  total_boundary_population: number;
  valid_allocated_population: number;
  unassigned_population: number;
  unassigned_population_pct: number;
  population_weighted_walkability_score: number | null;
  unweighted_origin_walkability_score: number | null;
  score_population_coverage_pct: number;
  population_weighted_accessibility_score: number | null;
  population_weighted_reachable_pois: Record<string, number>;
  population_coverage: Record<string, Record<string, number | string | null | undefined>>;
  gini_accessibility_score: number | null;
  gini_reachable_pois_15m: number | null;
  /** Standard population-weighted Theil T across all valid observations including zero-access population (0 * ln(0) = 0). */
  standard_theil_t: number | null;
  /** Conditional diagnostic Theil T computed strictly over positive-access observations (v_i > 0). */
  theil_positive_access_only: number | null;
  zero_access_population: number;
  zero_access_population_pct: number;
  low_accessibility_population: number | null;
  low_accessibility_population_pct: number | null;
  atkinson_eps_0_5: number | null;
  atkinson_eps_1_0: number | null;
  quantile_gap_accessibility_20pct: Record<string, number | null>;
  underserved_scenarios: Record<string, UnderservedScenario>;
  warnings: DataQualityWarning[];
};

export type AreaOverviewWalkabilitySummary = {
  mean_walkability_score: number | null;
  median_walkability_score: number | null;
  dimension_averages: Record<string, number | null>;
  score_completeness_pct: number;
  classification_distribution: Record<string, number>;
};

export type AreaOverviewAccessibilitySummary = {
  walking_speed_kmh: number;
  avg_reachable_pois_cumulative: Record<string, number>;
  valid_origins: number;
  origins_with_no_reachable_services: number;
};

export type AreaOverviewPopulationSummary = {
  source: string;
  reference_year: number;
  total_boundary_population: number;
  valid_allocated_population: number;
  unassigned_population: number;
  unassigned_population_pct: number;
};

export type AreaOverviewEquitySummary = {
  population_weighted_walkability_score: number | null;
  population_weighted_accessibility_score: number | null;
  gini_accessibility_score: number | null;
  standard_theil_t: number | null;
  theil_positive_access_only: number | null;
  zero_access_population_pct: number;
  low_accessibility_population_pct: number | null;
};

export type AreaOverviewResponse = {
  area: AreaSummary;
  walkability: AreaOverviewWalkabilitySummary;
  accessibility: AreaOverviewAccessibilitySummary;
  population: AreaOverviewPopulationSummary;
  equity: AreaOverviewEquitySummary;
  available_layers: SpatialLayerMetadata[];
  warnings: DataQualityWarning[];
};
