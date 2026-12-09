"""Phase 8.3 — spatial validation design and feature redundancy audit tests.

All fixtures here are synthetic and in-memory. No test reads or writes the real
Phase 8.1/8.2 artifacts, and no clustering model is trained.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from geospatial.clustering.feature_dependency import (
    ACTIVE_CATEGORIES_ASSESSMENT,
    DEPENDENCY_TYPES,
    RECOMMENDATIONS,
    FeatureDependencyError,
    PairRelationship,
    build_dependency_report,
    dependency_groups,
    get_dependency_group,
    groups_for_feature,
    validate_group,
)
from geospatial.clustering.feature_matrix import (
    ALLOWED_STUDY_AREAS,
    INDICATOR_FEATURES,
    ORIGIN_ID,
    DisallowedStudyAreaError,
)
from geospatial.clustering.spatial_validation import (
    BLOCK_ID_COLUMN,
    DEFAULT_SPATIAL_CONFIG,
    DIMENSION_INCLUSION_COLUMN,
    ELIGIBILITY_STATUS_COLUMN,
    FOLD_ID_COLUMN,
    INDICATOR_INCLUSION_COLUMN,
    LATITUDE_COLUMN,
    LONGITUDE_COLUMN,
    METRIC_X_COLUMN,
    METRIC_Y_COLUMN,
    ORIGIN_GRID_SPACING_M,
    PROFILE_DIMENSION,
    PROFILE_INDICATOR,
    RECOMMENDATION_WEIGHTS,
    SEPARATION_REFERENCE_M,
    SPATIAL_GAP_CANDIDATES_M,
    CohortResolutionError,
    FoldAssignmentError,
    InsufficientBlocksError,
    MissingCoordinateError,
    SpatialValidationConfig,
    SpatialValidationError,
    apply_spatial_gap,
    assign_spatial_blocks,
    assert_blocks_within_single_fold,
    assert_no_origin_in_multiple_folds,
    build_profile_section,
    build_spatial_folds,
    cluster_geographic_extent,
    cluster_size_distribution,
    cohort_accounting,
    compare_labelings,
    evaluate_block_size_candidates,
    evaluate_fold_configurations,
    load_origin_cohort_metric,
    load_origin_coordinates,
    load_origin_metadata,
    profile_cohort_comparison,
    profile_cohort_ids,
    recommend_fold_configuration,
    resolve_origin_metadata_path,
    spatial_block_subsets,
    split_valid_coordinates,
    write_validation_diagnostics,
)
from geospatial.clustering.spatial_validation import (
    _fold_separation_metrics,
    _nearest_distances,
    _score_configuration,
)

AREA = "heliopolis"


# ---------------------------------------------------------------------------
# Synthetic builders (metric coordinates only — no geopandas needed)
# ---------------------------------------------------------------------------
def _metric_grid(spacing: float = 300.0, n_side: int = 4) -> pd.DataFrame:
    rows = []
    k = 1
    for yi in range(n_side):
        for xi in range(n_side):
            rows.append(
                {
                    ORIGIN_ID: f"{AREA}_orig_{k:05d}",
                    METRIC_X_COLUMN: xi * spacing,
                    METRIC_Y_COLUMN: yi * spacing,
                }
            )
            k += 1
    return pd.DataFrame(rows)


def _small_config(**overrides) -> SpatialValidationConfig:
    base = dict(
        candidate_block_sizes_m=(250, 500, 1000),
        min_folds=2,
        max_folds=4,
        min_origins_per_fold=2,
        min_blocks_per_fold=1,
        bootstrap_repeats=5,
        random_seed=12345,
    )
    base.update(overrides)
    return SpatialValidationConfig(**base)


# ---------------------------------------------------------------------------
# Spatial block assignment
# ---------------------------------------------------------------------------
def test_assign_spatial_blocks_groups_origins_on_metric_grid():
    grid = _metric_grid(spacing=300.0)
    blocks = assign_spatial_blocks(grid, 500.0)
    # 4x4 grid at 300 m spacing -> 2x2 = 4 blocks of 4 origins at 500 m blocks.
    assert blocks[BLOCK_ID_COLUMN].nunique() == 4
    assert blocks[BLOCK_ID_COLUMN].notna().all()
    sizes = blocks.groupby(BLOCK_ID_COLUMN).size().to_dict()
    assert sorted(sizes.values()) == [4, 4, 4, 4]


def test_assign_spatial_blocks_finer_than_spacing_is_one_origin_per_block():
    grid = _metric_grid(spacing=300.0)
    blocks = assign_spatial_blocks(grid, 250.0)
    assert blocks[BLOCK_ID_COLUMN].nunique() == len(grid)


def test_assign_spatial_blocks_missing_metric_coordinate_keeps_null_block():
    grid = _metric_grid()
    grid.loc[0, METRIC_X_COLUMN] = np.nan
    blocks = assign_spatial_blocks(grid, 500.0)
    assert pd.isna(blocks.loc[0, BLOCK_ID_COLUMN])
    assert blocks[BLOCK_ID_COLUMN].notna().sum() == len(grid) - 1


def test_assign_spatial_blocks_rejects_non_positive_size():
    grid = _metric_grid()
    with pytest.raises(SpatialValidationError):
        assign_spatial_blocks(grid, 0.0)
    with pytest.raises(SpatialValidationError):
        assign_spatial_blocks(grid, -100.0)


def test_assign_spatial_blocks_requires_metric_columns():
    frame = pd.DataFrame({ORIGIN_ID: ["a", "b"]})
    with pytest.raises(MissingCoordinateError):
        assign_spatial_blocks(frame, 500.0)


# ---------------------------------------------------------------------------
# Valid / excluded coordinate split (never imputed)
# ---------------------------------------------------------------------------
def test_split_valid_coordinates_separates_missing_without_imputing():
    frame = pd.DataFrame(
        {
            ORIGIN_ID: ["a", "b", "c", "d"],
            LONGITUDE_COLUMN: [31.2, None, 31.3, np.inf],
            LATITUDE_COLUMN: [30.0, 30.1, None, 30.2],
        }
    )
    valid, excluded = split_valid_coordinates(frame)
    assert len(valid) == 1 and valid[ORIGIN_ID].tolist() == ["a"]
    assert len(excluded) == 3
    # No row is dropped from the union and nothing is fabricated.
    assert set(valid[ORIGIN_ID]).isdisjoint(set(excluded[ORIGIN_ID]))
    assert len(valid) + len(excluded) == len(frame)


# ---------------------------------------------------------------------------
# Fold construction and the core leakage invariants
# ---------------------------------------------------------------------------
def test_build_spatial_folds_keeps_whole_blocks_together():
    blocks = assign_spatial_blocks(_metric_grid(spacing=300.0), 500.0)
    folds, diag = build_spatial_folds(blocks, n_folds=4, block_size_m=500.0)
    assert diag["n_blocks"] == 4
    assert diag["n_folds"] == 4
    # The core invariant: a block never straddles a fold boundary.
    assert_blocks_within_single_fold(folds)
    assert_no_origin_in_multiple_folds(folds)


def test_build_spatial_folds_every_origin_assigned_exactly_once():
    blocks = assign_spatial_blocks(_metric_grid(spacing=300.0), 500.0)
    folds, _ = build_spatial_folds(blocks, n_folds=2, block_size_m=500.0)
    assert folds[FOLD_ID_COLUMN].notna().all()
    assert folds[ORIGIN_ID].is_unique
    assert set(folds[FOLD_ID_COLUMN]) == {0, 1}


def test_build_spatial_folds_insufficient_blocks_raises():
    blocks = assign_spatial_blocks(_metric_grid(spacing=300.0), 500.0)  # 4 blocks
    with pytest.raises(InsufficientBlocksError):
        build_spatial_folds(blocks, n_folds=5, block_size_m=500.0)


def test_build_spatial_folds_requires_at_least_two_folds():
    blocks = assign_spatial_blocks(_metric_grid(), 500.0)
    with pytest.raises(FoldAssignmentError):
        build_spatial_folds(blocks, n_folds=1, block_size_m=500.0)


def test_fold_assignment_is_deterministic():
    blocks = assign_spatial_blocks(_metric_grid(spacing=300.0), 500.0)
    a, _ = build_spatial_folds(blocks, n_folds=4, block_size_m=500.0)
    b, _ = build_spatial_folds(blocks, n_folds=4, block_size_m=500.0)
    assert a[FOLD_ID_COLUMN].tolist() == b[FOLD_ID_COLUMN].tolist()


def test_leakage_assertion_detects_deliberate_block_split():
    frame = pd.DataFrame(
        {
            ORIGIN_ID: ["o1", "o2"],
            BLOCK_ID_COLUMN: ["bx0_by0", "bx0_by0"],
            FOLD_ID_COLUMN: [0, 1],  # same block, different folds -> violation
        }
    )
    with pytest.raises(FoldAssignmentError):
        assert_blocks_within_single_fold(frame)


def test_leakage_assertion_detects_origin_in_two_folds():
    frame = pd.DataFrame(
        {
            ORIGIN_ID: ["o1", "o1"],
            BLOCK_ID_COLUMN: ["bx0_by0", "bx1_by0"],
            FOLD_ID_COLUMN: [0, 1],
        }
    )
    with pytest.raises(FoldAssignmentError):
        assert_no_origin_in_multiple_folds(frame)


# ---------------------------------------------------------------------------
# Fold feasibility and candidate evaluation
# ---------------------------------------------------------------------------
def test_evaluate_fold_configurations_reports_feasible_counts():
    blocks = assign_spatial_blocks(_metric_grid(spacing=300.0), 500.0)  # 4 blocks
    result = evaluate_fold_configurations(blocks, 500.0, _small_config())
    assert result["n_blocks"] == 4
    assert 2 in result["feasible_fold_counts"]
    assert 4 in result["feasible_fold_counts"]
    assert result["max_feasible_folds"] == 4
    # n_folds is only ever probed between min_folds and max_folds inclusive.
    assert [c["n_folds"] for c in result["candidate_folds"]] == [2, 3, 4]


def test_evaluate_fold_configurations_flags_infeasible_with_reason():
    blocks = assign_spatial_blocks(_metric_grid(spacing=300.0), 500.0)  # 4 blocks, 16 origins
    strict = _small_config(min_origins_per_fold=20, max_folds=4)
    result = evaluate_fold_configurations(blocks, 500.0, strict)
    assert result["feasible_fold_counts"] == []
    assert result["max_feasible_folds"] is None
    assert all(not c["feasible"] for c in result["candidate_folds"])
    assert all(c["reason"] for c in result["candidate_folds"])


def test_evaluate_fold_configurations_reports_out_of_range_folds():
    blocks = assign_spatial_blocks(_metric_grid(spacing=300.0), 500.0)  # 4 blocks
    result = evaluate_fold_configurations(blocks, 500.0, _small_config(max_folds=6))
    entry5 = next(c for c in result["candidate_folds"] if c["n_folds"] == 5)
    assert entry5["feasible"] is False
    assert "block" in entry5["reason"]


def test_evaluate_block_size_candidates_covers_all_candidate_sizes():
    grid = _metric_grid(spacing=300.0)
    config = _small_config()
    evaluation = evaluate_block_size_candidates(grid, config)
    assert evaluation["candidate_block_sizes_m"] == [250, 500, 1000]
    assert [e["block_size_m"] for e in evaluation["evaluations"]] == [250.0, 500.0, 1000.0]


def test_recommend_is_multi_criteria_not_just_more_folds():
    grid = _metric_grid(spacing=300.0)
    config = _small_config()
    evaluation = evaluate_block_size_candidates(grid, config)
    recommendation = recommend_fold_configuration(evaluation, config)

    best = recommendation["recommended"]
    assert best is not None
    # 250 m blocks are finer than the 300 m origin spacing, so every origin is its
    # own block: that degenerate case has no spatial coarsening and must NOT win.
    assert best["block_size_m"] == 500.0
    assert best["component_scores"]["block_coarseness"] == pytest.approx(1.0)

    # Every feasible (block size, fold) pair is scored and returned for review.
    assert recommendation["weights"] == RECOMMENDATION_WEIGHTS
    assert all(
        "component_scores" in c and "total_score" in c for c in recommendation["candidates"]
    )
    assert {c["block_size_m"] for c in recommendation["candidates"]} == {250.0, 500.0}

    # The single-origin-block (250 m) configuration scores below the 500 m one.
    best_by_size: dict[float, dict] = {}
    for candidate in recommendation["candidates"]:  # sorted by descending score
        best_by_size.setdefault(candidate["block_size_m"], candidate)
    assert best_by_size[500.0]["total_score"] > best_by_size[250.0]["total_score"]

    # The honest spatial-separation caveat is always attached.
    assert recommendation["limitations"]
    assert any("does NOT" in note for note in recommendation["limitations"])


def test_recommend_returns_none_when_nothing_feasible():
    grid = _metric_grid(spacing=300.0)
    strict = _small_config(min_origins_per_fold=10_000)
    evaluation = evaluate_block_size_candidates(grid, strict)
    recommendation = recommend_fold_configuration(evaluation, strict)
    assert recommendation["recommended"] is None
    assert "No candidate" in recommendation["rationale"]


# ---------------------------------------------------------------------------
# Repeated spatial block subsampling
# ---------------------------------------------------------------------------
def test_spatial_block_subsets_are_deterministic_and_block_complete():
    blocks = assign_spatial_blocks(_metric_grid(spacing=300.0), 500.0)
    config = _small_config(bootstrap_repeats=5)
    subsets = spatial_block_subsets(blocks, config)
    assert len(subsets) == 5
    again = spatial_block_subsets(blocks, config)
    assert [s["origin_ids"] for s in subsets] == [s["origin_ids"] for s in again]

    origin_to_block = dict(zip(blocks[ORIGIN_ID], blocks[BLOCK_ID_COLUMN]))
    block_members = blocks.groupby(BLOCK_ID_COLUMN)[ORIGIN_ID].apply(set).to_dict()
    for subset in subsets:
        blocks_used = {origin_to_block[o] for o in subset["origin_ids"]}
        # Whole-block sampling: the union of the involved blocks equals the subset.
        union = set().union(*(block_members[b] for b in blocks_used))
        assert union == set(subset["origin_ids"])


# ---------------------------------------------------------------------------
# Label-invariant clustering comparison (no model is fit)
# ---------------------------------------------------------------------------
def test_compare_labelings_identical_partition_scores_perfect():
    a = {"o1": 0, "o2": 0, "o3": 1, "o4": 1}
    result = compare_labelings(a, dict(a))
    assert result["adjusted_rand_index"] == pytest.approx(1.0)
    assert result["normalized_mutual_info"] == pytest.approx(1.0)
    assert result["n_common_origins"] == 4


def test_compare_labelings_is_label_value_invariant():
    a = {"o1": 0, "o2": 0, "o3": 1, "o4": 1}
    relabelled = {"o1": "x", "o2": "x", "o3": "y", "o4": "y"}
    result = compare_labelings(a, relabelled)
    assert result["adjusted_rand_index"] == pytest.approx(1.0)
    assert result["normalized_mutual_info"] == pytest.approx(1.0)


def test_compare_labelings_uses_shared_origins_only():
    a = {"o1": 0, "o2": 0, "o3": 1}
    b = {"o2": 0, "o3": 1, "o4": 1, "o5": 0}
    result = compare_labelings(a, b)
    assert result["n_common_origins"] == 2


def test_compare_labelings_requires_two_shared_origins():
    with pytest.raises(SpatialValidationError):
        compare_labelings({"o1": 0}, {"o1": 0})


def test_cluster_size_distribution_and_geographic_extent():
    labels = {"o1": "a", "o2": "a", "o3": "b"}
    assert cluster_size_distribution(labels) == {"a": 2, "b": 1}
    coords = pd.DataFrame(
        {
            ORIGIN_ID: ["o1", "o2", "o3"],
            METRIC_X_COLUMN: [0.0, 100.0, 5000.0],
            METRIC_Y_COLUMN: [0.0, 0.0, 0.0],
        }
    )
    extent = cluster_geographic_extent(coords, labels)
    assert extent["a"]["n_origins"] == 2
    assert extent["a"]["span_x_m"] == pytest.approx(100.0)
    assert extent["b"]["span_x_m"] == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Loading, allowlisting and diagnostics I/O
# ---------------------------------------------------------------------------
def _write_metadata(root, area: str = AREA, rows: int = 3) -> None:
    out = root / "data" / "processed" / "ml"
    out.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(
        {
            ORIGIN_ID: [f"{area}_orig_{i + 1:05d}" for i in range(rows)],
            LONGITUDE_COLUMN: [31.2 + 0.001 * i for i in range(rows)],
            LATITUDE_COLUMN: [30.0 + 0.001 * i for i in range(rows)],
        }
    )
    frame.to_csv(out / f"{area}_feature_metadata.csv", index=False)


def test_load_origin_coordinates_reads_and_sorts(tmp_path):
    _write_metadata(tmp_path, rows=3)
    coords = load_origin_coordinates(AREA, root=tmp_path)
    assert len(coords) == 3
    assert coords[ORIGIN_ID].is_monotonic_increasing
    assert set(coords.columns) == {ORIGIN_ID, LONGITUDE_COLUMN, LATITUDE_COLUMN}


def test_load_origin_coordinates_missing_column_raises(tmp_path):
    out = tmp_path / "data" / "processed" / "ml"
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({ORIGIN_ID: ["a"], LONGITUDE_COLUMN: [31.2]}).to_csv(
        out / f"{AREA}_feature_metadata.csv", index=False
    )
    with pytest.raises(MissingCoordinateError):
        load_origin_coordinates(AREA, root=tmp_path)


def test_resolve_origin_metadata_path_rejects_disallowed_area_before_io():
    with pytest.raises(DisallowedStudyAreaError):
        resolve_origin_metadata_path("obour_city_nuca")
    assert "obour_city_nuca" not in ALLOWED_STUDY_AREAS


def _cohort_row(i: int, *, eligible: bool = True, dim: bool = True, ind: bool = True) -> dict:
    return {
        ORIGIN_ID: f"{AREA}_orig_{i:05d}",
        LONGITUDE_COLUMN: 31.2 + 0.001 * i,
        LATITUDE_COLUMN: 30.0 + 0.001 * i,
        ELIGIBILITY_STATUS_COLUMN: "eligible" if eligible else "ineligible",
        DIMENSION_INCLUSION_COLUMN: dim,
        INDICATOR_INCLUSION_COLUMN: ind,
    }


def _write_cohort_metadata(root, rows: list[dict], area: str = AREA) -> None:
    out = root / "data" / "processed" / "ml"
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / f"{area}_feature_metadata.csv", index=False)


def test_load_origin_metadata_requires_cohort_columns(tmp_path):
    out = tmp_path / "data" / "processed" / "ml"
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(
        {ORIGIN_ID: ["a"], LONGITUDE_COLUMN: [31.2], LATITUDE_COLUMN: [30.0]}
    ).to_csv(out / f"{AREA}_feature_metadata.csv", index=False)
    # Refuses to silently fall back to the full inventory.
    with pytest.raises(CohortResolutionError):
        load_origin_metadata(AREA, root=tmp_path)


def test_load_origin_metadata_rejects_duplicate_origin_ids(tmp_path):
    _write_cohort_metadata(tmp_path, [_cohort_row(1), _cohort_row(1)])
    with pytest.raises(CohortResolutionError):
        load_origin_metadata(AREA, root=tmp_path)


def test_profile_cohort_ids_and_accounting_keep_profiles_separate(tmp_path):
    rows = [
        _cohort_row(1, eligible=True, dim=True, ind=True),
        _cohort_row(2, eligible=True, dim=True, ind=True),
        _cohort_row(3, eligible=False, dim=False, ind=False),
        _cohort_row(4, eligible=True, dim=True, ind=False),
        _cohort_row(5, eligible=True, dim=False, ind=True),
    ]
    _write_cohort_metadata(tmp_path, rows)
    metadata = load_origin_metadata(AREA, root=tmp_path)

    dim_ids = profile_cohort_ids(metadata, PROFILE_DIMENSION)
    ind_ids = profile_cohort_ids(metadata, PROFILE_INDICATOR)
    assert len(dim_ids) == 3 and len(ind_ids) == 3
    assert dim_ids != ind_ids  # the profiles are not merged

    accounting = cohort_accounting(metadata, PROFILE_DIMENSION)
    assert accounting["total_origins"] == 5
    assert accounting["eligible_origins"] == 4
    assert accounting["included_in_profile"] == 3
    assert accounting["excluded_origins"] == 2
    assert accounting["excluded_not_eligible"] == 1
    assert accounting["profile_label"] == "dimension_level"


def test_profile_cohort_comparison_documents_identity(tmp_path):
    _write_cohort_metadata(tmp_path, [_cohort_row(i) for i in range(1, 4)])
    metadata = load_origin_metadata(AREA, root=tmp_path)
    comparison = profile_cohort_comparison(metadata)
    # The two profiles share identical eligible ids here; the finding is documented.
    assert comparison["profiles_have_identical_origin_ids"] is True
    assert comparison["eligible_equals_dimension"] is True
    assert comparison["eligible_equals_indicator"] is True
    assert comparison["dimension_only_ids"] == 0


def test_load_origin_cohort_metric_uses_profile_cohort(tmp_path):
    rows = [_cohort_row(i, eligible=(i != 3), dim=(i != 3), ind=(i != 3)) for i in range(1, 5)]
    _write_cohort_metadata(tmp_path, rows)
    metric, accounting = load_origin_cohort_metric(AREA, PROFILE_DIMENSION, root=tmp_path)
    assert len(metric) == accounting["included_in_profile"] == 3
    assert metric[ORIGIN_ID].is_unique
    assert set(metric[ORIGIN_ID]).isdisjoint({f"{AREA}_orig_00003"})


def test_write_validation_diagnostics_emits_profile_sections(tmp_path):
    section = build_profile_section(
        profile=PROFILE_DIMENSION,
        cohort={
            "total_origins": 5,
            "eligible_origins": 4,
            "included_in_profile": 3,
            "excluded_origins": 2,
            "excluded_not_eligible": 1,
        },
        excluded_missing_coordinates=1,
        evaluation={
            "metric_crs": "EPSG:32636",
            "candidate_block_sizes_m": [250, 500],
            "evaluations": [{"block_size_m": 500.0, "max_feasible_folds": 4}],
        },
        recommendation={"recommended": {"block_size_m": 500.0, "n_folds": 4}},
    )
    written = write_validation_diagnostics(
        AREA, {PROFILE_DIMENSION: section}, out_dir=tmp_path
    )
    payload = json.loads(written["diagnostics"].read_text(encoding="utf-8"))
    assert payload["phase"] == "8.3"
    assert payload["phase_revision"] == "8.3.1"
    assert payload["study_area_id"] == AREA
    assert payload["spatial_gap"]["enforced_gap_min_m"] == 0.0
    assert payload["spatial_gap"]["candidate_gap_values_m"] == list(SPATIAL_GAP_CANDIDATES_M)
    entry = payload["profiles"][PROFILE_DIMENSION]
    assert entry["profile_label"] == "dimension_level"
    assert entry["cohort"]["excluded_missing_coordinates"] == 1
    assert entry["cohort"]["excluded_not_eligible"] == 1
    assert entry["separation"]["enforced_gap_min_m"] == 0.0


# ---------------------------------------------------------------------------
# Phase 8.3.1 — actual geographic distances between folds
# ---------------------------------------------------------------------------
def test_nearest_distances_uses_actual_origin_locations():
    from_xy = np.array([[0.0, 0.0], [1000.0, 0.0]])
    to_xy = np.array([[300.0, 0.0], [1400.0, 0.0]])
    nearest = _nearest_distances(from_xy, to_xy)
    assert nearest.tolist() == pytest.approx([300.0, 400.0])
    # An empty target set yields infinity — no representative point is fabricated.
    assert np.isinf(_nearest_distances(from_xy, np.empty((0, 2)))).all()


def test_fold_separation_reports_true_minimum_not_centroid_distance():
    frame = pd.DataFrame(
        {
            ORIGIN_ID: ["a", "b", "c", "d"],
            METRIC_X_COLUMN: [0.0, 200.0, 800.0, 1200.0],
            METRIC_Y_COLUMN: [0.0, 0.0, 0.0, 0.0],
            FOLD_ID_COLUMN: [0, 0, 1, 1],
        }
    )
    metrics = _fold_separation_metrics(frame)
    # The true closest cross-fold origin pair (a=0 vs c=800 is 800; a vs d=1200;
    # b=200 vs c=800 is 600; b vs d=1000) -> 600 m, NOT the centroid distance.
    assert metrics["min_inter_fold_origin_distance_m"] == pytest.approx(600.0)
    # mean over origins of the distance to the nearest other-fold origin.
    assert metrics["mean_inter_fold_nearest_origin_distance_m"] == pytest.approx(750.0)
    # Centroid distance (fold centroids at x=100 and x=1000) is a representative
    # point and is larger than the true minimum geometry distance.
    assert metrics["min_inter_fold_centroid_distance_m"] == pytest.approx(900.0)
    assert (
        metrics["min_inter_fold_centroid_distance_m"]
        > metrics["min_inter_fold_origin_distance_m"]
    )


def test_min_inter_fold_distance_is_boundary_dominated_near_constant():
    # Root cause of the ~constant separation score: whole-block folds are
    # contiguous, so the closest cross-fold pair is always ~one origin grid cell.
    blocks = assign_spatial_blocks(_metric_grid(spacing=300.0), 500.0)
    observed = [
        build_spatial_folds(blocks, n_folds=n, block_size_m=500.0)[1][
            "min_inter_fold_origin_distance_m"
        ]
        for n in (2, 3, 4)
    ]
    assert all(value == pytest.approx(300.0) for value in observed)


# ---------------------------------------------------------------------------
# Phase 8.3.1 — optional train/validation spatial gap (exclude-only)
# ---------------------------------------------------------------------------
def _gap_frame() -> pd.DataFrame:
    """Two folds 1,000 m apart; one training origin sits 900 m from validation."""
    return pd.DataFrame(
        {
            ORIGIN_ID: ["t0", "t1", "t2", "v0", "v1"],
            METRIC_X_COLUMN: [0.0, 1000.0, 2000.0, 100.0, 1100.0],
            METRIC_Y_COLUMN: [0.0, 0.0, 0.0, 0.0, 0.0],
            BLOCK_ID_COLUMN: ["b0", "b1", "b2", "b3", "b4"],
            FOLD_ID_COLUMN: [0, 0, 0, 1, 1],
        }
    )


def test_apply_spatial_gap_excludes_only_nearby_training_origins():
    frame = _gap_frame()
    gap = apply_spatial_gap(frame, 500.0)
    assert gap["applied"] is True
    assert gap["gap_min_m"] == pytest.approx(500.0)
    # Fold 1 is held out; its training complement is {t0, t1, t2}.
    report = next(f for f in gap["folds"] if f["fold_id"] == 1)
    assert report["validation_origins"] == 2
    assert report["candidate_training_origins"] == 3
    assert report["retained_training_origins"] == 1  # only t2 (900 m away)
    assert report["excluded_training_origins"] == 2  # t0 (100 m) and t1 (100 m)
    assert report["retention_fraction"] == pytest.approx(1.0 / 3.0)
    assert report["retained_min_validation_distance_m"] == pytest.approx(900.0)
    assert gap["total_excluded_training_origins"] == 4
    assert gap["blocks_split_across_folds"] == 0


def test_apply_spatial_gap_boundary_is_inclusive():
    # A gap exactly equal to the nearest distance keeps the origin (>= compare).
    gap = apply_spatial_gap(_gap_frame(), 100.0)
    report = next(f for f in gap["folds"] if f["fold_id"] == 1)
    assert report["excluded_training_origins"] == 0
    assert report["retained_training_origins"] == 3


def test_apply_spatial_gap_zero_is_inert_and_backward_compatible():
    frame = _gap_frame()
    before = frame.copy(deep=True)
    gap = apply_spatial_gap(frame, 0.0)
    assert gap["applied"] is False
    assert gap["total_excluded_training_origins"] == 0
    assert all(f["retention_fraction"] == 1.0 for f in gap["folds"])
    assert all(f["excluded_training_origins"] == 0 for f in gap["folds"])
    # No origin is moved, imputed or mutated.
    pd.testing.assert_frame_equal(frame, before)


def test_apply_spatial_gap_rejects_invalid_gap_values():
    for bad in (-1.0, float("nan"), float("inf")):
        with pytest.raises(SpatialValidationError):
            apply_spatial_gap(_gap_frame(), bad)


def test_apply_spatial_gap_reports_block_integrity_separately():
    split = pd.DataFrame(
        {
            ORIGIN_ID: ["a", "b"],
            METRIC_X_COLUMN: [0.0, 10.0],
            METRIC_Y_COLUMN: [0.0, 0.0],
            BLOCK_ID_COLUMN: ["b0", "b0"],  # one block, two folds -> violation
            FOLD_ID_COLUMN: [0, 1],
        }
    )
    gap = apply_spatial_gap(split, 100.0)
    assert gap["blocks_split_across_folds"] == 1


def test_gap_never_places_an_origin_in_both_partitions():
    blocks = assign_spatial_blocks(_metric_grid(spacing=300.0), 500.0)
    folds, _ = build_spatial_folds(blocks, n_folds=3, block_size_m=500.0)
    # Fold membership is a partition, so a held-out fold never overlaps training.
    assert folds[ORIGIN_ID].is_unique
    for fold_id in sorted(folds[FOLD_ID_COLUMN].unique()):
        val_ids = set(folds.loc[folds[FOLD_ID_COLUMN] == fold_id, ORIGIN_ID])
        train_ids = set(folds.loc[folds[FOLD_ID_COLUMN] != fold_id, ORIGIN_ID])
        assert val_ids.isdisjoint(train_ids)
        assert val_ids | train_ids == set(folds[ORIGIN_ID])
    gap = apply_spatial_gap(folds, 400.0)
    assert 0.0 <= gap["min_retention_fraction"] <= 1.0
    assert gap["total_excluded_training_origins"] >= 0


def test_gap_candidate_values_are_evidence_based_and_ordered():
    assert 0 in SPATIAL_GAP_CANDIDATES_M  # not enforced (default)
    assert ORIGIN_GRID_SPACING_M in SPATIAL_GAP_CANDIDATES_M  # one grid cell
    assert SPATIAL_GAP_CANDIDATES_M == tuple(sorted(SPATIAL_GAP_CANDIDATES_M))
    assert set(SPATIAL_GAP_CANDIDATES_M).issubset({0, 250, 500})


# ---------------------------------------------------------------------------
# Phase 8.3.1 — evaluation, feasibility and recommendation accounting
# ---------------------------------------------------------------------------
def test_evaluation_reports_gap_accounting_per_fold():
    grid = _metric_grid(spacing=300.0)
    config = _small_config(spatial_gap_min_m=250.0, min_retained_training_fraction=0.0)
    evaluation = evaluate_block_size_candidates(grid, config)
    found = False
    for block in evaluation["evaluations"]:
        for candidate in block["candidate_folds"]:
            if "gap" not in candidate:
                continue
            found = True
            gap = candidate["gap"]
            assert gap["applied"] is True
            assert gap["blocks_split_across_folds"] == 0
            total = block["n_origins"]
            for report in gap["folds"]:
                assert (
                    report["retained_training_origins"]
                    + report["excluded_training_origins"]
                    == report["candidate_training_origins"]
                )
                assert (
                    report["candidate_training_origins"] + report["validation_origins"]
                    == total
                )
    assert found


def test_evaluation_without_gap_adds_no_gap_key():
    grid = _metric_grid(spacing=300.0)
    evaluation = evaluate_block_size_candidates(grid, _small_config())
    for block in evaluation["evaluations"]:
        for candidate in block["candidate_folds"]:
            assert "gap" not in candidate


def test_gap_marks_configuration_infeasible_when_retention_too_low():
    grid = _metric_grid(spacing=300.0)
    strict = _small_config(spatial_gap_min_m=500.0, min_retained_training_fraction=1.0)
    evaluation = evaluate_block_size_candidates(grid, strict)
    reasons = [
        c["reason"]
        for block in evaluation["evaluations"]
        for c in block["candidate_folds"]
        if not c["feasible"] and "spatial gap" in c.get("reason", "")
    ]
    assert reasons
    assert all("discarding" in reason for reason in reasons)


def test_gap_keeps_configuration_feasible_with_lenient_threshold():
    grid = _metric_grid(spacing=300.0)
    lenient = _small_config(spatial_gap_min_m=500.0, min_retained_training_fraction=0.0)
    evaluation = evaluate_block_size_candidates(grid, lenient)
    assert any(
        c["feasible"] for block in evaluation["evaluations"] for c in block["candidate_folds"]
    )


def test_fold_separation_component_uses_retention_when_gap_enforced():
    config = _small_config(spatial_gap_min_m=500.0)
    metrics = {
        "n_folds": 4,
        "mean_fold_size": 10.0,
        "min_fold_size": 10,
        "single_origin_block_fraction": 0.0,
        "min_inter_fold_origin_distance_m": 250.0,
        "min_retained_training_fraction": 0.8,
    }
    components, _ = _score_configuration(metrics, config)
    assert components["fold_separation"] == pytest.approx(0.8)


def test_fold_separation_component_uses_legacy_distance_without_gap():
    config = _small_config()  # spatial_gap_min_m == 0
    metrics = {
        "n_folds": 4,
        "mean_fold_size": 10.0,
        "min_fold_size": 10,
        "single_origin_block_fraction": 0.0,
        "min_inter_fold_origin_distance_m": 250.0,
        "min_retained_training_fraction": None,
    }
    components, _ = _score_configuration(metrics, config)
    assert components["fold_separation"] == pytest.approx(250.0 / SEPARATION_REFERENCE_M)


def test_recommendation_reports_gap_status_when_enforced():
    grid = _metric_grid(spacing=300.0)
    config = _small_config(spatial_gap_min_m=250.0, min_retained_training_fraction=0.0)
    evaluation = evaluate_block_size_candidates(grid, config)
    recommendation = recommend_fold_configuration(evaluation, config)
    best = recommendation["recommended"]
    assert best is not None
    assert best["meets_spatial_gap_min"] is not None
    assert best["gap_min_m"] == pytest.approx(250.0)
    assert "retention" in recommendation["rationale"]
    assert best["component_scores"]["fold_separation"] == pytest.approx(
        best["min_retained_training_fraction"]
    )


def test_recommendation_without_gap_reports_no_gap_status():
    grid = _metric_grid(spacing=300.0)
    config = _small_config()
    evaluation = evaluate_block_size_candidates(grid, config)
    recommendation = recommend_fold_configuration(evaluation, config)
    best = recommendation["recommended"]
    assert best["meets_spatial_gap_min"] is None
    assert best["gap_min_m"] == 0.0
    assert best["min_retained_training_fraction"] is None
    assert "legacy" in recommendation["rationale"]


def test_profile_sections_keep_profiles_separate_and_record_gap(tmp_path):
    cohort = {
        "total_origins": 5,
        "eligible_origins": 4,
        "included_in_profile": 3,
        "excluded_origins": 2,
        "excluded_not_eligible": 1,
    }

    def _section(profile: str) -> dict:
        return build_profile_section(
            profile=profile,
            cohort=cohort,
            excluded_missing_coordinates=0,
            evaluation={
                "metric_crs": "EPSG:32636",
                "candidate_block_sizes_m": [500],
                "evaluations": [],
            },
            recommendation={"recommended": None},
            spatial_gap_min_m=250.0,
            min_retained_training_fraction=0.5,
        )

    dim = _section(PROFILE_DIMENSION)
    ind = _section(PROFILE_INDICATOR)
    assert dim["cohort_column"] == DIMENSION_INCLUSION_COLUMN
    assert ind["cohort_column"] == INDICATOR_INCLUSION_COLUMN
    assert dim["separation"]["enforced_gap_min_m"] == 250.0
    assert ind["separation"]["enforced_gap_min_m"] == 250.0

    written = write_validation_diagnostics(
        AREA,
        {PROFILE_DIMENSION: dim, PROFILE_INDICATOR: ind},
        spatial_gap_min_m=250.0,
        min_retained_training_fraction=0.5,
        out_dir=tmp_path,
    )
    payload = json.loads(written["diagnostics"].read_text(encoding="utf-8"))
    assert payload["phase_revision"] == "8.3.1"
    assert payload["spatial_gap"]["enforced_gap_min_m"] == 250.0
    assert set(payload["profiles"]) == {PROFILE_DIMENSION, PROFILE_INDICATOR}


# ---------------------------------------------------------------------------
# Feature redundancy formula audit
# ---------------------------------------------------------------------------
def test_dependency_groups_are_a_through_d():
    groups = dependency_groups()
    assert [g.group_id for g in groups] == ["A", "B", "C", "D"]


def test_all_groups_reference_only_indicator_features_and_validate():
    for group in dependency_groups():
        assert set(group.features).issubset(set(INDICATOR_FEATURES))
        validate_group(group)  # must not raise


def test_get_dependency_group_unknown_raises():
    with pytest.raises(FeatureDependencyError):
        get_dependency_group("Z")


def test_groups_for_feature_finds_membership():
    assert "A" in groups_for_feature("intersection_density_per_sqkm")
    assert "B" in groups_for_feature("local_network_density_km_per_sqkm")
    assert groups_for_feature("acc_band_5m_score") == ()


def test_shared_denominator_groups_cited():
    group_a = get_dependency_group("A")
    group_b = get_dependency_group("B")
    assert any(r.dependency_type == "shared_denominator" for r in group_a.relationships)
    assert any(r.dependency_type == "shared_denominator" for r in group_b.relationships)
    assert "0.785398" in group_a.formulas[2].definition
    assert "0.785398" in group_b.formulas[1].definition


def test_validate_group_rejects_unknown_feature():
    group = get_dependency_group("A")
    broken = group.__class__(
        group_id="A",
        title=group.title,
        features=group.features + ("not_a_feature",),
        source_variables=group.source_variables,
        formulas=group.formulas,
        relationships=group.relationships,
        clustering_implications=group.clustering_implications,
        recommendation=group.recommendation,
        evidence=group.evidence,
    )
    with pytest.raises(FeatureDependencyError):
        validate_group(broken)


def test_group_c_declares_source_variables_distinct_from_output_features():
    group_c = get_dependency_group("C")
    # The audited output features are the two percentages ...
    assert group_c.features == ("three_way_plus_pct", "non_dead_end_pct")
    # ... and the shared numerator/denominator are external source variables.
    assert set(group_c.source_variables) == {"local_intersections_3plus", "local_real_nodes"}
    assert set(group_c.features).isdisjoint(group_c.source_variables)
    validate_group(group_c)  # must not raise


def test_validate_group_accepts_relationship_endpoint_that_is_a_source_variable():
    group_c = get_dependency_group("C")
    # ``local_intersections_3plus`` is referenced by a relationship but is only a
    # declared source variable, not an output feature. This must validate cleanly.
    endpoint_features = {
        f for r in group_c.relationships for f in (r.feature_a, r.feature_b)
    }
    assert "local_intersections_3plus" in endpoint_features
    assert "local_intersections_3plus" not in group_c.features
    validate_group(group_c)


def test_validate_group_rejects_undeclared_relationship_endpoint():
    group_c = get_dependency_group("C")
    broken = group_c.__class__(
        group_id="C",
        title=group_c.title,
        features=group_c.features,
        source_variables=group_c.source_variables,
        formulas=group_c.formulas,
        relationships=group_c.relationships
        + (
            PairRelationship(
                feature_a="three_way_plus_pct",
                feature_b="mystery_variable",
                dependency_type="shared_source_variables",
                explanation="unknown endpoint",
            ),
        ),
        clustering_implications=group_c.clustering_implications,
        recommendation=group_c.recommendation,
        evidence=group_c.evidence,
    )
    with pytest.raises(FeatureDependencyError):
        validate_group(broken)


def test_dependency_report_is_descriptive_and_removes_nothing():
    report = build_dependency_report()
    assert report["no_feature_removed"] is True
    assert report["phase"] == "8.3"
    assert len(report["groups"]) == 4
    assert set(report["dependency_types"]) == set(DEPENDENCY_TYPES)
    assert set(report["recommendations"]) == set(RECOMMENDATIONS)
    assert report["special_case"]["feature"] == "active_categories_15m"


def test_active_categories_special_case_is_retained():
    assert ACTIVE_CATEGORIES_ASSESSMENT.recommendation == "retain"
    assert ACTIVE_CATEGORIES_ASSESSMENT.conclusion == "legitimate_structural_property"
    assert ACTIVE_CATEGORIES_ASSESSMENT.evidence == "verified_by_source_inspection"


# ---------------------------------------------------------------------------
# Configuration sanity
# ---------------------------------------------------------------------------
def test_default_spatial_config_block_sizes_are_positive_and_ordered():
    sizes = DEFAULT_SPATIAL_CONFIG.candidate_block_sizes_m
    assert all(s > 0 for s in sizes)
    assert list(sizes) == sorted(sizes)
    assert DEFAULT_SPATIAL_CONFIG.min_folds >= 2
