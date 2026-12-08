"""ML feature preparation for walkability clustering (Phase 8).

Phase 8.1 provides leak-free, origin-level feature matrices with independent
per-profile completeness gates. Clustering models are intentionally **not**
implemented here yet.
"""

from __future__ import annotations

from geospatial.clustering.feature_matrix import (
    ALLOWED_STUDY_AREAS,
    DIMENSION_FEATURES,
    FORBIDDEN_FEATURE_COLUMNS,
    INDICATOR_FEATURES,
    METADATA_COLUMNS,
    SOURCE_LIMITATION_CONTEXT,
    UNAVAILABLE_STUDY_AREAS,
    DisallowedStudyAreaError,
    DuplicateOriginError,
    FeatureMatrixError,
    FeatureMatrixResult,
    ForbiddenFeatureError,
    MissingOriginIdError,
    MissingSourceColumnError,
    NonNumericFeatureError,
    assert_allowed_area,
    assert_no_forbidden_columns,
    assert_unique_origin_ids,
    build_area_feature_matrices,
    build_area_from_disk,
    build_origin_metadata,
    resolve_area_source_paths,
    select_dimension_features,
    select_indicator_features,
    validate_required_columns,
    write_area_outputs,
    write_cross_area_summary,
)

__all__ = [
    "ALLOWED_STUDY_AREAS",
    "UNAVAILABLE_STUDY_AREAS",
    "DIMENSION_FEATURES",
    "INDICATOR_FEATURES",
    "METADATA_COLUMNS",
    "FORBIDDEN_FEATURE_COLUMNS",
    "SOURCE_LIMITATION_CONTEXT",
    "DisallowedStudyAreaError",
    "DuplicateOriginError",
    "FeatureMatrixError",
    "FeatureMatrixResult",
    "ForbiddenFeatureError",
    "MissingOriginIdError",
    "MissingSourceColumnError",
    "NonNumericFeatureError",
    "assert_allowed_area",
    "assert_no_forbidden_columns",
    "assert_unique_origin_ids",
    "build_area_feature_matrices",
    "build_area_from_disk",
    "build_origin_metadata",
    "resolve_area_source_paths",
    "select_dimension_features",
    "select_indicator_features",
    "validate_required_columns",
    "write_area_outputs",
    "write_cross_area_summary",
]
