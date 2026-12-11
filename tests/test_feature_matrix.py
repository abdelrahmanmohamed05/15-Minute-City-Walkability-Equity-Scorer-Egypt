"""Phase 8.1 — ML feature matrix construction and feature hygiene tests."""

from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd
import pytest

from geospatial.clustering.feature_matrix import (
    ALLOWED_STUDY_AREAS,
    DIMENSION_FEATURES,
    FORBIDDEN_FEATURE_COLUMNS,
    INDICATOR_FEATURES,
    SOURCE_LIMITATION_CONTEXT,
    STATUS_EXCLUDED_ABSENT,
    STATUS_EXCLUDED_MISSING,
    STATUS_INCLUDED,
    STATUS_NOT_ELIGIBLE,
    DisallowedStudyAreaError,
    DuplicateOriginError,
    FeatureMatrixError,
    ForbiddenFeatureError,
    MissingOriginIdError,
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
    write_area_outputs,
    write_cross_area_summary,
)
from geospatial.config.loader import load_study_areas

VERIFIED_AREAS = ("heliopolis", "nasr_city", "obour_city")
UNSNAPPED = "unsnapped_beyond_max_distance"


# ---------------------------------------------------------------------------
# Synthetic fixtures — never derived from or written to real processed data.
# ---------------------------------------------------------------------------
def _origin_ids(n: int) -> list[str]:
    return [f"a_orig_{i + 1:05d}" for i in range(n)]


def _dim_df(n: int = 4, statuses: list[str] | None = None) -> pd.DataFrame:
    statuses = statuses or ["valid"] * n
    data = {"origin_id": _origin_ids(n), "origin_status": statuses}
    for c in DIMENSION_FEATURES:
        data[c] = np.arange(1, n + 1, dtype=float)
    return pd.DataFrame(data)


def _ind_df(n: int = 4, statuses: list[str] | None = None) -> pd.DataFrame:
    statuses = statuses or ["valid"] * n
    data = {"origin_id": _origin_ids(n), "origin_status": statuses}
    for c in INDICATOR_FEATURES:
        data[c] = np.arange(1, n + 1, dtype=float)
    return pd.DataFrame(data)


def _inv_df(n: int = 4, statuses: list[str] | None = None) -> pd.DataFrame:
    statuses = statuses or ["valid"] * n
    return pd.DataFrame(
        {
            "origin_id": _origin_ids(n),
            "orig_lon": [31.0 + i * 0.001 for i in range(n)],
            "orig_lat": [30.0 + i * 0.001 for i in range(n)],
            "snapped_node_id": [None if s != "valid" else str(1000 + i) for i, s in enumerate(statuses)],
            "snap_distance_m": [float(i) for i in range(n)],
            "method": ["grid_250m"] * n,
            "status": statuses,
        }
    )


def _pop_df(n: int = 4) -> pd.DataFrame:
    return pd.DataFrame(
        {"origin_id": _origin_ids(n), "allocated_population": np.arange(1, n + 1, dtype=float) * 10.0}
    )


def _velocity_df(ids: list[str], statuses: list[str]) -> pd.DataFrame:
    return pd.DataFrame({"origin_id": ids, "origin_status": statuses})


# ---------------------------------------------------------------------------
# 1 & 2 — Correct feature selection per profile
# ---------------------------------------------------------------------------
def test_dimension_feature_selection_is_exact() -> None:
    out = select_dimension_features(_dim_df())
    assert list(out.columns) == ["origin_id", *DIMENSION_FEATURES]
    assert len(out) == 4


def test_indicator_feature_selection_is_exact() -> None:
    out = select_indicator_features(_ind_df())
    assert list(out.columns) == ["origin_id", *INDICATOR_FEATURES]
    assert len(INDICATOR_FEATURES) == 11


