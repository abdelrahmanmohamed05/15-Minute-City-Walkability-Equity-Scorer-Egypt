/**
 * Strict TypeScript contracts mirroring Phase 6/6.1 FastAPI Pydantic schemas.
 * Nullable fields preserve backend `null` values and are never coerced to 0.
 */

import type { GeoJsonFeatureCollection } from "./geojson";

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
  /** Service categories with no mapped POI in this area (presented as not enough data, never zero). */
  sparse_categories: string[];
  available_layers: SpatialLayerMetadata[];
  warnings: DataQualityWarning[];
};

/**
 * Read-only Phase 8 ML contracts mirroring the Phase 9.5.1 FastAPI Pydantic
 * schemas (`backend/app/schemas/ml_api.py`, `backend/app/schemas/ml_artifacts.py`).
 *
 * These are transport types only: cluster labels are exploratory groupings (not
 * ground truth), stability metrics describe internal consistency only, and the
 * supervised-feasibility verdict is preserved verbatim. Nullable fields keep the
 * backend `null` value and are never coerced to 0.
 */

/** Permitted ML feature profile labels (FastAPI rejects any other value with 422). */
export type MlProfile = "dimension_level" | "indicator_level";

/** Overall validation status of an (area, profile) ML artifact bundle. */
export type MlBundleValidationStatus =
  | "complete"
  | "incomplete"
  | "invalid"
  | "incompatible"
  | "missing"
  | "stale";

/** Filesystem re-check status of a single declared artifact. */
export type MlCheckStatus =
  | "ok"
  | "missing"
  | "size_mismatch"
  | "checksum_mismatch"
  | "unreadable"
  | "not_checked";

/** Severity of a structured artifact validation issue. */
export type MlIssueSeverity = "error" | "warning";

/**
 * Safely typed record for genuinely variable nested JSON (backend `dict[str, Any]`).
 * The keys are the artifact's real keys and are not known statically.
 */
export type MlJsonObject = Record<string, unknown>;

export type MlArtifactValidationIssue = {
  code: string;
  severity: MlIssueSeverity;
  message: string;
  phase: string | null;
  artifact_key: string | null;
};

/** Read-only provenance for one consumed artifact (ML-root-relative path). */
export type MlArtifactProvenance = {
  phase: string;
  artifact_key: string;
  relative_path: string;
  role: string | null;
  required: boolean | null;
  exists: boolean | null;
  size_bytes: number | null;
  sha256: string | null;
  generated_at_utc: string | null;
};

/**
 * A CSV artifact rendered faithfully as its own header columns and raw cell
 * strings (no numeric/identifier coercion). `truncated` is true when the file
 * held more rows than the bounded streaming read limit.
 */
export type MlTable = {
  columns: string[];
  rows: Array<Record<string, string | null>>;
  row_count: number;
  truncated: boolean;
};

/** Availability + manifest-integrity status of one declared artifact. */
export type MlAvailabilityArtifact = {
  phase: string;
  artifact_key: string;
  relative_path: string;
  role: string | null;
  required: boolean;
  declared_exists: boolean | null;
  actual_exists: boolean;
  status: MlCheckStatus;
};

/** Availability of one (area, profile) bundle. `available` requires a valid manifest. */
export type MlAvailabilityProfile = {
  profile: string;
  available: boolean;
  validation_status: MlBundleValidationStatus;
  valid: boolean;
  bundle_id: string | null;
  manifest_schema_version: string | null;
  manifest_generated_at_utc: string | null;
  profile_internal: string | null;
  feature_names: string[];
  feature_count: number | null;
  alignment_key: string | null;
  n_clustered_origins: number | null;
  n_input_origins: number | null;
  /** Phase 8.6 stability-aware confidence label, preserved verbatim (internal consistency only). */
  stability_confidence: string | null;
  recommended_configuration: MlJsonObject | null;
  phases_present: string[];
  phase_generated_at_utc: Record<string, string | null>;
  /** Project-level Phase 8.7 supervised-readiness status as recorded. */
  phase8_7_project_status: string | null;
  artifacts: MlAvailabilityArtifact[];
  provenance: MlArtifactProvenance[];
  errors: MlArtifactValidationIssue[];
  warnings: MlArtifactValidationIssue[];
};

export type MlAvailabilityResponse = {
  area_id: string;
  profiles: MlAvailabilityProfile[];
  available_profiles: string[];
  /** Area-relevant scientific limitations, carried verbatim. */
  limitations: string[];
  /** Project-wide scientific limitations, carried verbatim. */
  global_limitations: string[];
};

/** One per-origin exploratory cluster assignment (Phase 8.4). */
export type MlClusterAssignment = {
  origin_id: string;
  cluster_label: string;
  is_noise: boolean | null;
};

