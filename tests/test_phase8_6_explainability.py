"""Phase 8.6 — clustering explainability tests.

Two fixture families are used, mirroring ``tests/test_phase8_5_validation.py``:

* **Synthetic in-memory** fixtures (raw feature frames, label dictionaries,
  metric coordinate frames and Phase 8.5 evidence mappings) for the pure
  profile / distinction / interpretation / stability functions.
* A **synthetic on-disk project** built inside ``tmp_path`` (Phase 8.1 metadata
  and feature CSVs, Phase 8.4 baseline clustering outputs and Phase 8.5
  stability artifacts) so the full Phase 8.6 pipeline can be exercised offline
  without reading or touching any real Phase 2–8.5 artifact.

Nothing here trains a model, fabricates a result or reads the real project
artifacts. The tests are authored but **not executed** as part of the Phase 8.6
task (the task is implementation-only).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from geospatial.clustering.feature_matrix import (
    ALLOWED_STUDY_AREAS,
    DIMENSION_FEATURES,
    FORBIDDEN_FEATURE_COLUMNS,
    INDICATOR_FEATURES,
    ORIGIN_ID,
    DisallowedStudyAreaError,
    DuplicateOriginError,
    MissingOriginIdError,
    MissingSourceColumnError,
)
from geospatial.clustering.feature_quality import (
    PROFILE_DIMENSION,
    PROFILE_INDICATOR,
    PROFILE_LABELS,
)
from geospatial.clustering.spatial_validation import (
    METRIC_CRS,
    METRIC_X_COLUMN,
    METRIC_Y_COLUMN,
)
from geospatial.clustering.unsupervised_clustering import (
    ALGORITHM_KMEANS,
    NOISE_LABEL,
)
from geospatial.clustering.clustering_validation import (
    GAP_INTERPRETATION_NOTE,
    VALIDATION_CAVEATS,
)
from geospatial.clustering.explainability import (
    AREA_WIDE_SCOPE,
    BANNED_INTERPRETATION_TOKENS,
    CLUSTER_SCOPE,
    DEFAULT_CONFIG,
    DEFAULT_GAPS_M,
    DIMENSION_OF_INDICATOR,
    DISTINCTION_METHOD_NOTE,
    EXPLAINABILITY_FORBIDDEN_FEATURES,
    EXPLAINABILITY_SAFEGUARDS,
    FEATURE_DIMENSION_FAMILY,
    GEOGRAPHIC_CONTEXT_NOTE,
    PROFILE_COMPARISON_NOTE,
    STABILITY_CONFIDENCE_EVIDENCE,
    STABILITY_CONFIDENCE_RULE,
    ClusterInputValidationError,
    ExplainabilityConfig,
    ExplainabilityError,
    InvalidExplainabilityFeatureError,
    MissingExplainabilityArtifactError,
    NonNeutralLabelError,
    OriginAlignmentError,
    ProfileExplainabilityResult,
    assert_explainable_features,
    assert_neutral_label,
    assert_origin_alignment,
    build_area_explainability_entry,
    build_area_wide_profile,
    build_cluster_feature_profile,
    build_cluster_interpretation_summaries,
    build_distinction_metrics,
    build_geographic_context,
    build_stability_aware_interpretation,
    compare_profiles_within_area,
    explain_area_profile,
    load_stability_evidence,
    rank_distinguishing_features,
    resolve_gap_comparison_path,
    resolve_phase8_6_output_dir,
    resolve_stability_dir,
    resolve_stability_metadata_path,
    resolve_stability_summary_path,
    run_phase8_6,
    validate_and_load_reference_clustering,
    write_profile_explainability_outputs,
)

AREA_A = "heliopolis"

# Synthetic grid geometry (a compact lattice around Cairo; reprojected to
# EPSG:32636 by the Phase 8.3.1 loaders).
_N_SIDE = 10
_LON0 = 31.30
_LAT0 = 30.10
_STEP = 0.002
#: Feature blob boundary: origins to the "left" (column < _SPLIT) get low
#: feature values, origins to the "right" get high values.
_SPLIT = 5


# ---------------------------------------------------------------------------
# Synthetic in-memory builders
# ---------------------------------------------------------------------------
def _raw_frame(labels: dict[str, int], feature_values: dict[str, list[float]]) -> pd.DataFrame:
    data = {ORIGIN_ID: list(labels.keys())}
    data.update({name: list(values) for name, values in feature_values.items()})
    return pd.DataFrame(data)


def _split_frame():
    """A single strong separation on ``feature_a``; ``feature_b`` is inert."""
    ids = [f"a{i}" for i in range(5)] + [f"b{i}" for i in range(5)]
    labels = {f"a{i}": 0 for i in range(5)} | {f"b{i}": 1 for i in range(5)}
    frame = _raw_frame(
        labels,
        {
            "feature_a": [0.0, 1.0, 2.0, 3.0, 4.0, 100.0, 101.0, 102.0, 103.0, 104.0],
            "feature_b": [5.0] * 10,
        },
    )
    return frame, labels


def _cluster_grid_frame(
    n_clusters: int,
    per_cluster: int,
    feature_names: tuple[str, ...] = ("feature_a",),
):
    """A frame with ``n_clusters`` well-separated clusters of ``per_cluster`` each.

    Every cluster has a distinct location along each feature so the separation is
    always defined; within-cluster values vary so the pooled spread is non-zero.
    Used to prove the distinction table emits exactly ``clusters x features`` rows
    regardless of how many origins each cluster contains (FIX 1).
    """
    ids: list[str] = []
    labels: dict[str, int] = {}
    columns: dict[str, list[float]] = {name: [] for name in feature_names}
    for cluster in range(n_clusters):
        for i in range(per_cluster):
            oid = f"c{cluster}_o{i:03d}"
            ids.append(oid)
            labels[oid] = cluster
            for k, name in enumerate(feature_names):
                columns[name].append(float(cluster) * 100.0 + float((i * 7 + k) % 13))
    frame = pd.DataFrame({ORIGIN_ID: ids, **columns})
    return frame, labels


# ---------------------------------------------------------------------------
# Synthetic on-disk project fixture
# ---------------------------------------------------------------------------
@dataclass
class SyntheticProject:
    root: Path
    output_dir: Path
    origin_ids: list[str]
    labels: dict[str, int]


def _grid_ids() -> list[str]:
    return [f"{AREA_A}_o{i:02d}{j:02d}" for i in range(_N_SIDE) for j in range(_N_SIDE)]


def _reference_label(j_index: int) -> int:
    return 0 if j_index < _SPLIT else 1


def _write_features(path: Path, origin_ids, features, j_of, i_of) -> None:
    data = {ORIGIN_ID: origin_ids}
    for k, feature in enumerate(features):
        if k == 0:
            # Strong two-blob separation along the column axis. A small
            # within-group offset (from the row index) keeps the pooled
            # within-group spread non-zero, so the standardized separation is
            # *defined* (a constant-within-group blob would leave the separation
            # undefined under the conservative Phase 8.6 rules and could never be
            # a distinguishing feature) while still separating strongly.
            data[feature] = [
                (0.0 if j_of[o] < _SPLIT else 100.0) + float(i_of[o] % 5)
                for o in origin_ids
            ]
        else:
            data[feature] = [
                float((i_of[o] * 3 + j_of[o] * 7 + k) % 17) for o in origin_ids
            ]
    pd.DataFrame(data).to_csv(path, index=False)


def _write_phase8_4_outputs(root: Path, profile: str, origin_ids, labels) -> None:
    stem = f"{AREA_A}_{PROFILE_LABELS[profile]}"
    profile_dir = (
        root / "data" / "processed" / "ml" / "phase8_4" / AREA_A / PROFILE_LABELS[profile]
    )
    profile_dir.mkdir(parents=True, exist_ok=True)
    features = DIMENSION_FEATURES if profile == PROFILE_DIMENSION else INDICATOR_FEATURES

    pd.DataFrame(
        {
            ORIGIN_ID: origin_ids,
            "cluster_label": [labels[o] for o in origin_ids],
            "is_noise": [False] * len(origin_ids),
        }
    ).to_csv(profile_dir / f"{stem}_clusters.csv", index=False)

    (profile_dir / f"{stem}_selection.json").write_text(
        json.dumps(
            {
                "phase": "8.4",
                "study_area_id": AREA_A,
                "profile": profile,
                "feature_names": list(features),
                "recommended_configuration": {
                    "algorithm": ALGORITHM_KMEANS,
                    "n_clusters_param": 2,
                    "n_clusters": 2,
                    "valid": True,
                    "feasible": True,
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (profile_dir / f"{stem}_preprocessing.json").write_text(
        json.dumps(
            {
                "profile": profile,
                "feature_names": list(features),
                "scaler": "standard",
                "n_input_rows": len(origin_ids),
                "n_retained_rows": len(origin_ids),
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def _gap_summary(
    gap_m: int,
    *,
    mean_val_ari: float,
    min_retention_fraction: float,
    n_folds_total: int = 2,
    n_folds_infeasible: int = 0,
    infeasible_reasons: list[str] | None = None,
    n_validation_origins: int = 100,
) -> dict:
    n_feasible = n_folds_total - n_folds_infeasible
    return {
        "gap_m": gap_m,
        "n_folds_total": n_folds_total,
        "n_folds_feasible": n_feasible,
        "n_folds_infeasible": n_folds_infeasible,
        "infeasible_reasons": list(infeasible_reasons or []),
        "mean_val_ari": mean_val_ari,
        "min_val_ari": mean_val_ari,
        "max_val_ari": mean_val_ari,
        "mean_val_nmi": mean_val_ari,
        "mean_consistency": mean_val_ari,
        "pooled_consistency": mean_val_ari,
        "min_retention_fraction": min_retention_fraction,
        "mean_retention_fraction": min_retention_fraction,
        "total_excluded_training": 0,
        "n_validation_origins": n_validation_origins,
        "n_scored_validation_origins": n_validation_origins,
        "n_unassigned_validation_origins": 0,
        "assignment_method": "kmeans_native_predict",
        "assignment_supported": True,
        "gap_interpretation": GAP_INTERPRETATION_NOTE,
    }


def _write_phase8_5_outputs(
    root: Path,
    profile: str,
    *,
    gap0: dict,
    gap500: dict,
    limitations: list[str] | None = None,
) -> None:
    stem = f"{AREA_A}_{PROFILE_LABELS[profile]}"
    profile_dir = (
        root / "data" / "processed" / "ml" / "phase8_5" / AREA_A / PROFILE_LABELS[profile]
    )
    profile_dir.mkdir(parents=True, exist_ok=True)

    (profile_dir / f"{stem}_stability_summary.json").write_text(
        json.dumps(
            {
                "phase": "8.5",
                "study_area_id": AREA_A,
                "profile": profile,
                "profile_label": PROFILE_LABELS[profile],
                "reference": {
                    "algorithm": ALGORITHM_KMEANS,
                    "n_clusters": 2,
                    "role": "descriptive reference clustering (not independent ground truth)",
                },
                "gap_summaries": {"0": gap0, "500": gap500},
                "pairwise_training_agreement": {"0": {}, "500": {}},
                "limitations": list(limitations or []),
                "caveats": {
                    "area": VALIDATION_CAVEATS[AREA_A],
                    "global": VALIDATION_CAVEATS["global"],
                },
                "gap_interpretation": GAP_INTERPRETATION_NOTE,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    (profile_dir / f"{stem}_validation_metadata.json").write_text(
        json.dumps(
            {
                "phase": "8.5",
                "coverage": {
                    "reference_origins": 100,
                    "metric_crs": METRIC_CRS,
                },
                "caveats": {
                    "area": VALIDATION_CAVEATS[AREA_A],
                    "global": VALIDATION_CAVEATS["global"],
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    pd.DataFrame(
        [
            {"gap_m": 0, "mean_val_ari": gap0["mean_val_ari"], "min_retention_fraction": gap0["min_retention_fraction"]},
            {"gap_m": 500, "mean_val_ari": gap500["mean_val_ari"], "min_retention_fraction": gap500["min_retention_fraction"]},
        ]
    ).to_csv(profile_dir / f"{stem}_gap_comparison.csv", index=False)


@pytest.fixture()
def synthetic_project(tmp_path: Path) -> SyntheticProject:
    """Build a minimal but complete on-disk project for Phase 8.6."""
    root = tmp_path
    ml = root / "data" / "processed" / "ml"
    ml.mkdir(parents=True, exist_ok=True)

    origin_ids = _grid_ids()
    i_of: dict[str, int] = {}
    j_of: dict[str, int] = {}
    lons: list[float] = []
    lats: list[float] = []
    for i in range(_N_SIDE):
        for j in range(_N_SIDE):
            oid = f"{AREA_A}_o{i:02d}{j:02d}"
            i_of[oid] = i
            j_of[oid] = j
            lons.append(_LON0 + j * _STEP)
            lats.append(_LAT0 + i * _STEP)

    # Phase 8.1 metadata: every origin eligible and included in both matrices.
    pd.DataFrame(
        {
            ORIGIN_ID: origin_ids,
            "orig_lon": lons,
            "orig_lat": lats,
            "eligibility_status": ["eligible"] * len(origin_ids),
            "included_in_dimension_matrix": [True] * len(origin_ids),
            "included_in_indicator_matrix": [True] * len(origin_ids),
        }
    ).to_csv(ml / f"{AREA_A}_feature_metadata.csv", index=False)

    # Phase 8.1 feature matrices (per profile).
    _write_features(ml / f"{AREA_A}_dimension_features.csv", origin_ids, DIMENSION_FEATURES, j_of, i_of)
    _write_features(ml / f"{AREA_A}_indicator_features.csv", origin_ids, INDICATOR_FEATURES, j_of, i_of)

    # Descriptive (full-data) reference labels mirroring the feature blobs.
    labels = {oid: _reference_label(j_of[oid]) for oid in origin_ids}
    for profile in (PROFILE_DIMENSION, PROFILE_INDICATOR):
        _write_phase8_4_outputs(root, profile, origin_ids, labels)
        _write_phase8_5_outputs(
            root,
            profile,
            gap0=_gap_summary(0, mean_val_ari=0.90, min_retention_fraction=1.0),
            gap500=_gap_summary(500, mean_val_ari=0.85, min_retention_fraction=0.90),
        )

    return SyntheticProject(
        root=root,
        output_dir=tmp_path / "phase8_6_out",
        origin_ids=origin_ids,
        labels=labels,
    )


def _phase8_4_profile_dir(project: SyntheticProject, profile: str = PROFILE_DIMENSION) -> Path:
    return (
        project.root / "data" / "processed" / "ml" / "phase8_4" / AREA_A
        / PROFILE_LABELS[profile]
    )


def _phase8_4_path(
    project: SyntheticProject, suffix: str, profile: str = PROFILE_DIMENSION
) -> Path:
    stem = f"{AREA_A}_{PROFILE_LABELS[profile]}"
    return _phase8_4_profile_dir(project, profile) / f"{stem}_{suffix}"


def _patch_clusters(
    project: SyntheticProject, mutator, profile: str = PROFILE_DIMENSION
) -> None:
    """Rewrite the Phase 8.4 clusters CSV via ``mutator(frame) -> frame``."""
    path = _phase8_4_path(project, "clusters.csv", profile)
    mutator(pd.read_csv(path)).to_csv(path, index=False)


def _evidence(
    gap_summaries: dict | None = None,
    *,
    present: bool = True,
    **extra,
) -> dict:
    """Build a minimal Phase 8.6 stability-evidence mapping (no filesystem).

    ``present=True`` represents *complete* supporting evidence (summary +
    validation metadata + gap comparison + pairwise training agreement for every
    configured gap), so the conservative confidence rule can reach
    ``supported_across_folds``. Pass ``present=False`` or override the individual
    ``*_present`` flags to exercise the downgrade paths.
    """
    evidence = {
        "study_area_id": AREA_A,
        "profile": PROFILE_DIMENSION,
        "profile_label": PROFILE_LABELS[PROFILE_DIMENSION],
        "stability_summary_present": present,
        "validation_metadata_present": present,
        "gap_comparison_present": present,
        "missing_artifacts": [],
        "gap_summaries": gap_summaries or {},
        "pairwise_training_agreement": (
            {str(int(g)): {"n_folds": 2} for g in DEFAULT_GAPS_M} if present else {}
        ),
        "limitations": [],
        "caveats": {},
        "gap_interpretation": GAP_INTERPRETATION_NOTE,
    }
    evidence.update(extra)
    return evidence


# ---------------------------------------------------------------------------
# 1. Constants, notes and path helpers
# ---------------------------------------------------------------------------
def test_default_gaps_are_sensitivity_configs():
    assert DEFAULT_GAPS_M == (0, 500)


def test_forbidden_features_superset_of_phase8_1():
    assert EXPLAINABILITY_FORBIDDEN_FEATURES >= set(FORBIDDEN_FEATURE_COLUMNS)
    for column in (
        "walkability_score",
        "origin_id",
        "study_area_id",
        METRIC_X_COLUMN,
        METRIC_Y_COLUMN,
        "spatial_block_id",
        "spatial_fold_id",
        "cluster_label",
        "is_noise",
    ):
        assert column in EXPLAINABILITY_FORBIDDEN_FEATURES


def test_profiles_are_disjoint_from_forbidden_columns():
    assert set(DIMENSION_FEATURES).isdisjoint(EXPLAINABILITY_FORBIDDEN_FEATURES)
    assert set(INDICATOR_FEATURES).isdisjoint(EXPLAINABILITY_FORBIDDEN_FEATURES)


def test_dimension_family_mapping_is_complete():
    # Every indicator maps to a documented parent dimension...
    assert set(DIMENSION_OF_INDICATOR) == set(INDICATOR_FEATURES)
    assert set(DIMENSION_OF_INDICATOR.values()) <= set(DIMENSION_FEATURES)
    # ...and dimension features map to themselves.
    for dimension in DIMENSION_FEATURES:
        assert FEATURE_DIMENSION_FAMILY[dimension] == dimension
    for indicator in INDICATOR_FEATURES:
        assert FEATURE_DIMENSION_FAMILY[indicator] == DIMENSION_OF_INDICATOR[indicator]


def test_output_dir_does_not_overlap_phase8_4_or_8_5(tmp_path: Path):
    out = resolve_phase8_6_output_dir(tmp_path)
    assert out.name == "phase8_6"
    assert out.parent.name == "ml"
    assert out != resolve_stability_dir(AREA_A, PROFILE_DIMENSION, tmp_path)


def test_stability_paths_point_into_phase8_5(synthetic_project):
    summary = resolve_stability_summary_path(AREA_A, PROFILE_DIMENSION, synthetic_project.root)
    metadata = resolve_stability_metadata_path(AREA_A, PROFILE_DIMENSION, synthetic_project.root)
    gap = resolve_gap_comparison_path(AREA_A, PROFILE_DIMENSION, synthetic_project.root)
    # The Phase 8.5 layout is phase8_5/{area}/{profile_label}/..., so the artifacts
    # live two levels below the phase8_5 directory (not immediately inside it).
    for path in (summary, metadata, gap):
        assert path.parent.name == PROFILE_LABELS[PROFILE_DIMENSION]
        assert path.parent.parent.name == AREA_A
        assert path.parent.parent.parent.name == "phase8_5"
        assert path.parent.parent.parent.parent.name == "ml"
    assert summary.name == f"{AREA_A}_dimension_level_stability_summary.json"
    assert metadata.name == f"{AREA_A}_dimension_level_validation_metadata.json"
    assert gap.name == f"{AREA_A}_dimension_level_gap_comparison.csv"


def test_documented_notes_reject_causal_and_cluster_id_matching_claims():
    assert "not causal" in DISTINCTION_METHOD_NOTE.lower()
    assert "No significance test is claimed" in DISTINCTION_METHOD_NOTE
    assert "NOT the same group" in PROFILE_COMPARISON_NOTE
    assert "No cluster-id matching is performed" in PROFILE_COMPARISON_NOTE
    assert "SUPPORTING CONTEXT only" in GEOGRAPHIC_CONTEXT_NOTE
    assert "no combined numeric confidence score" in STABILITY_CONFIDENCE_RULE
    assert "insufficient_evidence" in STABILITY_CONFIDENCE_RULE
    assert any("walkability_score" in s for s in EXPLAINABILITY_SAFEGUARDS)
    assert any("not supervised feature importance" in s for s in EXPLAINABILITY_SAFEGUARDS)


# ---------------------------------------------------------------------------
# 2. Guard rails: feature allowlisting and neutral labels
# ---------------------------------------------------------------------------
def test_assert_explainable_features_accepts_profile_members():
    assert_explainable_features(DIMENSION_FEATURES, PROFILE_DIMENSION)
    assert_explainable_features(INDICATOR_FEATURES, PROFILE_INDICATOR)


def test_assert_explainable_features_rejects_composite_target():
    with pytest.raises(InvalidExplainabilityFeatureError):
        assert_explainable_features(("walkability_score",), PROFILE_DIMENSION)


def test_assert_explainable_features_rejects_metric_and_design_columns():
    for column in (METRIC_X_COLUMN, METRIC_Y_COLUMN, "spatial_block_id", "spatial_fold_id", "cluster_label"):
        with pytest.raises(InvalidExplainabilityFeatureError):
            assert_explainable_features(("accessibility_score", column), PROFILE_DIMENSION)


def test_assert_explainable_features_rejects_cross_profile_features():
    # An indicator feature is not part of the dimension profile.
    with pytest.raises(InvalidExplainabilityFeatureError):
        assert_explainable_features(("acc_band_5m_score",), PROFILE_DIMENSION)


def test_assert_explainable_features_rejects_unknown_profile():
    with pytest.raises(ExplainabilityError):
        assert_explainable_features(DIMENSION_FEATURES, "mystery")


def test_assert_neutral_label_accepts_feature_derived_label():
    assert_neutral_label("Distinguishing profile: higher accessibility_score")
    assert_neutral_label("No clear distinguishing feature profile")


def test_assert_neutral_label_rejects_value_judgements():
    for text in ("high income cluster", "wealthy area", "unsafe neighbourhood", "crime hotspot"):
        with pytest.raises(NonNeutralLabelError):
            assert_neutral_label(text)
    assert {"income", "wealthy", "unsafe", "crime"} <= set(BANNED_INTERPRETATION_TOKENS)


# ---------------------------------------------------------------------------
# 3. Origin-id alignment (never by row position)
# ---------------------------------------------------------------------------
def test_assert_origin_alignment_is_by_id_and_reports_unclustered():
    frame, labels = _split_frame()
    # Drop one labelled origin from the feature table does NOT happen here;
    # instead add an extra unclustered feature row.
    extra = pd.DataFrame({ORIGIN_ID: ["z0"], "feature_a": [7.0], "feature_b": [7.0]})
    frame = pd.concat([frame, extra], ignore_index=True)
    report = assert_origin_alignment(frame, labels, "synthetic")
    assert report["alignment_key"] == ORIGIN_ID
    assert report["aligned_by_row_position"] is False
    assert report["n_unclustered_origins"] == 1
    assert report["unclustered_origin_ids_sample"] == ["z0"]


def test_assert_origin_alignment_raises_when_label_missing_from_features():
    frame, labels = _split_frame()
    labels = dict(labels)
    labels["ghost"] = 0  # clustered origin absent from the feature table
    with pytest.raises(OriginAlignmentError):
        assert_origin_alignment(frame, labels, "synthetic")


def test_assert_origin_alignment_rejects_duplicate_origin_ids():
    frame, labels = _split_frame()
    frame = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
    with pytest.raises(DuplicateOriginError):
        assert_origin_alignment(frame, labels, "synthetic")


def test_assert_origin_alignment_rejects_missing_origin_id_column():
    frame = pd.DataFrame({"feature_a": [1.0]})
    with pytest.raises(MissingSourceColumnError):
        assert_origin_alignment(frame, {"a": 0}, "synthetic")


def test_assert_origin_alignment_rejects_null_origin_id():
    ids = ["a0", "a1", "b0", "b1"]
    labels = {i: (0 if i.startswith("a") else 1) for i in ids}
    frame = _raw_frame(labels, {"feature_a": [0.0, 1.0, 2.0, 3.0]})
    frame.loc[0, ORIGIN_ID] = np.nan
    with pytest.raises(MissingOriginIdError):
        assert_origin_alignment(frame, labels, "synthetic")


# ---------------------------------------------------------------------------
# 4. §4.1 Cluster / area-wide feature profiles (raw values)
# ---------------------------------------------------------------------------
def test_build_area_wide_profile_one_row_per_feature():
    frame, labels = _split_frame()
    profile = build_area_wide_profile(
        frame, labels, ("feature_a", "feature_b"), eligible_count=len(frame)
    )
    assert len(profile) == 2
    assert set(profile["scope"]) == {AREA_WIDE_SCOPE}
    row = profile.loc[profile["feature"] == "feature_a"].iloc[0]
    assert row["n_origins"] == 10
    assert row["mean"] == pytest.approx(52.0)
    assert row["missing_count"] == 0


def test_build_cluster_feature_profile_uses_phase8_5_convention_and_scopes():
    frame, labels = _split_frame()
    profile = build_cluster_feature_profile(
        frame, labels, ("feature_a",), eligible_count=len(frame)
    )
    # Two clusters x one feature.
    assert len(profile) == 2
    assert set(profile["scope"]) == {CLUSTER_SCOPE}
    assert {"cluster_label", "is_noise", "feature", "mean", "missing_count"} <= set(profile.columns)
    cluster0 = profile.loc[profile["cluster_label"] == 0].iloc[0]
    assert cluster0["mean"] == pytest.approx(2.0)


def test_cluster_profiles_report_missing_values_never_imputed():
    ids = [f"a{i}" for i in range(5)] + [f"b{i}" for i in range(5)]
    labels = {i: (0 if i.startswith("a") else 1) for i in ids}
    frame = _raw_frame(
        labels,
        {"feature_a": [0.0, 1.0, 2.0, 3.0, 4.0, 100.0, 101.0, np.nan, 103.0, 104.0]},
    )
    profile = build_cluster_feature_profile(frame, labels, ("feature_a",), eligible_count=10)
    cluster1 = profile.loc[profile["cluster_label"] == 1].iloc[0]
    assert cluster1["missing_count"] == 1
    # The mean excludes the missing value (never imputed).
    assert cluster1["mean"] == pytest.approx((100.0 + 101.0 + 103.0 + 104.0) / 4.0)


# ---------------------------------------------------------------------------
# 5. §4.2 Distinguishing features: math and edge cases
# ---------------------------------------------------------------------------
def test_distinction_metrics_distinguishing_feature_scores():
    frame, labels = _split_frame()
    metrics = build_distinction_metrics(frame, labels, ("feature_a", "feature_b"))
    cluster0_a = metrics.loc[
        (metrics["cluster_label"] == 0) & (metrics["feature"] == "feature_a")
    ].iloc[0]
    assert cluster0_a["mean_difference"] == pytest.approx(2.0 - 102.0)
    assert cluster0_a["normalized_separation_score"] > 0.9
    assert cluster0_a["effect_size_method"] == "cohens_d_vs_complement"
    assert cluster0_a["separation_method"] == "abs_mean_diff_over_abs_mean_diff_plus_pooled_std"
    # ``undefined_reason`` is missing for a well-defined separation. In a mixed
    # column pandas stores the missing entry as its internal NaN marker rather
    # than the Python singleton ``None``, so assert with the missing-value
    # predicate (``pd.isna``) rather than object identity.
    assert pd.isna(cluster0_a["undefined_reason"])


def test_distinction_metrics_constant_feature_has_undefined_separation():
    frame, labels = _split_frame()
    metrics = build_distinction_metrics(frame, labels, ("feature_b",))
    row = metrics.loc[metrics["cluster_label"] == 0].iloc[0]
    # feature_b is constant across the whole cohort: the pooled spread is zero,
    # so no standardized separation is asserted. It is UNDEFINED — never coerced
    # to 0.0 or 1.0.
    assert row["normalized_separation_score"] is None
    assert row["standardized_mean_difference"] is None
    assert row["pooled_std"] == pytest.approx(0.0)
    assert row["undefined_reason"] is not None
    assert "pooled standard deviation is zero" in row["undefined_reason"]
    # Raw descriptive differences are still reported for transparency.
    assert row["mean_difference"] == pytest.approx(0.0)
    assert row["direction"] == "similar"


def test_distinction_metrics_zero_variance_groups_do_not_saturate():
    ids = ["a0", "a1", "b0", "b1"]
    labels = {"a0": 0, "a1": 0, "b0": 1, "b1": 1}
    frame = _raw_frame(
        labels, {"feature_a": [10.0, 10.0, 20.0, 20.0]}
    )
    metrics = build_distinction_metrics(frame, labels, ("feature_a",))
    row = metrics.loc[metrics["cluster_label"] == 0].iloc[0]
    # Constant-but-different groups have a zero pooled spread: the standardized
    # effect size and the separation score are undefined, NOT a maximal 1.0.
    assert row["normalized_separation_score"] is None
    assert row["standardized_mean_difference"] is None
    assert row["pooled_std"] == pytest.approx(0.0)
    assert row["undefined_reason"] is not None
    assert "pooled standard deviation is zero" in row["undefined_reason"]
    # The raw mean difference is preserved for descriptive transparency.
    assert row["mean_difference"] == pytest.approx(10.0 - 20.0)


def test_distinction_metrics_single_observation_group_is_undefined():
    ids = ["a0", "a1", "b0"]
    labels = {"a0": 0, "a1": 0, "b0": 1}
    frame = _raw_frame(labels, {"feature_a": [0.0, 1.0, 99.0]})
    metrics = build_distinction_metrics(frame, labels, ("feature_a",))
    cluster1 = metrics.loc[metrics["cluster_label"] == 1].iloc[0]
    # A one-observation group has no defensible pooled spread: both the effect
    # size and the separation score are undefined, never saturated to 1.0.
    assert cluster1["cluster_n"] == 1
    assert cluster1["pooled_std"] is None
    assert cluster1["standardized_mean_difference"] is None
    assert cluster1["normalized_separation_score"] is None
    assert cluster1["undefined_reason"] is not None
    assert "fewer than two" in cluster1["undefined_reason"]
    # The raw difference is still reported.
    assert cluster1["mean_difference"] == pytest.approx(99.0 - 0.5)


def test_distinction_metrics_undefined_when_group_has_no_observations():
    ids = ["a0", "a1", "b0"]
    labels = {"a0": 0, "a1": 0, "b0": 1}
    frame = _raw_frame(labels, {"feature_a": [0.0, 1.0, np.nan]})
    metrics = build_distinction_metrics(frame, labels, ("feature_a",))
    cluster1 = metrics.loc[metrics["cluster_label"] == 1].iloc[0]
    assert cluster1["cluster_n"] == 0
    assert cluster1["normalized_separation_score"] is None
    assert cluster1["undefined_reason"] is not None
    assert "fewer than two" in cluster1["undefined_reason"]


def test_distinction_metrics_flags_noise_group():
    ids = ["a0", "a1", "b0", "b1", "n0"]
    labels = {"a0": 0, "a1": 0, "b0": 1, "b1": 1, "n0": NOISE_LABEL}
    frame = _raw_frame(labels, {"feature_a": [0.0, 1.0, 100.0, 101.0, 50.0]})
    metrics = build_distinction_metrics(frame, labels, ("feature_a",))
    noise_rows = metrics.loc[metrics["cluster_label"] == NOISE_LABEL]
    assert len(noise_rows) == 1
    assert bool(noise_rows.iloc[0]["is_noise"]) is True


def test_rank_distinguishing_features_orders_by_separation_and_excludes_noise():
    ids = [f"c0_{i}" for i in range(5)] + [f"c1_{i}" for i in range(5)] + [f"c2_{i}" for i in range(5)]
    labels = {**{f"c0_{i}": 0 for i in range(5)},
              **{f"c1_{i}": 1 for i in range(5)},
              **{f"c2_{i}": 2 for i in range(5)}}
    values_a = [48.0, 49.0, 50.0, 51.0, 52.0] + [0.0, 1.0, 2.0, 3.0, 4.0] * 2
    values_b = [0.0, 1.0, 2.0, 3.0, 4.0] + [48.0, 49.0, 50.0, 51.0, 52.0] + [0.0, 1.0, 2.0, 3.0, 4.0]
    values_c = [0.0, 1.0, 2.0, 3.0, 4.0] * 2 + [48.0, 49.0, 50.0, 51.0, 52.0]
    frame = _raw_frame(labels, {"feature_a": values_a, "feature_b": values_b, "feature_c": values_c})
    metrics = build_distinction_metrics(frame, labels, ("feature_a", "feature_b", "feature_c"))
    ranking = rank_distinguishing_features(metrics)
    assert NOISE_LABEL not in set(ranking["cluster_label"])
    assert (ranking["rank"] >= 1).all()
    for label, feature in ((0, "feature_a"), (1, "feature_b"), (2, "feature_c")):
        top = ranking.loc[ranking["cluster_label"] == label].sort_values("rank").iloc[0]
        assert top["feature"] == feature
        assert bool(top["is_top_k"]) is True


def test_rank_distinguishing_features_is_stable_and_marks_ties():
    frame, labels = _split_frame()
    metrics = build_distinction_metrics(frame, labels, ("feature_a", "feature_b"))
    first = rank_distinguishing_features(metrics)
    second = rank_distinguishing_features(metrics)
    pd.testing.assert_frame_equal(first, second)
    assert "rank_tied" in first.columns


def test_distinction_metrics_two_clusters_emit_features_times_two_rows():
    # FIX 1: 2 clusters x 50 origins must produce features x 2 rows, not
    # features x origins. The distinction table is per (cluster, feature).
    frame, labels = _cluster_grid_frame(2, 50, ("feature_a", "feature_b"))
    metrics = build_distinction_metrics(frame, labels, ("feature_a", "feature_b"))
    assert len(metrics) == 2 * 2
    assert len(metrics) != len(frame) * 2
    pairs = list(zip(metrics["cluster_label"].tolist(), metrics["feature"].tolist()))
    assert len(pairs) == len(set(pairs))
    assert set(metrics["cluster_label"]) == {0, 1}


def test_distinction_metrics_three_clusters_emit_features_times_three_rows():
    # FIX 1: 3 clusters x 50 origins must produce features x 3 rows.
    frame, labels = _cluster_grid_frame(3, 50, ("feature_a", "feature_b"))
    metrics = build_distinction_metrics(frame, labels, ("feature_a", "feature_b"))
    assert len(metrics) == 2 * 3
    pairs = list(zip(metrics["cluster_label"].tolist(), metrics["feature"].tolist()))
    assert len(pairs) == len(set(pairs))
    assert set(metrics["cluster_label"]) == {0, 1, 2}


def test_distinction_metrics_never_duplicate_cluster_feature_pairs():
    # Every (cluster_label, feature) pair appears exactly once for a range of
    # cluster sizes (the previous implementation emitted one row per origin).
    for n_clusters in (1, 2, 4):
        frame, labels = _cluster_grid_frame(n_clusters, 12, ("feature_a", "feature_b", "feature_c"))
        metrics = build_distinction_metrics(
            frame, labels, ("feature_a", "feature_b", "feature_c")
        )
        assert len(metrics) == 3 * n_clusters
        counts = metrics.groupby(["cluster_label", "feature"]).size()
        assert (counts == 1).all()


def test_distinction_ranking_stays_aligned_with_unique_cluster_statistics():
    # FIX 1 alignment: with unique rows the ranking holds exactly one top feature
    # per cluster and the cluster statistics are not multiplied.
    frame, labels = _cluster_grid_frame(3, 20, ("feature_a", "feature_b"))
    metrics = build_distinction_metrics(frame, labels, ("feature_a", "feature_b"))
    ranking = rank_distinguishing_features(metrics)
    assert len(ranking) == 2 * 3
    assert set(ranking["cluster_label"]) == {0, 1, 2}
    for cluster in (0, 1, 2):
        group = ranking.loc[ranking["cluster_label"] == cluster]
        assert int(group["rank"].min()) == 1
        assert bool(group.sort_values("rank").iloc[0]["is_top_k"]) is True


def test_magnitude_band_thresholds_via_interpretation():
    frame, labels = _split_frame()
    metrics = build_distinction_metrics(frame, labels, ("feature_a", "feature_b"))
    summaries = build_cluster_interpretation_summaries(metrics)
    cluster0 = next(c for c in summaries["clusters"] if c["cluster_label"] == 0)
    labels_top = [e["feature"] for e in cluster0["distinguishing_features"]]
    assert labels_top == ["feature_a"]
    # feature_b is constant -> its separation is undefined -> band "uncertain",
    # NOT "area_similar" (undefined is never reported as a computed similarity).
    assert [e["feature"] for e in cluster0["area_similar_features"]] == []
    assert [e["feature"] for e in cluster0["uncertain_features"]] == ["feature_b"]
    assert cluster0["neutral_profile_label"].startswith("Distinguishing profile:")
    assert cluster0["feature_reliability"] == "reliable_descriptive"


def test_interpretation_undefined_separation_is_uncertain_not_area_similar():
    # An undefined separation (None internally, NaN once the metrics column is
    # coerced to float) must be classified as "uncertain" and must never fall
    # through to a computed "area_similar" similarity claim.

    # (a) Undefined because the comparison group is a singleton.
    labels = {"a0": 0, "a1": 0, "b0": 1}
    frame = _raw_frame(labels, {"feature_a": [0.0, 1.0, 99.0]})
    summaries = build_cluster_interpretation_summaries(
        build_distinction_metrics(frame, labels, ("feature_a",))
    )
    singleton = next(c for c in summaries["clusters"] if c["cluster_label"] == 1)
    assert [e["feature"] for e in singleton["uncertain_features"]] == ["feature_a"]
    assert singleton["area_similar_features"] == []
    assert singleton["distinguishing_features"] == []
    assert singleton["moderate_features"] == []

    # (b) Undefined because the pooled within-group spread is exactly zero
    # (constant-but-different groups).
    labels = {"a0": 0, "a1": 0, "b0": 1, "b1": 1}
    frame = _raw_frame(labels, {"feature_a": [10.0, 10.0, 20.0, 20.0]})
    summaries = build_cluster_interpretation_summaries(
        build_distinction_metrics(frame, labels, ("feature_a",))
    )
    constant = next(c for c in summaries["clusters"] if c["cluster_label"] == 0)
    assert [e["feature"] for e in constant["uncertain_features"]] == ["feature_a"]
    assert constant["area_similar_features"] == []

    # (c) A genuinely small but *defined* separation legitimately qualifies as
    # area-similar; this must remain area_similar (not uncertain).
    ids = [f"a{i}" for i in range(5)] + [f"b{i}" for i in range(5)]
    labels = {f"a{i}": 0 for i in range(5)} | {f"b{i}": 1 for i in range(5)}
    frame = _raw_frame(
        labels,
        {"feature_a": [0.0, 1.0, 2.0, 3.0, 4.0, 0.1, 1.1, 2.1, 3.1, 4.1]},
    )
    summaries = build_cluster_interpretation_summaries(
        build_distinction_metrics(frame, labels, ("feature_a",))
    )
    small = next(c for c in summaries["clusters"] if c["cluster_label"] == 0)
    assert [e["feature"] for e in small["area_similar_features"]] == ["feature_a"]
    assert small["uncertain_features"] == []


# ---------------------------------------------------------------------------
# 6. §4.3 Interpretation summaries: rules and neutral labels
# ---------------------------------------------------------------------------
def test_interpretation_summary_reports_no_separation_explicitly():
    ids = [f"a{i}" for i in range(5)] + [f"b{i}" for i in range(5)]
    labels = {i: (0 if i.startswith("a") else 1) for i in ids}
    frame = _raw_frame(labels, {"feature_a": [1.0, 2.0, 3.0, 4.0, 5.0, 1.0, 2.0, 3.0, 4.0, 5.0]})
    metrics = build_distinction_metrics(frame, labels, ("feature_a",))
    summaries = build_cluster_interpretation_summaries(metrics)
    cluster0 = next(c for c in summaries["clusters"] if c["cluster_label"] == 0)
    assert cluster0["feature_reliability"] == "no_separation"
    assert cluster0["neutral_profile_label"] == "No clear distinguishing feature profile"
    assert any("No feature reached the moderate" in n for n in cluster0["notes"])


def test_interpretation_summary_flags_data_limited_small_cluster():
    ids = [f"a{i}" for i in range(6)] + ["b0", "b1"]
    labels = {**{f"a{i}": 0 for i in range(6)}, "b0": 1, "b1": 1}
    frame = _raw_frame(
        labels, {"feature_a": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 100.0, 101.0]}
    )
    metrics = build_distinction_metrics(frame, labels, ("feature_a",))
    summaries = build_cluster_interpretation_summaries(metrics)
    cluster1 = next(c for c in summaries["clusters"] if c["cluster_label"] == 1)
    assert cluster1["feature_reliability"] == "data_limited"
    assert any("below the" in n for n in cluster1["notes"])


def test_interpretation_summary_marks_noise_group_not_interpretable():
    ids = ["a0", "a1", "b0", "b1", "n0"]
    labels = {"a0": 0, "a1": 0, "b0": 1, "b1": 1, "n0": NOISE_LABEL}
    frame = _raw_frame(labels, {"feature_a": [0.0, 1.0, 100.0, 101.0, 50.0]})
    metrics = build_distinction_metrics(frame, labels, ("feature_a",))
    summaries = build_cluster_interpretation_summaries(metrics)
    noise = next(c for c in summaries["clusters"] if c["cluster_label"] == NOISE_LABEL)
    assert noise["is_noise"] is True
    assert noise["feature_reliability"] == "noise_group"


def test_interpretation_summaries_never_emit_banned_tokens():
    frame, labels = _split_frame()
    metrics = build_distinction_metrics(frame, labels, ("feature_a", "feature_b"))
    summaries = build_cluster_interpretation_summaries(metrics)
    for cluster in summaries["clusters"]:
        assert_neutral_label(cluster["neutral_profile_label"])
    assert "observed_separation_score_distribution" in summaries
    assert "thresholds" in summaries


def test_interpretation_config_thresholds_are_configurable():
    frame, labels = _split_frame()
    metrics = build_distinction_metrics(frame, labels, ("feature_a",))
    strict = ExplainabilityConfig(distinguishing_separation_threshold=0.999)
    summaries = build_cluster_interpretation_summaries(metrics, config=strict)
    cluster0 = next(c for c in summaries["clusters"] if c["cluster_label"] == 0)
    # With an impossible threshold even a near-perfect separation is not "distinguishing".
    assert cluster0["distinguishing_features"] == []
    assert cluster0["feature_reliability"] in ("weak", "no_separation")


# --- FIX 5: moderate-only / data-limited / noise label semantics -------------
def test_interpretation_distinguishing_only_uses_distinguishing_label():
    frame, labels = _split_frame()
    metrics = build_distinction_metrics(frame, labels, ("feature_a", "feature_b"))
    summaries = build_cluster_interpretation_summaries(metrics)
    cluster0 = next(c for c in summaries["clusters"] if c["cluster_label"] == 0)
    assert cluster0["distinguishing_features"]
    assert cluster0["feature_reliability"] == "reliable_descriptive"
    assert cluster0["neutral_profile_label"].startswith("Distinguishing profile:")


def test_interpretation_moderate_only_uses_neutral_moderate_label():
    ids = [f"a{i}" for i in range(5)] + [f"b{i}" for i in range(5)]
    labels = {f"a{i}": 0 for i in range(5)} | {f"b{i}": 1 for i in range(5)}
    # Two groups with the same spread but only a modest mean shift -> moderate.
    frame = _raw_frame(
        labels,
        {"feature_a": [-10.0, -5.0, 0.0, 5.0, 10.0, -6.0, -1.0, 4.0, 9.0, 14.0]},
    )
    metrics = build_distinction_metrics(frame, labels, ("feature_a",))
    summaries = build_cluster_interpretation_summaries(metrics)
    cluster0 = next(c for c in summaries["clusters"] if c["cluster_label"] == 0)
    assert cluster0["distinguishing_features"] == []
    assert cluster0["moderate_features"]
    assert cluster0["feature_reliability"] == "weak"
    label = cluster0["neutral_profile_label"]
    assert label.startswith("Moderate profile differences:")
    assert not label.startswith("Distinguishing profile")


def test_interpretation_data_limited_never_claims_distinguishing_profile():
    ids = [f"a{i}" for i in range(6)] + ["b0", "b1"]
    labels = {**{f"a{i}": 0 for i in range(6)}, "b0": 1, "b1": 1}
    frame = _raw_frame(
        labels, {"feature_a": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 100.0, 101.0]}
    )
    metrics = build_distinction_metrics(frame, labels, ("feature_a",))
    summaries = build_cluster_interpretation_summaries(metrics)
    cluster1 = next(c for c in summaries["clusters"] if c["cluster_label"] == 1)
    assert cluster1["feature_reliability"] == "data_limited"
    label = cluster1["neutral_profile_label"]
    # A data-limited cluster fails the reliability check, so it must not claim a
    # distinguishing profile even though the raw separation is large.
    assert not label.startswith("Distinguishing profile")
    assert label.startswith("Data-limited profile:")


def test_interpretation_noise_group_uses_neutral_noise_label():
    ids = ["a0", "a1", "b0", "b1", "n0"]
    labels = {"a0": 0, "a1": 0, "b0": 1, "b1": 1, "n0": NOISE_LABEL}
    frame = _raw_frame(labels, {"feature_a": [0.0, 1.0, 100.0, 101.0, 50.0]})
    metrics = build_distinction_metrics(frame, labels, ("feature_a",))
    summaries = build_cluster_interpretation_summaries(metrics)
    noise = next(c for c in summaries["clusters"] if c["cluster_label"] == NOISE_LABEL)
    assert noise["feature_reliability"] == "noise_group"
    assert noise["neutral_profile_label"] == "Noise group (not an interpretable cluster)"
    assert_neutral_label(noise["neutral_profile_label"])


def test_interpretation_distinguishing_wording_only_for_reliable_clusters():
    scenarios = (
        _split_frame(),
        _cluster_grid_frame(3, 20, ("feature_a", "feature_b")),
    )
    for frame, labels in scenarios:
        metrics = build_distinction_metrics(frame, labels, ("feature_a", "feature_b"))
        summaries = build_cluster_interpretation_summaries(metrics)
        for cluster in summaries["clusters"]:
            if cluster["neutral_profile_label"].startswith("Distinguishing profile"):
                assert cluster["feature_reliability"] == "reliable_descriptive"


# ---------------------------------------------------------------------------
# 7. §4.4 Dimension vs indicator comparison (no cluster-id matching)
# ---------------------------------------------------------------------------
def test_compare_profiles_within_area_never_matches_cluster_ids(synthetic_project):
    results: dict[str, ProfileExplainabilityResult] = {}
    for profile in (PROFILE_DIMENSION, PROFILE_INDICATOR):
        results[profile] = explain_area_profile(
            AREA_A, profile, synthetic_project.root
        )
    comparison = compare_profiles_within_area(AREA_A, results)
    assert comparison["cluster_ids_comparable"] is False
    assert comparison["profile_comparison_note"] == PROFILE_COMPARISON_NOTE
    assert comparison["profiles"]["dimension_level"]["available"] is True
    assert comparison["profiles"]["indicator_level"]["available"] is True
    # Both profiles separate on the accessibility family; the shared family is
    # reported. ``shared_families`` compares analytical *dimension families*, not
    # raw feature names: the dimension feature ``accessibility_score`` and the
    # indicator feature ``acc_band_5m_score`` both map to the ``accessibility_score``
    # family via the documented indicator->parent-dimension mapping.
    assert "accessibility_score" in comparison["family_overlap"]["shared_families"]
    assert "accessibility_score" in comparison["profiles"]["dimension_level"][
        "implicated_families"
    ]
    ind_families = comparison["family_overlap"]["indicator_level_families"]
    assert "accessibility_score" in ind_families
    assert "acc_band_5m_score" not in ind_families


def test_compare_profiles_within_area_handles_single_profile(synthetic_project):
    results = {
        PROFILE_DIMENSION: explain_area_profile(AREA_A, PROFILE_DIMENSION, synthetic_project.root)
    }
    comparison = compare_profiles_within_area(AREA_A, results)
    assert comparison["profiles"]["indicator_level"]["available"] is False
    assert comparison["family_overlap"] is None


def test_compare_profiles_within_area_rejects_disallowed_area():
    with pytest.raises(DisallowedStudyAreaError):
        compare_profiles_within_area("obour_city_nuca", {})


# ---------------------------------------------------------------------------
# 8. §4.5 Stability-aware interpretation (rule-based, no fabricated score)
# ---------------------------------------------------------------------------
def test_stability_supported_when_all_gaps_feasible_and_high_ari():
    evidence = _evidence(
        {
            "0": _gap_summary(0, mean_val_ari=0.90, min_retention_fraction=1.0),
            "500": _gap_summary(500, mean_val_ari=0.85, min_retention_fraction=0.90),
        }
    )
    summaries = {"clusters": [{"cluster_label": 0, "is_noise": False, "n_origins": 50,
                               "neutral_profile_label": "x", "feature_reliability": "reliable_descriptive"}]}
    payload = build_stability_aware_interpretation(evidence, summaries)
    assert payload["confidence"] == "supported_across_folds"
    assert payload["confidence_rule"] == STABILITY_CONFIDENCE_RULE
    assert payload["cluster_qualifications"][0]["combined_qualification"] == "reliable"


def test_stability_partially_supported_between_thresholds():
    evidence = _evidence(
        {
            "0": _gap_summary(0, mean_val_ari=0.55, min_retention_fraction=1.0),
            "500": _gap_summary(500, mean_val_ari=0.45, min_retention_fraction=1.0),
        }
    )
    payload = build_stability_aware_interpretation(evidence, {"clusters": []})
    assert payload["confidence"] == "partially_supported"


def test_stability_limited_evidence_below_partial_threshold():
    evidence = _evidence(
        {"0": _gap_summary(0, mean_val_ari=0.20, min_retention_fraction=1.0)}
    )
    payload = build_stability_aware_interpretation(evidence, {"clusters": []})
    assert payload["confidence"] == "limited_evidence"


def test_stability_insufficient_when_summary_absent():
    payload = build_stability_aware_interpretation(_evidence(present=False), {"clusters": []})
    assert payload["confidence"] == "insufficient_evidence"
    assert payload["stability_evidence_present"] is False
    assert any("absent" in r for r in payload["confidence_reasons"])


def test_stability_insufficient_when_no_feasible_fold():
    no_feasible = _gap_summary(0, mean_val_ari=0.90, min_retention_fraction=1.0,
                               n_folds_total=2, n_folds_infeasible=2,
                               infeasible_reasons=["too few training origins"])
    no_feasible["n_folds_feasible"] = 0
    payload = build_stability_aware_interpretation(_evidence({"0": no_feasible}), {"clusters": []})
    assert payload["confidence"] == "insufficient_evidence"


def test_stability_reports_infeasible_folds_explicitly():
    partly = _gap_summary(0, mean_val_ari=0.90, min_retention_fraction=1.0,
                          n_folds_total=2, n_folds_infeasible=1,
                          infeasible_reasons=["k >= n in one fold"])
    evidence = _evidence({"0": partly})
    payload = build_stability_aware_interpretation(evidence, {"clusters": []})
    assert payload["evidence_summary"]["total_infeasible_folds"] == 1
    assert "k >= n in one fold" in payload["evidence_summary"]["infeasible_fold_reasons"]
    assert any("infeasible" in r for r in payload["confidence_reasons"])


def test_stability_does_not_claim_per_cluster_stability():
    payload = build_stability_aware_interpretation(_evidence({}), {"clusters": []})
    assert payload["per_cluster_stability_available"] is False
    assert "not derivable" in payload["per_cluster_stability_note"]


def test_stability_carries_caveats_and_gap_interpretation():
    evidence = _evidence(
        {"0": _gap_summary(0, mean_val_ari=0.90, min_retention_fraction=1.0)},
        caveats={"area": VALIDATION_CAVEATS[AREA_A], "global": VALIDATION_CAVEATS["global"]},
    )
    payload = build_stability_aware_interpretation(evidence, {"clusters": []})
    assert payload["caveats"]["area"] == VALIDATION_CAVEATS[AREA_A]
    assert payload["gap_interpretation"] == GAP_INTERPRETATION_NOTE


def test_load_stability_evidence_reports_missing_artifacts(tmp_path: Path):
    evidence = load_stability_evidence(AREA_A, PROFILE_DIMENSION, tmp_path)
    assert evidence["stability_summary_present"] is False
    assert evidence["validation_metadata_present"] is False
    assert evidence["gap_comparison_present"] is False
    assert len(evidence["missing_artifacts"]) == 3


def test_load_stability_evidence_reads_written_artifacts(synthetic_project):
    evidence = load_stability_evidence(AREA_A, PROFILE_DIMENSION, synthetic_project.root)
    assert evidence["stability_summary_present"] is True
    assert set(evidence["gap_summaries"]) == {"0", "500"}
    assert evidence["coverage"]["metric_crs"] == METRIC_CRS


def test_load_stability_evidence_rejects_disallowed_area(tmp_path: Path):
    with pytest.raises(DisallowedStudyAreaError):
        load_stability_evidence("obour_city_nuca", PROFILE_DIMENSION, tmp_path)


# --- FIX 4: conservative confidence — missing evidence must downgrade -------
def _complete_high_evidence(**extra) -> dict:
    """Complete, high-ARI evidence for both configured gaps (baseline: supported)."""
    return _evidence(
        {
            "0": _gap_summary(0, mean_val_ari=0.90, min_retention_fraction=1.0),
            "500": _gap_summary(500, mean_val_ari=0.90, min_retention_fraction=1.0),
        },
        **extra,
    )


def test_stability_complete_evidence_is_supported():
    payload = build_stability_aware_interpretation(_complete_high_evidence(), {"clusters": []})
    assert payload["confidence"] == "supported_across_folds"
    assert payload["confidence_reasons"] == []
    assert payload["confidence_evidence_requirements"] == STABILITY_CONFIDENCE_EVIDENCE


def test_stability_missing_retention_never_supported():
    g0 = _gap_summary(0, mean_val_ari=0.90, min_retention_fraction=1.0)
    g0["min_retention_fraction"] = None
    g0["mean_retention_fraction"] = None
    evidence = _evidence(
        {"0": g0, "500": _gap_summary(500, mean_val_ari=0.90, min_retention_fraction=1.0)}
    )
    payload = build_stability_aware_interpretation(evidence, {"clusters": []})
    assert payload["confidence"] != "supported_across_folds"
    assert payload["confidence"] == "partially_supported"
    assert any("retention" in r for r in payload["confidence_reasons"])


def test_stability_missing_validation_metadata_downgrades():
    payload = build_stability_aware_interpretation(
        _complete_high_evidence(validation_metadata_present=False), {"clusters": []}
    )
    assert payload["confidence"] != "supported_across_folds"
    assert payload["confidence"] == "partially_supported"
    assert payload["evidence_summary"]["validation_metadata_present"] is False


def test_stability_missing_gap_comparison_downgrades():
    payload = build_stability_aware_interpretation(
        _complete_high_evidence(gap_comparison_present=False), {"clusters": []}
    )
    assert payload["confidence"] != "supported_across_folds"
    assert payload["confidence"] == "partially_supported"
    assert payload["evidence_summary"]["gap_comparison_present"] is False


def test_stability_missing_pairwise_agreement_downgrades():
    payload = build_stability_aware_interpretation(
        _complete_high_evidence(pairwise_training_agreement={"0": {}}), {"clusters": []}
    )
    assert payload["confidence"] != "supported_across_folds"
    assert payload["evidence_summary"]["pairwise_training_agreement_gaps_present"] == [0]


def test_stability_missing_ari_metric_downgrades():
    g1 = _gap_summary(500, mean_val_ari=0.90, min_retention_fraction=1.0)
    g1["mean_val_ari"] = None
    evidence = _evidence(
        {"0": _gap_summary(0, mean_val_ari=0.90, min_retention_fraction=1.0), "500": g1}
    )
    payload = build_stability_aware_interpretation(evidence, {"clusters": []})
    assert payload["confidence"] != "supported_across_folds"


def test_stability_missing_nmi_metric_downgrades():
    g0 = _gap_summary(0, mean_val_ari=0.90, min_retention_fraction=1.0)
    g0["mean_val_nmi"] = None
    evidence = _evidence(
        {"0": g0, "500": _gap_summary(500, mean_val_ari=0.90, min_retention_fraction=1.0)}
    )
    payload = build_stability_aware_interpretation(evidence, {"clusters": []})
    assert payload["confidence"] != "supported_across_folds"
    assert any("NMI" in r for r in payload["confidence_reasons"])


def test_stability_infeasible_folds_always_visible_and_downgrade():
    g0 = _gap_summary(
        0, mean_val_ari=0.90, min_retention_fraction=1.0,
        n_folds_total=2, n_folds_infeasible=1, infeasible_reasons=["too few blocks"],
    )
    g0["n_folds_feasible"] = 1
    evidence = _evidence(
        {"0": g0, "500": _gap_summary(500, mean_val_ari=0.90, min_retention_fraction=1.0)}
    )
    payload = build_stability_aware_interpretation(evidence, {"clusters": []})
    assert payload["confidence"] != "supported_across_folds"
    assert payload["evidence_summary"]["total_infeasible_folds"] == 1
    assert "too few blocks" in payload["evidence_summary"]["infeasible_fold_reasons"]


def test_stability_zero_feasible_folds_is_insufficient():
    no_feasible = _gap_summary(0, mean_val_ari=0.90, min_retention_fraction=1.0)
    no_feasible["n_folds_feasible"] = 0
    no_feasible["mean_val_ari"] = None
    payload = build_stability_aware_interpretation(_evidence({"0": no_feasible}), {"clusters": []})
    assert payload["confidence"] == "insufficient_evidence"


def test_stability_overall_downgrade_ladder_is_monotonic():
    # As required evidence is removed the confidence never rises.
    ladder = [
        _complete_high_evidence(),
        _complete_high_evidence(validation_metadata_present=False),
        _complete_high_evidence(gap_comparison_present=False),
        _evidence({"0": _gap_summary(0, mean_val_ari=0.20, min_retention_fraction=1.0)}),
        _evidence(present=False),
    ]
    confidences = [
        build_stability_aware_interpretation(ev, {"clusters": []})["confidence"]
        for ev in ladder
    ]
    order = {
        "insufficient_evidence": 0,
        "limited_evidence": 1,
        "partially_supported": 2,
        "supported_across_folds": 3,
    }
    ranks = [order[c] for c in confidences]
    assert ranks == sorted(ranks, reverse=True)
    assert confidences[0] == "supported_across_folds"
    assert confidences[-1] == "insufficient_evidence"


# ---------------------------------------------------------------------------
# 9. §4.6 Geographic context (EPSG:32636, never a feature)
# ---------------------------------------------------------------------------
def test_build_geographic_context_reports_metric_crs_and_scope():
    coords = pd.DataFrame(
        {
            ORIGIN_ID: ["a0", "a1", "b0", "b1"],
            METRIC_X_COLUMN: [0.0, 100.0, 5000.0, 5100.0],
            METRIC_Y_COLUMN: [0.0, 0.0, 0.0, 0.0],
        }
    )
    labels = {"a0": 0, "a1": 0, "b0": 1, "b1": 1}
    context = build_geographic_context(coords, labels)
    assert set(context["crs"]) == {METRIC_CRS}
    assert set(context["scope"]) == {"spatial_context"}
    assert set(context["context_note"]) == {GEOGRAPHIC_CONTEXT_NOTE}


def test_build_geographic_context_empty_frame_keeps_schema():
    empty = pd.DataFrame(columns=[ORIGIN_ID, METRIC_X_COLUMN, METRIC_Y_COLUMN])
    context = build_geographic_context(empty, {})
    assert context.empty
    assert "scope" in context.columns


# ---------------------------------------------------------------------------
# 10. Orchestration for one (area, profile)
# ---------------------------------------------------------------------------
def test_explain_area_profile_returns_expected_containers(synthetic_project):
    result = explain_area_profile(AREA_A, PROFILE_DIMENSION, synthetic_project.root)
    assert isinstance(result, ProfileExplainabilityResult)
    assert result.alignment["aligned_by_row_position"] is False
    assert len(result.distinction_metrics) == len(DIMENSION_FEATURES) * 2  # 2 clusters x features
    assert set(result.cluster_feature_profiles["scope"]) == {CLUSTER_SCOPE}
    assert set(result.area_wide_profile["scope"]) == {AREA_WIDE_SCOPE}
    assert result.metadata["phase"] == "8.6"
    assert result.metadata["reproducibility"]["inputs_modified"] is False
    assert result.metadata["reproducibility"]["models_trained"] is False


def test_explain_area_profile_keeps_feature_profiles_separate(synthetic_project):
    dim = explain_area_profile(AREA_A, PROFILE_DIMENSION, synthetic_project.root)
    ind = explain_area_profile(AREA_A, PROFILE_INDICATOR, synthetic_project.root)
    assert set(dim.reference.feature_names) <= set(DIMENSION_FEATURES)
    assert set(ind.reference.feature_names) <= set(INDICATOR_FEATURES)
    assert set(dim.reference.feature_names).isdisjoint(ind.reference.feature_names)


def test_explain_area_profile_rejects_disallowed_area(tmp_path: Path):
    with pytest.raises(DisallowedStudyAreaError):
        explain_area_profile("obour_city_nuca", PROFILE_DIMENSION, tmp_path)


# ---------------------------------------------------------------------------
# 10b. FIX 3 — strict Phase 8.6 validation of the Phase 8.4 cluster inputs
# ---------------------------------------------------------------------------
def test_validate_and_load_reference_clustering_reports_checks(synthetic_project):
    reference, report = validate_and_load_reference_clustering(
        AREA_A, PROFILE_DIMENSION, synthetic_project.root
    )
    assert reference.n_origins == len(synthetic_project.origin_ids)
    assert report["n_rows"] == len(synthetic_project.origin_ids)
    assert report["n_unique_origins"] == len(synthetic_project.origin_ids)
    assert report["n_null_origin_ids"] == 0
    assert report["n_duplicate_origin_ids"] == 0
    assert report["observed_non_noise_cluster_labels"] == [0, 1]
    assert report["validated_profile"] == PROFILE_DIMENSION
    assert set(report["validated_feature_names"]) == set(DIMENSION_FEATURES)
    assert "no_duplicate_origin_ids" in report["checks"]
    assert "feature_names_within_phase8_1_allowlist" in report["checks"]


def test_explain_area_profile_records_cluster_input_validation(synthetic_project):
    result = explain_area_profile(AREA_A, PROFILE_DIMENSION, synthetic_project.root)
    validation = result.metadata["cluster_input_validation"]
    assert validation["n_null_origin_ids"] == 0
    assert validation["n_duplicate_origin_ids"] == 0
    assert validation["validated_profile"] == PROFILE_DIMENSION
    assert validation["observed_non_noise_cluster_labels"] == [0, 1]


def test_validate_rejects_null_origin_id(synthetic_project):
    _patch_clusters(
        synthetic_project,
        lambda df: df.assign(**{ORIGIN_ID: df[ORIGIN_ID].mask(df.index == 0, np.nan)}),
    )
    with pytest.raises(ClusterInputValidationError, match="null"):
        validate_and_load_reference_clustering(AREA_A, PROFILE_DIMENSION, synthetic_project.root)


def test_validate_rejects_duplicate_origin_id(synthetic_project):
    _patch_clusters(
        synthetic_project,
        lambda df: pd.concat([df, df.iloc[[0]]], ignore_index=True),
    )
    with pytest.raises(ClusterInputValidationError, match="duplicate"):
        validate_and_load_reference_clustering(AREA_A, PROFILE_DIMENSION, synthetic_project.root)


def test_validate_rejects_conflicting_duplicate_labels(synthetic_project):
    def mutate(df):
        dup = df.iloc[[0]].copy()
        dup["cluster_label"] = 1 - int(dup["cluster_label"].iloc[0])
        return pd.concat([df, dup], ignore_index=True)

    _patch_clusters(synthetic_project, mutate)
    with pytest.raises(ClusterInputValidationError, match="conflicting"):
        validate_and_load_reference_clustering(AREA_A, PROFILE_DIMENSION, synthetic_project.root)


def test_validate_rejects_missing_cluster_label(synthetic_project):
    _patch_clusters(
        synthetic_project,
        lambda df: df.assign(cluster_label=df["cluster_label"].mask(df.index == 0, np.nan)),
    )
    with pytest.raises(ClusterInputValidationError, match="missing"):
        validate_and_load_reference_clustering(AREA_A, PROFILE_DIMENSION, synthetic_project.root)


def test_validate_rejects_non_integer_cluster_label(synthetic_project):
    _patch_clusters(
        synthetic_project,
        lambda df: df.assign(
            cluster_label=df["cluster_label"].astype(float)
            + (df.index == 0).astype(float) * 0.5
        ),
    )
    with pytest.raises(ClusterInputValidationError, match="non-integer"):
        validate_and_load_reference_clustering(AREA_A, PROFILE_DIMENSION, synthetic_project.root)


def test_validate_rejects_cluster_count_mismatch(synthetic_project):
    path = _phase8_4_path(synthetic_project, "selection.json")
    selection = json.loads(path.read_text(encoding="utf-8"))
    selection["recommended_configuration"]["n_clusters"] = 9
    path.write_text(json.dumps(selection, indent=2), encoding="utf-8")
    with pytest.raises(ClusterInputValidationError, match="non-noise cluster label"):
        validate_and_load_reference_clustering(AREA_A, PROFILE_DIMENSION, synthetic_project.root)


def test_validate_rejects_feature_outside_phase8_1_allowlist(synthetic_project):
    path = _phase8_4_path(synthetic_project, "selection.json")
    selection = json.loads(path.read_text(encoding="utf-8"))
    selection["feature_names"] = list(DIMENSION_FEATURES) + ["walkability_score"]
    path.write_text(json.dumps(selection, indent=2), encoding="utf-8")
    with pytest.raises(ClusterInputValidationError, match="allowlist"):
        validate_and_load_reference_clustering(AREA_A, PROFILE_DIMENSION, synthetic_project.root)


def test_validate_rejects_mismatched_preprocessing_profile(synthetic_project):
    path = _phase8_4_path(synthetic_project, "preprocessing.json")
    preprocessing = json.loads(path.read_text(encoding="utf-8"))
    preprocessing["profile"] = PROFILE_INDICATOR
    path.write_text(json.dumps(preprocessing, indent=2), encoding="utf-8")
    with pytest.raises(ClusterInputValidationError, match="records profile"):
        validate_and_load_reference_clustering(AREA_A, PROFILE_DIMENSION, synthetic_project.root)


def test_validate_reports_missing_artifact(synthetic_project):
    _phase8_4_path(synthetic_project, "clusters.csv").unlink()
    with pytest.raises(MissingExplainabilityArtifactError):
        validate_and_load_reference_clustering(AREA_A, PROFILE_DIMENSION, synthetic_project.root)


def test_validate_rejects_disallowed_area(tmp_path: Path):
    with pytest.raises(DisallowedStudyAreaError):
        validate_and_load_reference_clustering("obour_city_nuca", PROFILE_DIMENSION, tmp_path)


def test_explain_area_profile_rejects_duplicate_origin_ids(synthetic_project):
    _patch_clusters(
        synthetic_project,
        lambda df: pd.concat([df, df.iloc[[0]]], ignore_index=True),
    )
    with pytest.raises(ClusterInputValidationError):
        explain_area_profile(AREA_A, PROFILE_DIMENSION, synthetic_project.root)


# ---------------------------------------------------------------------------
# 11. Full pipeline: outputs, schema and metadata
# ---------------------------------------------------------------------------
_PROFILE_FILE_SUFFIXES = (
    "cluster_feature_profiles.csv",
    "area_wide_feature_profile.csv",
    "feature_distinction_metrics.csv",
    "feature_distinction_ranking.csv",
    "cluster_interpretation_summaries.json",
    "stability_aware_interpretation.json",
    "geographic_context.csv",
    "explainability_metadata.json",
)


def test_run_phase8_6_writes_expected_outputs(synthetic_project):
    payload = run_phase8_6(
        areas=(AREA_A,),
        root=synthetic_project.root,
        output_dir=synthetic_project.output_dir,
    )
    out = synthetic_project.output_dir
    assert (out / "phase8_6_explainability_summary.json").exists()
    assert (out / "phase8_6_cross_area_explainability_summary.json").exists()
    assert (out / "phase8_6_cluster_summary.csv").exists()
    assert (out / AREA_A / f"{AREA_A}_dimension_vs_indicator_comparison.json").exists()

    for profile_label in ("dimension_level", "indicator_level"):
        profile_dir = out / AREA_A / profile_label
        stem = f"{AREA_A}_{profile_label}"
        for suffix in _PROFILE_FILE_SUFFIXES:
            assert (profile_dir / f"{stem}_{suffix}").exists()

    assert len(payload["results"]) == 2  # two profiles, one area


def test_run_phase8_6_output_schemas(synthetic_project):
    run_phase8_6(
        areas=(AREA_A,),
        root=synthetic_project.root,
        output_dir=synthetic_project.output_dir,
    )
    stem = f"{AREA_A}_dimension_level"
    profile_dir = synthetic_project.output_dir / AREA_A / "dimension_level"

    distinction = pd.read_csv(profile_dir / f"{stem}_feature_distinction_metrics.csv")
    assert {
        "cluster_label",
        "is_noise",
        "feature",
        "normalized_separation_score",
        "standardized_mean_difference",
        "mean_difference",
        "effect_size_method",
        "separation_method",
        "undefined_reason",
        "direction",
    } <= set(distinction.columns)

    ranking = pd.read_csv(profile_dir / f"{stem}_feature_distinction_ranking.csv")
    assert {"cluster_label", "feature", "rank", "rank_tied", "is_top_k"} <= set(ranking.columns)

    geo = pd.read_csv(profile_dir / f"{stem}_geographic_context.csv")
    if not geo.empty:
        assert set(geo["crs"]) == {METRIC_CRS}
        assert set(geo["scope"]) == {"spatial_context"}


def test_run_phase8_6_metadata_preserves_safeguards_and_caveats(synthetic_project):
    run_phase8_6(
        areas=(AREA_A,),
        root=synthetic_project.root,
        output_dir=synthetic_project.output_dir,
    )
    metadata = json.loads(
        (
            synthetic_project.output_dir
            / AREA_A
            / "dimension_level"
            / f"{AREA_A}_dimension_level_explainability_metadata.json"
        ).read_text(encoding="utf-8")
    )
    assert metadata["phase"] == "8.6"
    assert metadata["caveats"]["area"] == VALIDATION_CAVEATS[AREA_A]
    assert metadata["caveats"]["global"] == VALIDATION_CAVEATS["global"]
    assert metadata["distinction_method"] == DISTINCTION_METHOD_NOTE
    assert metadata["profile_comparison_note"] == PROFILE_COMPARISON_NOTE
    assert metadata["geographic_context_note"] == GEOGRAPHIC_CONTEXT_NOTE
    assert metadata["limits_and_safeguards"] == list(EXPLAINABILITY_SAFEGUARDS)
    assert metadata["reproducibility"]["inputs_modified"] is False
    assert "walkability_score" not in set(metadata["reference"]["feature_names"])


def test_run_phase8_6_cross_area_summary_schema(synthetic_project):
    run_phase8_6(
        areas=(AREA_A,),
        root=synthetic_project.root,
        output_dir=synthetic_project.output_dir,
    )
    summary = json.loads(
        (synthetic_project.output_dir / "phase8_6_cross_area_explainability_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert summary["phase"] == "8.6"
    assert "walkability_score" in summary["target_exclusion"]
    assert summary["geographic_crs"] == METRIC_CRS
    assert summary["stability_confidence_rule"] == STABILITY_CONFIDENCE_RULE
    assert summary["safeguards"] == list(EXPLAINABILITY_SAFEGUARDS)
    assert summary["caveats"] == VALIDATION_CAVEATS
    assert len(summary["areas"]) == 1


def test_run_phase8_6_consolidated_summary_schema(synthetic_project):
    run_phase8_6(
        areas=(AREA_A,),
        root=synthetic_project.root,
        output_dir=synthetic_project.output_dir,
    )
    summary = json.loads(
        (synthetic_project.output_dir / "phase8_6_explainability_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert summary["phase"] == "8.6"
    assert summary["scope"]["is_supervised"] is False
    assert summary["scope"]["is_causal"] is False
    assert summary["active_study_areas"] == list(ALLOWED_STUDY_AREAS)
    assert set(summary["per_profile"]) == {
        f"{AREA_A}/dimension_level",
        f"{AREA_A}/indicator_level",
    }
    assert summary["reproducibility"]["models_trained"] is False


def test_run_phase8_6_never_includes_forbidden_area(tmp_path: Path):
    with pytest.raises(DisallowedStudyAreaError):
        run_phase8_6(areas=("obour_city_nuca",), root=tmp_path, output_dir=tmp_path / "o")


def test_run_phase8_6_output_does_not_overwrite_phase8_4_or_8_5(synthetic_project):
    run_phase8_6(
        areas=(AREA_A,),
        root=synthetic_project.root,
        output_dir=synthetic_project.output_dir,
    )
    ml = synthetic_project.root / "data" / "processed" / "ml"
    # Phase 8.6 writes only under its own output directory.
    assert (ml / "phase8_4").exists()
    assert (ml / "phase8_5").exists()
    assert not (ml / "phase8_6").exists()


def test_build_area_explainability_entry_carries_stability(synthetic_project):
    results: dict[str, ProfileExplainabilityResult] = {
        profile: explain_area_profile(AREA_A, profile, synthetic_project.root)
        for profile in (PROFILE_DIMENSION, PROFILE_INDICATOR)
    }
    entry = build_area_explainability_entry(results)
    assert entry["study_area_id"] == AREA_A
    assert set(entry["profiles"]) == {"dimension_level", "indicator_level"}
    assert entry["profiles"]["dimension_level"]["stability_confidence"] == "supported_across_folds"


def test_write_profile_explainability_outputs_returns_documented_paths(synthetic_project):
    result = explain_area_profile(AREA_A, PROFILE_DIMENSION, synthetic_project.root)
    paths = write_profile_explainability_outputs(result, synthetic_project.output_dir)
    assert set(paths) == {
        "cluster_feature_profiles",
        "area_wide_feature_profile",
        "feature_distinction_metrics",
        "feature_distinction_ranking",
        "cluster_interpretation_summaries",
        "stability_aware_interpretation",
        "geographic_context",
        "explainability_metadata",
    }
    for path in paths.values():
        assert path.exists()


# ---------------------------------------------------------------------------
# 12. Read-only behaviour
# ---------------------------------------------------------------------------
def _snapshot(directory: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def test_run_phase8_6_never_modifies_source_artifacts(synthetic_project):
    ml = synthetic_project.root / "data" / "processed" / "ml"
    phase8_4_before = _snapshot(ml / "phase8_4")
    phase8_5_before = _snapshot(ml / "phase8_5")
    phase8_1_before = {
        path.name: path.read_bytes()
        for path in ml.glob(f"{AREA_A}_*.csv")
    }

    run_phase8_6(
        areas=(AREA_A,),
        root=synthetic_project.root,
        output_dir=synthetic_project.output_dir,
    )

    assert _snapshot(ml / "phase8_4") == phase8_4_before
    assert _snapshot(ml / "phase8_5") == phase8_5_before
    assert {
        path.name: path.read_bytes() for path in ml.glob(f"{AREA_A}_*.csv")
    } == phase8_1_before