# ---------------------------------------------------------------------------
# 3 — No overlap with forbidden target/derived columns
# ---------------------------------------------------------------------------
def test_profiles_exclude_forbidden_columns() -> None:
    assert not (set(DIMENSION_FEATURES) & FORBIDDEN_FEATURE_COLUMNS)
    assert not (set(INDICATOR_FEATURES) & FORBIDDEN_FEATURE_COLUMNS)
    assert "walkability_score" not in DIMENSION_FEATURES
    assert "walkability_score" not in INDICATOR_FEATURES
    # The four parent dimension scores must not enter the indicator profile.
    assert not (set(DIMENSION_FEATURES) & set(INDICATOR_FEATURES))


def test_forbidden_columns_are_rejected() -> None:
    with pytest.raises(ForbiddenFeatureError):
        assert_no_forbidden_columns(["walkability_score", "accessibility_score"], "dimension")


# ---------------------------------------------------------------------------
# 4 & 5 — Duplicate and missing origin_id detection
# ---------------------------------------------------------------------------
def test_duplicate_origin_id_detection() -> None:
    df = _dim_df()
    df.loc[1, "origin_id"] = df.loc[0, "origin_id"]
    with pytest.raises(DuplicateOriginError):
        assert_unique_origin_ids(df, "dimension_scores")


def test_missing_origin_id_detection() -> None:
    df = _dim_df()
    df.loc[0, "origin_id"] = None
    with pytest.raises(MissingOriginIdError):
        assert_unique_origin_ids(df, "dimension_scores")


# ---------------------------------------------------------------------------
# 6 — Join cardinality validation
# ---------------------------------------------------------------------------
def test_join_cardinality_validation_rejects_unknown_origin() -> None:
    dim = _dim_df()
    dim.loc[0, "origin_id"] = "zzz_unknown_origin"
    with pytest.raises(FeatureMatrixError):
        build_area_feature_matrices("heliopolis", dim, _ind_df(), _inv_df(), _pop_df())


# ---------------------------------------------------------------------------
# 7 — Unsnapped-origin exclusion with metadata preservation
# ---------------------------------------------------------------------------
def test_unsnapped_origins_excluded_but_metadata_preserved() -> None:
    statuses = ["valid", "valid", UNSNAPPED, UNSNAPPED]
    res = build_area_feature_matrices(
        "heliopolis", _dim_df(4, statuses), _ind_df(4, statuses), _inv_df(4, statuses), _pop_df()
    )
    # Full inventory preserved in metadata.
    assert len(res.metadata) == 4
    # Only eligible origins enter the feature matrices.
    assert len(res.dimension_features) == 2
    assert len(res.indicator_features) == 2
    assert res.quality["origin_counts"]["excluded_origins"] == 2
    assert any("unsnapped" in r for r in res.quality["exclusion_reasons"])
    assert res.metadata["included_in_feature_matrices"].sum() == 2
    assert res.metadata["included_in_dimension_matrix"].sum() == 2
    assert res.metadata["included_in_indicator_matrix"].sum() == 2


# ---------------------------------------------------------------------------
# 8 & 9 — Missing-value preservation (no silent null-to-zero / no dropping)
# ---------------------------------------------------------------------------
def test_missing_values_preserved_no_zero_fill_in_selection() -> None:
    dim = _dim_df()
    dim.loc[0, "accessibility_score"] = np.nan
    dim.loc[1, "connectivity_score"] = np.nan
    out = select_dimension_features(dim)
    assert int(out["accessibility_score"].isna().sum()) == 1
    assert int(out["connectivity_score"].isna().sum()) == 1
    # Never converted to zero.
    assert not bool((out["accessibility_score"] == 0).any())


def test_eligible_origin_with_missing_dimension_feature_is_reported_not_dropped() -> None:
    dim = _dim_df()
    dim.loc[0, "accessibility_score"] = np.nan
    res = build_area_feature_matrices("heliopolis", dim, _ind_df(), _inv_df(), _pop_df())
    oc = res.quality["origin_counts"]
    assert oc["eligible_origins_with_missing_dimension_feature"] == 1
    assert oc["dimension_feature_rows"] == 3
    # Every origin is still accounted for in the metadata table.
    assert len(res.metadata) == 4
    omitted = res.metadata.loc[~res.metadata["included_in_feature_matrices"], "origin_id"]
    assert list(omitted) == ["a_orig_00001"]