/** One row of the Phase 8.4 cluster-size summary. */
export type MlClusterSizeEntry = {
  cluster_label: string;
  is_noise: boolean | null;
  n_origins: number | null;
  fraction: number | null;
};

export type MlClustersResponse = {
  area_id: string;
  profile: string;
  bundle_id: string;
  profile_internal: string | null;
  source_phase: string;
  origin_id_alignment_key: string;
  n_features: number | null;
  feature_names: string[];
  /** Number of clustered origins (exact assignment count). */
  n_clustered_origins: number;
  n_noise: number;
  cluster_size_summary: MlClusterSizeEntry[];
  /** Recommended clustering configuration recorded by Phase 8.4. */
  selected_configuration: MlJsonObject | null;
  assignments: MlClusterAssignment[];
  provenance: MlArtifactProvenance[];
  safeguards: string[];
};

export type MlExplainabilityResponse = {
  area_id: string;
  profile: string;
  bundle_id: string;
  profile_label: string | null;
  source_phase: string;
  explainability_metadata: MlJsonObject;
  cluster_interpretation_summaries: MlJsonObject | null;
  stability_aware_interpretation: MlJsonObject | null;
  cluster_feature_profiles: MlTable;
  area_wide_feature_profile: MlTable;
  feature_distinction_metrics: MlTable;
  feature_distinction_ranking: MlTable;
  geographic_context: MlTable;
  provenance: MlArtifactProvenance[];
  safeguards: string[];
};

export type MlValidationResponse = {
  area_id: string;
  profile: string;
  bundle_id: string;
  profile_label: string | null;
  source_phase: string;
  validation_metadata: MlJsonObject;
  validation_coverage: MlJsonObject | null;
  stability_summary: MlJsonObject | null;
  gap_comparison: MlTable;
  spatial_fold_validation: MlTable;
  cluster_profiles: MlTable;
  cluster_sizes: MlTable;
  geographic_summary: MlTable;
  provenance: MlArtifactProvenance[];
  safeguards: string[];
};

/**
 * Shared project-level Phase 8.7 supervised-feasibility outputs. Assessment only:
 * `readiness_status` is preserved verbatim (currently `not_ready`).
 */
export type MlSupervisedFeasibilityResponse = {
  scope: string;
  readiness_status: string | null;
  area_readiness: MlJsonObject;
  target_feasibility_assessment: MlJsonObject;
  leakage_assessment: MlJsonObject;
  external_target_inventory: MlJsonObject;
  assessment_metadata: MlJsonObject;
  feasibility_report_markdown: string | null;
  provenance: MlArtifactProvenance[];
  safeguards: string[];
};

/* -------------------------------------------------------------------------- */
/* What-if simulator                                                           */
/* -------------------------------------------------------------------------- */

/** One hypothetical service placed on the map. */
export type SimulationFacility = {
  category: string;
  lat: number;
  lon: number;
};

export type SimulatorResidents = {
  residents: number;
  pct: number;
};

export type SimulatorBeforeAfter = {
  before: SimulatorResidents;
  after: SimulatorResidents;
};

export type SimulatorCategoryImpact = {
  category: string;
  residents_within_15_min_before: number;
  residents_within_15_min_after: number;
  additional_residents: number;
  hypothetical: boolean;
};

/** Before/after access estimate returned by `POST /api/v1/areas/{area}/simulate`. */
export type SimulationResponse = {
  area_id: string;
  name: string;
  method: string;
  facilities: SimulationFacility[];
  /** Categories with no mapped services in this area before the simulation. */
  hypothetical_categories: string[];
  affected_categories: string[];
  within_5_min: SimulatorBeforeAfter;
  within_10_min: SimulatorBeforeAfter;
  within_15_min: SimulatorBeforeAfter;
  no_service_15_min: SimulatorBeforeAfter;
  limited_access: SimulatorBeforeAfter;
  by_category: SimulatorCategoryImpact[];
  /** Origins whose access improved, capped by the backend. */
  beneficiaries: GeoJsonFeatureCollection<{
    origin_id: string;
    residents: number;
    minutes_saved: number;
    minutes_before: number | null;
    minutes_after: number;
    category: string;
  }>;
  metadata: MlJsonObject;
};

/** Whether the floating city assistant should be offered at all. */
export type AssistantStatusResponse = {
  enabled: boolean;
};

/** One turn sent to the assistant. Only visitors' questions and replies exist. */
export type AssistantChatMessage = {
  role: "user" | "assistant";
  content: string;
};

/** The assistant's answer. It never says which provider produced it. */
export type AssistantChatResponse = {
  answer: string;
};
