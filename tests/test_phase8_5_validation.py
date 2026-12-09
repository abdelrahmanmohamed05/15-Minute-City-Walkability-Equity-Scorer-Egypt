"""Phase 8.5 — spatial-fold clustering validation & descriptive profiling tests.

Two fixture families are used:

* **Synthetic in-memory** fixtures (feature blobs, label dictionaries, metric
  coordinate frames) for the pure metric / assignment / profiling functions.
* A **synthetic on-disk project** built inside ``tmp_path`` (a Phase 8.1
  metadata CSV, two feature CSVs, two Phase 8.4 baseline output directories and
  two Phase 8.3.1 diagnostics files) so the full validation pipeline can be
  exercised offline without touching any real Phase 2–8.4 artifact.

Nothing here trains a supervised model and no test reads the real project
artifacts. The tests are authored but **not executed** as part of the Phase 8.5
task.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from geospatial.clustering.feature_matrix import (
    DIMENSION_FEATURES,
    INDICATOR_FEATURES,
    ORIGIN_ID,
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
    ALGORITHM_AGGLOMERATIVE,
    ALGORITHM_DBSCAN,
    ALGORITHM_KMEANS,
    NOISE_LABEL,
)
from geospatial.clustering.clustering_validation import (
    ASSIGNMENT_METHODS,
    DEFAULT_VALIDATION_GAPS_M,
    GAP_INTERPRETATION_NOTE,
    MIN_CLUSTERS_FOR_SCORE,
    MIN_ORIGINS_FOR_SCORE,
    OUTPUT_SUBDIR,
    VALIDATION_CAVEATS,
    ClusteringValidationError,
    HeldOutAssignment,
    ReferenceClustering,
    SpatialFoldPlan,
    assign_held_out_labels,
    build_area_summary_entry,
    build_cluster_profiles,
    build_cluster_sizes,
    build_geographic_summary,
    build_sensitivity_rows,
    build_spatial_fold_plan,
    compare_clusterings,
    label_invariant_agreement,
    load_fold_recommendation,
    load_reference_clustering,
    pairwise_training_agreement,
    resolve_diagnostics_path,
    resolve_phase8_3_1_dir,
    resolve_phase8_5_output_dir,
    run_phase8_5,
    summarize_gap,
    validate_area_profile,
    validate_spatial_fold,
)

AREA_A = "heliopolis"

# Synthetic grid geometry (a compact lattice around Cairo; reprojected to
# EPSG:32636 by the Phase 8.3.1 loaders).
_N_SIDE = 10
_LON0 = 31.30
_LAT0 = 30.10
_STEP = 0.002
#: Feature blob boundary: origins to the "left" (column < _SPLIT) get low
#: feature values, origins to the "right" get high values — a deliberately large
#: separation so K-Means reliably recovers two clusters inside every fold.
_SPLIT = 5


# ---------------------------------------------------------------------------
# Synthetic in-memory builders
# ---------------------------------------------------------------------------
def _two_blob_arrays(n_per: int = 30, seed: int = 0, separation: float = 12.0):
    rng = np.random.default_rng(seed)
    d = 2
    left = rng.normal(loc=np.zeros(d), scale=1.0, size=(n_per, d))
    right = rng.normal(loc=np.full(d, separation), scale=1.0, size=(n_per, d))
    return np.vstack([left, right])


def _metric_coords_frame(origin_ids, xs, ys) -> pd.DataFrame:
    return pd.DataFrame(
        {
            ORIGIN_ID: list(origin_ids),
            METRIC_X_COLUMN: list(xs),
            METRIC_Y_COLUMN: list(ys),
        }
    )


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
            # Strong two-blob separation along the column axis.
            data[feature] = [0.0 if j_of[o] < _SPLIT else 100.0 for o in origin_ids]
        else:
            data[feature] = [
                float((i_of[o] * 3 + j_of[o] * 7 + k) % 17) for o in origin_ids
            ]
    pd.DataFrame(data).to_csv(path, index=False)


def _write_phase8_4_outputs(root: Path, profile: str, origin_ids, labels) -> None:
    stem = f"{AREA_A}_{PROFILE_LABELS[profile]}"
    profile_dir = root / "data" / "processed" / "ml" / "phase8_4" / AREA_A / PROFILE_LABELS[profile]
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


def _write_diagnostics(root: Path, gap_m: int, profiles) -> None:
    gap_dir = root / "data" / "processed" / "ml" / f"phase8_3_1_gap_{gap_m}"
    gap_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "phase": "8.3",
        "phase_revision": "8.3.1",
        "study_area_id": AREA_A,
        "spatial_gap": {"enforced_gap_min_m": float(gap_m)},
        "profiles": profiles,
    }
    (gap_dir / f"{AREA_A}_spatial_validation_diagnostics.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )


@pytest.fixture()
def synthetic_project(tmp_path: Path) -> SyntheticProject:
    """Build a minimal but complete on-disk project for Phase 8.5."""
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

    # Phase 8.3.1 diagnostics for the two validated gaps.
    def profile_section(profile: str) -> dict:
        return {
            "profile": profile,
            "profile_label": PROFILE_LABELS[profile],
            "cohort": {
                "total_origins": len(origin_ids),
                "eligible_origins": len(origin_ids),
                "included_in_profile": len(origin_ids),
                "excluded_origins": 0,
                "excluded_not_eligible": 0,
            },
            "recommendation": {
                "recommended": {
                    "block_size_m": 250.0,
                    "n_folds": 2,
                    "n_blocks": 100,
                    # Deliberately omitted: reconstructed counts are verified in
                    # the tests rather than hard-coded here.
                    "origins_per_fold": None,
                    "gap_excluded_training_origins": None,
                    "min_retained_training_fraction": None,
                }
            },
        }

    for gap in DEFAULT_VALIDATION_GAPS_M:
        _write_diagnostics(
            root,
            gap,
            {PROFILE_DIMENSION: profile_section(PROFILE_DIMENSION),
             PROFILE_INDICATOR: profile_section(PROFILE_INDICATOR)},
        )

    return SyntheticProject(
        root=root,
        output_dir=tmp_path / "phase8_5_out",
        origin_ids=origin_ids,
        labels=labels,
    )


# ---------------------------------------------------------------------------
# 1. Constants, caveats and path helpers
# ---------------------------------------------------------------------------
def test_validation_caveat_keys_present():
    assert set(VALIDATION_CAVEATS) >= {"heliopolis", "nasr_city", "obour_city", "global"}


def test_heliopolis_caveats_preserved():
    text = " ".join(VALIDATION_CAVEATS["heliopolis"])
    assert "140 eligible origins" in text
    assert "7 spatial blocks and 2 folds" in text
    assert "0.64" in text
    assert "generalization" in text


def test_nasr_city_caveats_preserved():
    text = " ".join(VALIDATION_CAVEATS["nasr_city"])
    assert "1,045 eligible origins" in text
    assert "250 of the 1,045 origins" in text
    assert "must not be overstated" in text


def test_obour_city_caveats_preserved():
    text = " ".join(VALIDATION_CAVEATS["obour_city"])
    assert "217 eligible origins" in text
    assert "19 mapped POIs" in text
    assert "EG1413" in text
    assert "proof of real-world service absence" in text


def test_global_caveats_preserved():
    text = " ".join(VALIDATION_CAVEATS["global"])
    assert "sensitivity configuration" in text
    assert "do not prove independence" in text
    assert "do not establish scientific validity" in text
    assert "descriptive, not causal" in text
    assert "not ground truth" in text
    assert "must be reported, not hidden" in text


def test_gap_interpretation_note_rejects_proof_of_independence():
    assert "NOT an empirically estimated autocorrelation range" in GAP_INTERPRETATION_NOTE
    assert "does NOT prove" in GAP_INTERPRETATION_NOTE


def test_default_validation_gaps_are_sensitivity_configs():
    assert DEFAULT_VALIDATION_GAPS_M == (0, 500)


def test_assignment_methods_documented():
    assert set(ASSIGNMENT_METHODS) == {
        "kmeans_native_predict",
        "agglomerative_nearest_training_centroid",
        "unsupported",
    }


def test_output_dir_does_not_overlap_phase8_4(tmp_path: Path):
    out = resolve_phase8_5_output_dir(tmp_path)
    assert out.name == OUTPUT_SUBDIR == "phase8_5"
    assert out.parent.name == "ml"


def test_gap_dir_naming_and_diagnostics_path(tmp_path: Path):
    assert resolve_phase8_3_1_dir(500, tmp_path).name == "phase8_3_1_gap_500"
    path = resolve_diagnostics_path(AREA_A, 0, tmp_path)
    assert path.name == f"{AREA_A}_spatial_validation_diagnostics.json"
    assert path.parent.name == "phase8_3_1_gap_0"


# ---------------------------------------------------------------------------
# 2. Label-invariant metrics (ARI / NMI) and edge cases
# ---------------------------------------------------------------------------
def test_label_invariant_agreement_is_permutation_invariant():
    a = {f"o{i}": (0 if i < 5 else 1) for i in range(10)}
    b = {f"o{i}": (7 if i < 5 else 9) for i in range(10)}  # same partition, other ids
    result = label_invariant_agreement(a, b)
    assert result == {
        "n_common_origins": 10,
        "n_clusters_a": 2,
        "n_clusters_b": 2,
        "matched_origins": 10,
        "agreement_fraction": 1.0,
    }


def test_compare_clusterings_identical_partitions_have_ari_one():
    a = {f"o{i}": (0 if i < 6 else 1) for i in range(12)}
    b = {f"o{i}": (1 if i < 6 else 0) for i in range(12)}
    metrics = compare_clusterings(a, b)
    assert metrics is not None
    assert metrics["adjusted_rand_index"] == pytest.approx(1.0)
    assert metrics["normalized_mutual_info"] == pytest.approx(1.0)
    assert metrics["agreement_fraction"] == pytest.approx(1.0)
    assert metrics["n_common_origins"] == 12


def test_compare_clusterings_returns_none_for_single_cluster():
    a = {f"o{i}": 0 for i in range(10)}
    b = {f"o{i}": (0 if i < 5 else 1) for i in range(10)}
    assert compare_clusterings(a, b) is None


def test_compare_clusterings_returns_none_when_too_few_shared_origins():
    a = {"o0": 0, "o1": 1}
    b = {"o1": 0, "o2": 1}  # only one shared origin
    assert MIN_ORIGINS_FOR_SCORE == 2
    assert compare_clusterings(a, b) is None


def test_compare_clusterings_uses_intersection_only():
    a = {f"o{i}": (0 if i < 5 else 1) for i in range(10)}
    b = {f"o{i}": (0 if i < 8 else 1) for i in range(3, 13)}
    metrics = compare_clusterings(a, b)
    assert metrics is not None
    # Only o3..o9 are shared.
    assert metrics["n_common_origins"] == 7


def test_min_clusters_constant_is_two():
    assert MIN_CLUSTERS_FOR_SCORE == 2


# ---------------------------------------------------------------------------
# 3. Held-out assignment behaviour
# ---------------------------------------------------------------------------
def test_assign_held_out_kmeans_uses_native_predict():
    x = _two_blob_arrays()
    train, val = x[:40], x[40:]
    result = assign_held_out_labels(ALGORITHM_KMEANS, train, val, n_clusters=2)
    assert isinstance(result, HeldOutAssignment)
    assert result.supported is True
    assert result.method == "kmeans_native_predict"
    assert result.labels_train is not None and result.labels_val is not None
    assert result.labels_train.shape[0] == train.shape[0]
    assert result.labels_val.shape[0] == val.shape[0]
    assert set(np.unique(result.labels_val)) <= set(np.unique(result.labels_train))


def test_assign_held_out_training_labels_independent_of_validation_rows():
    x = _two_blob_arrays()
    train = x[:40]
    first = assign_held_out_labels(ALGORITHM_KMEANS, train, x[40:], n_clusters=2)
    second = assign_held_out_labels(ALGORITHM_KMEANS, train, x[10:20], n_clusters=2)
    # The validation rows never influence the training fit.
    assert np.array_equal(first.labels_train, second.labels_train)


def test_assign_held_out_agglomerative_uses_documented_centroid_rule():
    x = _two_blob_arrays()
    train, val = x[:40], x[40:]
    result = assign_held_out_labels(ALGORITHM_AGGLOMERATIVE, train, val, n_clusters=2)
    assert result.supported is True
    assert result.method == "agglomerative_nearest_training_centroid"
    assert result.labels_val is not None
    # Held-out origins are assigned to pre-existing clusters, never noise.
    assert set(np.unique(result.labels_val)) <= set(np.unique(result.labels_train))
    assert NOISE_LABEL not in set(np.unique(result.labels_val))


def test_assign_held_out_dbscan_is_explicitly_unsupported():
    x = _two_blob_arrays()
    result = assign_held_out_labels(ALGORITHM_DBSCAN, x[:40], x[40:], n_clusters=None)
    assert result.supported is False
    assert result.method == "unsupported"
    assert result.labels_train is None and result.labels_val is None
    assert any("DBSCAN" in note for note in result.notes)


def test_assign_held_out_unknown_algorithm_is_unsupported():
    x = _two_blob_arrays()
    result = assign_held_out_labels("mystery", x[:40], x[40:], n_clusters=2)
    assert result.supported is False
    assert result.method == "unsupported"


def test_assign_held_out_rejects_k_ge_n_without_fabricating_labels():
    x = _two_blob_arrays(n_per=3)
    train = x[:4]
    for algorithm in (ALGORITHM_KMEANS, ALGORITHM_AGGLOMERATIVE):
        result = assign_held_out_labels(algorithm, train, x[4:], n_clusters=4)
        assert result.supported is True  # the method is supported...
        assert result.labels_train is None and result.labels_val is None  # ...but infeasible
        assert any("infeasible" in note for note in result.notes)


def test_assign_held_out_requires_cluster_count():
    x = _two_blob_arrays()
    with pytest.raises(ClusteringValidationError):
        assign_held_out_labels(ALGORITHM_KMEANS, x[:40], x[40:], n_clusters=None)


# ---------------------------------------------------------------------------
# 4. Cluster profiling (raw values) and size summary
# ---------------------------------------------------------------------------
def _profile_raw_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            ORIGIN_ID: ["a", "b", "c", "d"],
            "accessibility_score": [10.0, 12.0, 100.0, np.nan],
            "connectivity_score": [1.0, 2.0, 3.0, 4.0],
        }
    )


def test_build_cluster_sizes_counts_each_origin_once():
    labels = {"a": 0, "b": 0, "c": 1, "d": NOISE_LABEL}
    sizes = build_cluster_sizes(labels, eligible_count=4)
    counts = dict(zip(sizes["cluster_label"], sizes["n_origins"]))
    assert counts == {0: 2, 1: 1, NOISE_LABEL: 1}
    assert int(counts[0]) == 2
    assert bool(sizes.loc[sizes["cluster_label"] == NOISE_LABEL, "is_noise"].iloc[0]) is True
    assert sizes["n_origins"].sum() == len(labels)


def test_build_cluster_sizes_percentages_use_eligible_denominator():
    labels = {"a": 0, "b": 0, "c": 1, "d": NOISE_LABEL}
    sizes = build_cluster_sizes(labels, eligible_count=4)
    assert float(sizes["pct_of_eligible"].sum()) == pytest.approx(100.0)
    assert float(sizes["pct_of_clustered"].sum()) == pytest.approx(100.0)


def test_build_cluster_profiles_one_row_per_feature_and_cluster():
    labels = {"a": 0, "b": 0, "c": 1, "d": NOISE_LABEL}
    profiles = build_cluster_profiles(
        _profile_raw_frame(),
        labels,
        ("accessibility_score", "connectivity_score"),
        eligible_count=4,
    )
    # 3 clusters (0, 1, noise) x 2 features.
    assert len(profiles) == 6
    assert set(profiles.columns) >= {
        "cluster_label",
        "is_noise",
        "feature",
        "n_origins",
        "pct_of_eligible",
        "mean",
        "median",
        "std",
        "iqr",
        "min",
        "max",
        "missing_count",
    }


def test_build_cluster_profiles_uses_raw_values_and_reports_missing():
    labels = {"a": 0, "b": 0, "c": 1, "d": NOISE_LABEL}
    profiles = build_cluster_profiles(
        _profile_raw_frame(), labels, ("accessibility_score",), eligible_count=4
    )
    cluster0 = profiles.loc[profiles["cluster_label"] == 0].iloc[0]
    assert cluster0["n_origins"] == 2
    assert cluster0["mean"] == pytest.approx(11.0)
    assert cluster0["min"] == pytest.approx(10.0)
    assert cluster0["max"] == pytest.approx(12.0)
    assert cluster0["missing_count"] == 0

    noise = profiles.loc[profiles["cluster_label"] == NOISE_LABEL].iloc[0]
    assert noise["missing_count"] == 1  # origin "d" has a NaN feature


def test_build_cluster_profiles_pct_of_eligible_denominator():
    labels = {"a": 0, "b": 0, "c": 1, "d": NOISE_LABEL}
    profiles = build_cluster_profiles(
        _profile_raw_frame(), labels, ("connectivity_score",), eligible_count=4
    )
    assert float(profiles["pct_of_eligible"].sum()) == pytest.approx(100.0)


# ---------------------------------------------------------------------------
# 5. Geographic summary (EPSG:32636)
# ---------------------------------------------------------------------------
def test_build_geographic_summary_empty_frame_keeps_schema():
    empty = pd.DataFrame(columns=[ORIGIN_ID, METRIC_X_COLUMN, METRIC_Y_COLUMN])
    summary = build_geographic_summary(empty, {})
    assert summary.empty
    assert "crs" in summary.columns
    assert "centroid_x_m" in summary.columns


def test_build_geographic_summary_reports_metric_crs():
    coords = _metric_coords_frame(
        origin_ids=[f"o{i}" for i in range(6)],
        xs=[0.0, 100.0, 200.0, 5000.0, 5100.0, 5200.0],
        ys=[0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    )
    labels = {"o0": 0, "o1": 0, "o2": 0, "o3": 1, "o4": 1, "o5": 1}
    summary = build_geographic_summary(coords, labels)
    assert set(summary["crs"]) == {METRIC_CRS}
    row0 = summary.loc[summary["cluster_label"] == 0].iloc[0]
    assert row0["centroid_x_m"] == pytest.approx(100.0)
    assert row0["span_x_m"] == pytest.approx(200.0)
    assert row0["n_origins"] == 3


def test_build_geographic_summary_separates_noise():
    coords = _metric_coords_frame(
        origin_ids=["o0", "o1", "o2"],
        xs=[0.0, 10.0, 20.0],
        ys=[0.0, 0.0, 0.0],
    )
    labels = {"o0": 0, "o1": 0, "o2": NOISE_LABEL}
    summary = build_geographic_summary(coords, labels)
    assert bool(summary.loc[summary["cluster_label"] == NOISE_LABEL, "is_noise"].iloc[0]) is True


# ---------------------------------------------------------------------------
# 6. Spatial fold plan: origin-id preservation, disjointness, gap accounting
# ---------------------------------------------------------------------------
def test_fold_plan_preserves_origin_ids_and_partitions_cohort(synthetic_project):
    recommendation = load_fold_recommendation(
        AREA_A, PROFILE_DIMENSION, 0, synthetic_project.root
    )
    plan = build_spatial_fold_plan(
        AREA_A, PROFILE_DIMENSION, 0, recommendation, synthetic_project.root
    )
    assert plan is not None

    cohort = set(synthetic_project.origin_ids)
    validation_union: set[str] = set()
    for fold in plan.folds.values():
        validation_union |= set(fold["validation_origin_ids"])
    assert validation_union == cohort
    assert plan.reconciliation["total_validation_origins"] == len(cohort)
    assert plan.reconciliation["cohort_origins"] == len(cohort)


def test_fold_training_and_validation_partitions_are_disjoint(synthetic_project):
    recommendation = load_fold_recommendation(
        AREA_A, PROFILE_DIMENSION, 0, synthetic_project.root
    )
    plan = build_spatial_fold_plan(
        AREA_A, PROFILE_DIMENSION, 0, recommendation, synthetic_project.root
    )
    assert plan is not None
    for fold in plan.folds.values():
        assert set(fold["validation_origin_ids"]).isdisjoint(fold["retained_training_origin_ids"])
        assert set(fold["validation_origin_ids"]).isdisjoint(fold["excluded_training_origin_ids"])
        assert set(fold["retained_training_origin_ids"]).isdisjoint(
            fold["excluded_training_origin_ids"]
        )
        assert fold["n_validation"] == len(fold["validation_origin_ids"])
        assert fold["n_retained_training"] == len(fold["retained_training_origin_ids"])
        assert (
            fold["n_retained_training"] + fold["n_excluded_training"]
            == plan.cohort_origins - fold["n_validation"]
        )


def test_gap_0_excludes_nothing_and_gap_500_excludes_at_least_as_much(synthetic_project):
    rec0 = load_fold_recommendation(AREA_A, PROFILE_DIMENSION, 0, synthetic_project.root)
    rec500 = load_fold_recommendation(AREA_A, PROFILE_DIMENSION, 500, synthetic_project.root)
    plan0 = build_spatial_fold_plan(AREA_A, PROFILE_DIMENSION, 0, rec0, synthetic_project.root)
    plan500 = build_spatial_fold_plan(
        AREA_A, PROFILE_DIMENSION, 500, rec500, synthetic_project.root
    )
    assert plan0 is not None and plan500 is not None

    excluded0 = sum(f["n_excluded_training"] for f in plan0.folds.values())
    excluded500 = sum(f["n_excluded_training"] for f in plan500.folds.values())
    assert excluded0 == 0  # gap 0 is inert
    assert excluded500 >= excluded0

    # Fold membership is identical across gaps: only the training partition shrinks.
    for fold_id, fold in plan0.folds.items():
        assert fold["validation_origin_ids"] == plan500.folds[fold_id]["validation_origin_ids"]


def test_fold_plan_reports_infeasible_recommendation_as_none(synthetic_project):
    plan = build_spatial_fold_plan(
        AREA_A,
        PROFILE_DIMENSION,
        0,
        {"feasible": False, "block_size_m": None, "n_folds": None},
        synthetic_project.root,
    )
    assert plan is None


def test_missing_diagnostics_raises_missing_artifact(synthetic_project):
    from geospatial.clustering.clustering_validation import MissingArtifactError

    with pytest.raises(MissingArtifactError):
        load_fold_recommendation(AREA_A, PROFILE_DIMENSION, 250, synthetic_project.root)


# ---------------------------------------------------------------------------
# 7. Fold-level validation record (scaler / partition isolation)
# ---------------------------------------------------------------------------
def _memory_plan_and_raw():
    accessibility = [0.0] * 5 + [100.0] * 5 + [0.0] * 5 + [100.0] * 5
    raw = pd.DataFrame(
        {
            ORIGIN_ID: [f"o{i}" for i in range(20)],
            "accessibility_score": accessibility,
            # Perfectly agreeing second feature keeps the two blobs unambiguous.
            "connectivity_score": list(accessibility),
            "service_diversity_score": [0.0] * 20,
            "network_density_score": [0.0] * 20,
        }
    )
    folds = {
        0: {
            "validation_origin_ids": [f"o{i}" for i in range(10)],
            "retained_training_origin_ids": [f"o{i}" for i in range(10, 20)],
            "excluded_training_origin_ids": [],
            "n_validation": 10,
            "n_retained_training": 10,
            "n_excluded_training": 0,
            "retention_fraction": 1.0,
        },
        1: {
            "validation_origin_ids": [f"o{i}" for i in range(10, 20)],
            "retained_training_origin_ids": [f"o{i}" for i in range(10)],
            "excluded_training_origin_ids": [],
            "n_validation": 10,
            "n_retained_training": 10,
            "n_excluded_training": 0,
            "retention_fraction": 1.0,
        },
    }
    plan = SpatialFoldPlan(
        area_id=AREA_A,
        profile=PROFILE_DIMENSION,
        gap_m=0,
        block_size_m=250.0,
        n_folds=2,
        n_blocks=2,
        cohort_origins=20,
        folds=folds,
        origins_per_fold={"0": 10, "1": 10},
        fold_diagnostics={},
        gap_accounting={},
        reconciliation={"total_validation_origins": 20},
        source_path="memory://synthetic",
    )
    reference = ReferenceClustering(
        area_id=AREA_A,
        profile=PROFILE_DIMENSION,
        profile_label=PROFILE_LABELS[PROFILE_DIMENSION],
        algorithm=ALGORITHM_KMEANS,
        n_clusters=2,
        feature_names=DIMENSION_FEATURES,
        scaler_name="standard",
        labels={f"o{i}": (0 if i < 5 else 1 if i < 10 else 0 if i < 15 else 1) for i in range(20)},
        n_origins=20,
        feasible=True,
        source_paths={},
    )
    return plan, raw, reference


def test_validate_spatial_fold_keeps_partitions_disjoint():
    plan, raw, reference = _memory_plan_and_raw()
    record = validate_spatial_fold(plan, 0, raw, reference)
    assert record.n_validation == 10
    assert record.n_retained_training == 10
    assert set(record.train_labels).isdisjoint(record.val_labels)
    assert set(record.val_labels) == set(plan.folds[0]["validation_origin_ids"])
    assert set(record.train_labels) == set(plan.folds[0]["retained_training_origin_ids"])


def test_validate_spatial_fold_reports_stability_for_kmeans_reference():
    plan, raw, reference = _memory_plan_and_raw()
    record = validate_spatial_fold(plan, 0, raw, reference)
    assert record.assignment_supported is True
    assert record.assignment_method == "kmeans_native_predict"
    assert record.feasible is True
    assert record.val_vs_reference_ari is not None
    assert record.n_scored_validation == 10
    assert record.n_unassigned_validation == 0


def test_validate_spatial_fold_marks_unsupported_algorithm():
    plan, raw, _ = _memory_plan_and_raw()
    reference = ReferenceClustering(
        area_id=AREA_A,
        profile=PROFILE_DIMENSION,
        profile_label=PROFILE_LABELS[PROFILE_DIMENSION],
        algorithm=ALGORITHM_DBSCAN,
        n_clusters=None,
        feature_names=DIMENSION_FEATURES,
        scaler_name="standard",
        labels={f"o{i}": 0 for i in range(20)},
        n_origins=20,
        feasible=True,
        source_paths={},
    )
    record = validate_spatial_fold(plan, 0, raw, reference)
    assert record.assignment_supported is False
    assert record.feasible is False
    assert record.n_unassigned_validation == 10
    assert record.feasibility_reason


def test_validate_spatial_fold_excludes_unprocessable_rows():
    plan, raw, reference = _memory_plan_and_raw()
    raw.loc[raw[ORIGIN_ID] == "o3", "accessibility_score"] = np.nan
    record = validate_spatial_fold(plan, 0, raw, reference)
    assert record.n_validation_unprocessable == 1
    assert record.n_unassigned_validation == 1
    assert "o3" not in record.val_labels


def test_summarize_gap_aggregates_feasible_folds():
    plan, raw, reference = _memory_plan_and_raw()
    records = [validate_spatial_fold(plan, fid, raw, reference) for fid in (0, 1)]
    summary = summarize_gap(0, records, plan)
    assert summary is not None
    assert summary.n_folds_total == 2
    assert summary.n_folds_feasible == 2
    assert summary.n_validation_origins == 20
    assert summary.mean_val_ari is not None
    assert summary.assignment_method == "kmeans_native_predict"


def test_summarize_gap_returns_none_without_plan():
    assert summarize_gap(0, [], None) is None


def test_pairwise_training_agreement_between_folds():
    plan, raw, reference = _memory_plan_and_raw()
    records = {fid: validate_spatial_fold(plan, fid, raw, reference) for fid in (0, 1)}
    # Fold 0 trains on o10..o19, fold 1 trains on o0..o9 — no shared origins.
    agreement = pairwise_training_agreement({0: records[0].train_labels, 1: records[1].train_labels})
    assert "0|1" in agreement
    assert agreement["0|1"] is None  # no shared training origins


# ---------------------------------------------------------------------------
# 8. Sensitivity comparison (no configuration declared superior)
# ---------------------------------------------------------------------------
def test_sensitivity_rows_never_declare_superiority(synthetic_project):
    result = validate_area_profile(
        AREA_A, PROFILE_DIMENSION, synthetic_project.root
    )
    rows = build_sensitivity_rows(result)
    gaps = {row["gap_m"] for row in rows}
    assert gaps == set(DEFAULT_VALIDATION_GAPS_M)
    for row in rows:
        assert "no configuration is declared superior" in row["note"]


def test_gap_comparison_frame_from_result(synthetic_project):
    from geospatial.clustering.clustering_validation import _gap_comparison_frame

    result = validate_area_profile(
        AREA_A, PROFILE_INDICATOR, synthetic_project.root
    )
    frame = _gap_comparison_frame(result)
    assert set(frame["gap_m"]) == set(DEFAULT_VALIDATION_GAPS_M)
    assert "min_retention_fraction" in frame.columns


# ---------------------------------------------------------------------------
# 9. Full pipeline: outputs, schema and metadata
# ---------------------------------------------------------------------------
def test_run_phase8_5_writes_expected_outputs(synthetic_project):
    payload = run_phase8_5(
        areas=(AREA_A,),
        root=synthetic_project.root,
        output_dir=synthetic_project.output_dir,
    )
    out = synthetic_project.output_dir
    assert (out / "phase8_5_summary.json").exists()
    assert (out / "phase8_5_sensitivity_comparison.csv").exists()

    for profile_label in ("dimension_level", "indicator_level"):
        profile_dir = out / AREA_A / profile_label
        stem = f"{AREA_A}_{profile_label}"
        for suffix in (
            "spatial_fold_validation.csv",
            "gap_comparison.csv",
            "stability_summary.json",
            "cluster_profiles.csv",
            "cluster_sizes.csv",
            "geographic_summary.csv",
            "validation_coverage.json",
            "validation_metadata.json",
        ):
            assert (profile_dir / f"{stem}_{suffix}").exists()

    assert len(payload["results"]) == 2  # two profiles, one area


def test_run_phase8_5_output_schemas(synthetic_project):
    run_phase8_5(
        areas=(AREA_A,),
        root=synthetic_project.root,
        output_dir=synthetic_project.output_dir,
    )
    stem = f"{AREA_A}_dimension_level"
    profile_dir = synthetic_project.output_dir / AREA_A / "dimension_level"

    folds = pd.read_csv(profile_dir / f"{stem}_spatial_fold_validation.csv")
    assert {"gap_m", "fold_id", "n_validation", "assignment_method", "feasible"} <= set(folds.columns)

    profiles = pd.read_csv(profile_dir / f"{stem}_cluster_profiles.csv")
    assert {"cluster_label", "is_noise", "feature", "n_origins", "mean"} <= set(profiles.columns)

    geo = pd.read_csv(profile_dir / f"{stem}_geographic_summary.csv")
    assert "crs" in geo.columns
    if not geo.empty:
        assert set(geo["crs"]) == {METRIC_CRS}


def test_run_phase8_5_metadata_preserves_caveats_and_interpretation(synthetic_project):
    run_phase8_5(
        areas=(AREA_A,),
        root=synthetic_project.root,
        output_dir=synthetic_project.output_dir,
    )
    metadata = json.loads(
        (
            synthetic_project.output_dir
            / AREA_A
            / "dimension_level"
            / f"{AREA_A}_dimension_level_validation_metadata.json"
        ).read_text(encoding="utf-8")
    )
    assert metadata["phase"] == "8.5"
    assert metadata["caveats"]["area"] == VALIDATION_CAVEATS[AREA_A]
    assert metadata["caveats"]["global"] == VALIDATION_CAVEATS["global"]
    assert metadata["gap_interpretation"] == GAP_INTERPRETATION_NOTE
    assert metadata["reference"]["role"] == (
        "descriptive reference clustering (not independent ground truth)"
    )
    assert metadata["reproducibility"]["inputs_modified"] is False
    assert "walkability_score" not in set(metadata["reference"]["feature_names"])


def test_run_phase8_5_cross_area_summary_schema(synthetic_project):
    run_phase8_5(
        areas=(AREA_A,),
        root=synthetic_project.root,
        output_dir=synthetic_project.output_dir,
    )
    summary = json.loads(
        (synthetic_project.output_dir / "phase8_5_summary.json").read_text(encoding="utf-8")
    )
    assert summary["phase"] == "8.5"
    assert summary["gaps_validated"] == list(DEFAULT_VALIDATION_GAPS_M)
    assert summary["gap_interpretation"] == GAP_INTERPRETATION_NOTE
    assert "walkability_score" in summary["target_exclusion"]
    assert summary["caveats"] == VALIDATION_CAVEATS
    assert len(summary["areas"]) == 2  # two profiles


def test_run_phase8_5_never_includes_forbidden_area(tmp_path: Path):
    from geospatial.clustering.feature_matrix import DisallowedStudyAreaError

    with pytest.raises(DisallowedStudyAreaError):
        run_phase8_5(areas=("obour_city_nuca",), root=tmp_path, output_dir=tmp_path / "o")


def test_profiles_are_written_separately(synthetic_project):
    payload = run_phase8_5(
        areas=(AREA_A,),
        root=synthetic_project.root,
        output_dir=synthetic_project.output_dir,
    )
    profiles = {result.profile for result in payload["results"]}
    assert profiles == {PROFILE_DIMENSION, PROFILE_INDICATOR}
    for result in payload["results"]:
        assert result.profile == result.reference.profile
        # Dimension and indicator feature sets never mix.
        assert set(result.reference.feature_names) <= set(
            DIMENSION_FEATURES if result.profile == PROFILE_DIMENSION else INDICATOR_FEATURES
        )


def test_coverage_accounting_reconciles(synthetic_project):
    result = validate_area_profile(AREA_A, PROFILE_DIMENSION, synthetic_project.root)
    coverage = result.coverage
    assert coverage["cohort"]["included_in_profile"] == len(synthetic_project.origin_ids)
    assert coverage["reference_origins"] == len(synthetic_project.origin_ids)
    assert coverage["metric_crs"] == METRIC_CRS


def test_build_area_summary_entry_carries_caveats(synthetic_project):
    result = validate_area_profile(AREA_A, PROFILE_DIMENSION, synthetic_project.root)
    entry = build_area_summary_entry(result)
    assert entry["study_area_id"] == AREA_A
    assert entry["caveats"]["area"] == VALIDATION_CAVEATS[AREA_A]
    assert entry["reference"]["role"].startswith("descriptive reference")


# ---------------------------------------------------------------------------
# 10. Read-only reference loading
# ---------------------------------------------------------------------------
def test_load_reference_clustering_marks_reference_role(synthetic_project):
    reference = load_reference_clustering(AREA_A, PROFILE_DIMENSION, synthetic_project.root)
    assert reference.algorithm == ALGORITHM_KMEANS
    assert reference.n_clusters == 2
    assert reference.scaler_name == "standard"
    assert reference.n_origins == len(synthetic_project.origin_ids)
    assert reference.as_dict()["role"] == (
        "descriptive reference clustering (not independent ground truth)"
    )


def test_load_reference_clustering_missing_feature_names_raises(tmp_path: Path):
    profile_dir = tmp_path / "data" / "processed" / "ml" / "phase8_4" / AREA_A / "dimension_level"
    profile_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{AREA_A}_dimension_level"
    pd.DataFrame({ORIGIN_ID: ["o0"], "cluster_label": [0]}).to_csv(
        profile_dir / f"{stem}_clusters.csv", index=False
    )
    (profile_dir / f"{stem}_selection.json").write_text(
        json.dumps({"recommended_configuration": {"algorithm": "kmeans", "n_clusters_param": 2}}),
        encoding="utf-8",
    )
    (profile_dir / f"{stem}_preprocessing.json").write_text(json.dumps({"scaler": "standard"}), encoding="utf-8")
    with pytest.raises(ClusteringValidationError):
        load_reference_clustering(AREA_A, PROFILE_DIMENSION, tmp_path)


def test_validation_config_rejects_forbidden_target():
    # The documented configuration always excludes walkability_score from features.
    from geospatial.clustering.feature_matrix import FORBIDDEN_FEATURE_COLUMNS

    assert "walkability_score" in FORBIDDEN_FEATURE_COLUMNS
    assert set(DIMENSION_FEATURES).isdisjoint(FORBIDDEN_FEATURE_COLUMNS)
    assert set(INDICATOR_FEATURES).isdisjoint(FORBIDDEN_FEATURE_COLUMNS)