# ---------------------------------------------------------------------------
# 10 — Non-numeric feature rejection
# ---------------------------------------------------------------------------
def test_non_numeric_feature_rejection() -> None:
    dim = _dim_df()
    dim["accessibility_score"] = dim["accessibility_score"].astype(str)
    with pytest.raises(NonNumericFeatureError):
        select_dimension_features(dim)


# ---------------------------------------------------------------------------
# 11 — Deterministic output schema and ordering
# ---------------------------------------------------------------------------
def test_deterministic_schema_and_ordering() -> None:
    dim = _dim_df(5).sample(frac=1.0, random_state=42).reset_index(drop=True)
    out = select_dimension_features(dim)
    assert list(out.columns) == ["origin_id", *DIMENSION_FEATURES]
    assert list(out["origin_id"]) == sorted(out["origin_id"])

    ind = _ind_df(5).sample(frac=1.0, random_state=42).reset_index(drop=True)
    out_ind = select_indicator_features(ind)
    assert list(out_ind.columns) == ["origin_id", *INDICATOR_FEATURES]
    assert list(out_ind["origin_id"]) == sorted(out_ind["origin_id"])


# ---------------------------------------------------------------------------
# 12 — All three verified study areas can be processed (integration)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("area_id", VERIFIED_AREAS)
def test_verified_study_area_can_be_processed(area_id: str) -> None:
    paths = resolve_area_source_paths(area_id)
    if not all(p.exists() for p in paths.values()):
        pytest.skip(f"Source data for '{area_id}' not present in this checkout.")
    res = build_area_from_disk(area_id)
    assert len(res.metadata) > 0
    assert list(res.dimension_features.columns) == ["origin_id", *DIMENSION_FEATURES]
    assert list(res.indicator_features.columns) == ["origin_id", *INDICATOR_FEATURES]
    assert res.quality["origin_counts"]["eligible_origins"] > 0
    assert "walkability_score" not in res.dimension_features.columns
    assert "walkability_score" not in res.indicator_features.columns


# ---------------------------------------------------------------------------
# 13 — obour_city_nuca rejected as unavailable
# ---------------------------------------------------------------------------
def test_obour_city_nuca_is_unavailable() -> None:
    _, areas = load_study_areas()
    assert "obour_city_nuca" in areas
    assert areas["obour_city_nuca"].collection_status == "pending_boundary"
    assert "obour_city_nuca" not in ALLOWED_STUDY_AREAS
    # Rejected via the allowlist *before* any filesystem access.
    with pytest.raises(DisallowedStudyAreaError):
        resolve_area_source_paths("obour_city_nuca")
    with pytest.raises(DisallowedStudyAreaError):
        build_area_from_disk("obour_city_nuca")


# ---------------------------------------------------------------------------
# 14 — Output files written only to the ML output directory
# ---------------------------------------------------------------------------
def test_outputs_written_only_to_ml_directory(tmp_path) -> None:
    res = build_area_feature_matrices("heliopolis", _dim_df(), _ind_df(), _inv_df(), _pop_df())
    out_dir = tmp_path / "ml"
    paths = write_area_outputs(res, out_dir)
    for path in paths.values():
        assert path.parent == out_dir
        assert path.exists()
    json_path, md_path = write_cross_area_summary([res], out_dir)
    assert json_path.parent == out_dir
    assert md_path.parent == out_dir
    # Nothing was written outside the dedicated ML directory.
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ml"]


# ---------------------------------------------------------------------------
# 15 — Existing Phase 2–5 source files remain unchanged
# ---------------------------------------------------------------------------
def test_source_files_unchanged_by_build() -> None:
    area_id = "heliopolis"
    paths = resolve_area_source_paths(area_id)
    if not all(p.exists() for p in paths.values()):
        pytest.skip(f"Source data for '{area_id}' not present in this checkout.")
    before = {name: hashlib.sha256(p.read_bytes()).hexdigest() for name, p in paths.items()}
    build_area_from_disk(area_id)
    after = {name: hashlib.sha256(p.read_bytes()).hexdigest() for name, p in paths.items()}
    assert before == after


# ===========================================================================
# Remediation tests — independent completeness gates & accurate accounting
# ===========================================================================
# R1 — Incomplete in dimension, complete in indicator
# ---------------------------------------------------------------------------
def test_origin_incomplete_in_dimension_only() -> None:
    dim = _dim_df(3)
    dim.loc[0, "accessibility_score"] = np.nan  # origin 1 incomplete in dimension
    ind = _ind_df(3)  # all complete
    res = build_area_feature_matrices("heliopolis", dim, ind, _inv_df(3), _pop_df(3))

    oid = "a_orig_00001"
    row = res.metadata.set_index("origin_id").loc[oid]
    assert row["dimension_matrix_status"] == STATUS_EXCLUDED_MISSING
    assert row["indicator_matrix_status"] == STATUS_INCLUDED
    assert bool(row["included_in_dimension_matrix"]) is False
    assert bool(row["included_in_indicator_matrix"]) is True
    assert bool(row["included_in_feature_matrices"]) is False
    # Independent gates: excluded from dimension, still present in indicator.
    assert len(res.dimension_features) == 2
    assert len(res.indicator_features) == 3
    assert oid not in set(res.dimension_features["origin_id"])
    assert oid in set(res.indicator_features["origin_id"])


# ---------------------------------------------------------------------------
# R2 — Complete in dimension, incomplete in indicator
# ---------------------------------------------------------------------------
def test_origin_incomplete_in_indicator_only() -> None:
    dim = _dim_df(3)  # all complete
    ind = _ind_df(3)
    ind.loc[0, "acc_band_5m_score"] = np.nan  # origin 1 incomplete in indicator
    res = build_area_feature_matrices("heliopolis", dim, ind, _inv_df(3), _pop_df(3))

    oid = "a_orig_00001"
    row = res.metadata.set_index("origin_id").loc[oid]
    assert row["dimension_matrix_status"] == STATUS_INCLUDED
    assert row["indicator_matrix_status"] == STATUS_EXCLUDED_MISSING
    assert bool(row["included_in_dimension_matrix"]) is True
    assert bool(row["included_in_indicator_matrix"]) is False
    assert len(res.dimension_features) == 3
    assert len(res.indicator_features) == 2
    assert oid in set(res.dimension_features["origin_id"])
    assert oid not in set(res.indicator_features["origin_id"])


# ---------------------------------------------------------------------------
# R3 — Incomplete in both profiles
# ---------------------------------------------------------------------------
def test_origin_incomplete_in_both_profiles() -> None:
    dim = _dim_df(3)
    dim.loc[0, "network_density_score"] = np.nan
    ind = _ind_df(3)
    ind.loc[0, "non_dead_end_pct"] = np.nan
    res = build_area_feature_matrices("heliopolis", dim, ind, _inv_df(3), _pop_df(3))

    oid = "a_orig_00001"
    row = res.metadata.set_index("origin_id").loc[oid]
    assert row["dimension_matrix_status"] == STATUS_EXCLUDED_MISSING
    assert row["indicator_matrix_status"] == STATUS_EXCLUDED_MISSING
    assert bool(row["included_in_feature_matrices"]) is False
    assert row["exclusion_reason"] == "omitted_missing_features_both_profiles"
    assert len(res.dimension_features) == 2
    assert len(res.indicator_features) == 2


# ---------------------------------------------------------------------------
# R4 — Missing feature-profile origin coverage
# ---------------------------------------------------------------------------
def test_missing_feature_profile_origin_coverage() -> None:
    dim = _dim_df(3)
    # Indicator profile silently lacks origin 3 entirely.
    ind = _ind_df(3).iloc[:2].reset_index(drop=True)
    res = build_area_feature_matrices("heliopolis", dim, ind, _inv_df(3), _pop_df(3))

    oid = "a_orig_00003"
    row = res.metadata.set_index("origin_id").loc[oid]
    assert row["indicator_matrix_status"] == STATUS_EXCLUDED_ABSENT
    ind_coverage = res.quality["row_accounting"]["indicator_level"]["coverage"]
    assert ind_coverage["eligible_origins_absent_from_profile"] == 1
    assert ind_coverage["inventory_origins_absent_from_profile"] == 1
    assert not bool(row["included_in_indicator_matrix"])


# ---------------------------------------------------------------------------
# R5 — Duplicate comparison status IDs
# ---------------------------------------------------------------------------
def test_duplicate_comparison_status_ids_rejected() -> None:
    velocity = pd.DataFrame(
        {
            "origin_id": ["a_orig_00001", "a_orig_00001", "a_orig_00002"],
            "origin_status": ["valid", "valid", "valid"],
        }
    )
    with pytest.raises(DuplicateOriginError):
        build_origin_metadata("heliopolis", _inv_df(2), _pop_df(2), velocity_status_df=velocity)


# ---------------------------------------------------------------------------
# R6 — Missing comparison status record (three categories)
# ---------------------------------------------------------------------------
def test_missing_comparison_status_record_not_counted_as_inconsistent() -> None:
    velocity = _velocity_df(["a_orig_00001", "a_orig_00002"], ["valid", UNSNAPPED])
    meta = build_origin_metadata("heliopolis", _inv_df(3), _pop_df(3), velocity_status_df=velocity)

    by_id = meta.set_index("origin_id")["status_comparison"].to_dict()
    assert by_id["a_orig_00001"] == "consistent"
    assert by_id["a_orig_00002"] == "inconsistent"
    assert by_id["a_orig_00003"] == "no_comparison_record"

    counts = meta["status_comparison"].value_counts().to_dict()
    assert counts.get("no_comparison_record", 0) == 1
    assert counts.get("inconsistent", 0) == 1
    assert counts.get("consistent", 0) == 1
    # Missing comparison record must NOT be a confirmed inconsistency.
    assert meta.loc[meta["origin_id"] == "a_orig_00003", "status_consistent_with_phase4"].isna().all()


# ---------------------------------------------------------------------------
# R7 & R8 — Population coverage: missing record and null value
# ---------------------------------------------------------------------------
def test_population_record_missing_is_reported_and_null_preserved() -> None:
    pop = pd.DataFrame(
        {"origin_id": ["a_orig_00001", "a_orig_00002"], "allocated_population": [100.0, 200.0]}
    )
    res = build_area_feature_matrices("heliopolis", _dim_df(3), _ind_df(3), _inv_df(3), pop)
    cov = res.quality["population_coverage"]
    assert cov["inventory_origins_with_population_record"] == 2
    assert cov["inventory_origins_without_population_record"] == 1
    # Missing population is preserved as null, never filled with 0.
    row = res.metadata.set_index("origin_id").loc["a_orig_00003"]
    assert pd.isna(row["allocated_population"])


def test_null_population_value_is_reported() -> None:
    pop = pd.DataFrame(
        {"origin_id": _origin_ids(3), "allocated_population": [100.0, np.nan, 300.0]}
    )
    res = build_area_feature_matrices("heliopolis", _dim_df(3), _ind_df(3), _inv_df(3), pop)
    cov = res.quality["population_coverage"]
    assert cov["population_records_with_null_allocated_population"] == 1
    assert cov["population_records_with_valid_allocated_population"] == 2
    row = res.metadata.set_index("origin_id").loc["a_orig_00002"]
    assert pd.isna(row["allocated_population"])


# ---------------------------------------------------------------------------
# R9 — Unknown study-area ID rejected
# ---------------------------------------------------------------------------
def test_unknown_study_area_rejected() -> None:
    with pytest.raises(DisallowedStudyAreaError):
        assert_allowed_area("atlantis_city")
    with pytest.raises(DisallowedStudyAreaError):
        resolve_area_source_paths("atlantis_city")
    with pytest.raises(DisallowedStudyAreaError):
        build_area_feature_matrices("atlantis_city", _dim_df(), _ind_df(), _inv_df(), _pop_df())


# ---------------------------------------------------------------------------
# R10 — obour_city_nuca rejected
# ---------------------------------------------------------------------------
def test_obour_city_nuca_rejected_by_allowlist() -> None:
    with pytest.raises(DisallowedStudyAreaError):
        assert_allowed_area("obour_city_nuca")
    assert ALLOWED_STUDY_AREAS == ("heliopolis", "nasr_city", "obour_city")


# ---------------------------------------------------------------------------
# R11 — No null-to-zero conversion (features and population)
# ---------------------------------------------------------------------------
def test_no_null_to_zero_conversion_anywhere() -> None:
    dim = _dim_df(3)
    dim.loc[0, "accessibility_score"] = np.nan
    ind = _ind_df(3)
    ind.loc[1, "local_real_nodes"] = np.nan
    pop = pd.DataFrame({"origin_id": _origin_ids(3), "allocated_population": [10.0, np.nan, 30.0]})
    res = build_area_feature_matrices("heliopolis", dim, ind, _inv_df(3), pop)

    # Eligible-but-incomplete rows are excluded, not zero-filled.
    assert not bool((res.dimension_features[list(DIMENSION_FEATURES)] == 0).any().any())
    assert not bool((res.indicator_features[list(INDICATOR_FEATURES)] == 0).any().any())
    # Population null is preserved as null in metadata.
    assert res.metadata["allocated_population"].isna().sum() == 1


# ---------------------------------------------------------------------------
# R12 — Row-accounting identities per profile
# ---------------------------------------------------------------------------
def test_row_accounting_identities() -> None:
    dim = _dim_df(4)
    dim.loc[0, "accessibility_score"] = np.nan
    ind = _ind_df(4)
    ind.loc[1, "three_way_plus_pct"] = np.nan
    res = build_area_feature_matrices("heliopolis", dim, ind, _inv_df(4), _pop_df(4))

    for key, features in (
        ("dimension_level", DIMENSION_FEATURES),
        ("indicator_level", INDICATOR_FEATURES),
    ):
        acc = res.quality["row_accounting"][key]
        assert acc["eligible_profile_rows"] == acc["included_rows"] + acc["excluded_missing_rows"]
        assert acc["eligible_rows_with_missing_features"] == acc["excluded_missing_rows"]
        assert acc["per_feature_missingness_before_filtering"] is not None
        # Missingness computed before filtering is available for every feature.
        for f in features:
            assert f in acc["per_feature_missingness_before_filtering"]

    # Independent row counts: dimension excludes origin1, indicator excludes origin2.
    assert res.quality["origin_counts"]["dimension_feature_rows"] == 3
    assert res.quality["origin_counts"]["indicator_feature_rows"] == 3


# ---------------------------------------------------------------------------
# R-extra — Study-area allowlist constant is respected by source resolution
# ---------------------------------------------------------------------------
def test_resolve_area_source_paths_accepts_only_allowlisted_areas() -> None:
    for area in ALLOWED_STUDY_AREAS:
        paths = resolve_area_source_paths(area)
        assert set(paths) == {
            "dimension_scores",
            "indicator_values",
            "origins",
            "population_by_origin",
        }


# ---------------------------------------------------------------------------
# R-extra — Source-limitation context is preserved and labelled as documented
# ---------------------------------------------------------------------------
def test_source_limitation_context_is_documented_not_runtime() -> None:
    assert "obour_city" in SOURCE_LIMITATION_CONTEXT
    text = " ".join(SOURCE_LIMITATION_CONTEXT["obour_city"]).lower()
    # The previously documented POI limitation is retained ...
    assert "19" in text
    # ... and explicitly labelled as documented context, not a runtime measurement.
    assert "documented" in text
    assert "not a freshly verified runtime measurement" in text
