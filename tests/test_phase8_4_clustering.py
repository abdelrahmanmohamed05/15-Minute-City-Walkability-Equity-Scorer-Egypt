"""Phase 8.4 — exploratory unsupervised clustering tests.

All fixtures are synthetic and in-memory (two separated Gaussian blobs). No test
reads the real Phase 8.1/8.2/8.3 artifacts except when explicitly pointed at a
``tmp_path`` output directory. No test trains a validated model; the assertions
cover reproducibility, gating, separation and output schema only.

These tests are authored but **not executed** as part of the Phase 8.4 task.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from geospatial.clustering.feature_matrix import (
    DIMENSION_FEATURES,
    INDICATOR_FEATURES,
    ORIGIN_ID,
    DisallowedStudyAreaError,
)
from geospatial.clustering.unsupervised_clustering import (
    ALGORITHM_AGGLOMERATIVE,
    ALGORITHM_DBSCAN,
    ALGORITHM_KMEANS,
    BASELINE_VARIANT,
    DEFAULT_ALGORITHMS,
    DEPENDENCY_SENSITIVITY_VARIANTS,
    EXPLORATORY_CAVEATS,
    KNOWN_FEATURE_DEPENDENCIES,
    NOISE_LABEL,
    PROFILE_DIMENSION,
    PROFILE_FEATURES,
    PROFILE_INDICATOR,
    SCALER_ROBUST,
    SCALER_STANDARD,
    SELECTION_RULE,
    ClusteringConfig,
    InsufficientSamplesError,
    InvalidClusterConfigurationError,
    UnknownProfileError,
    UnknownVariantError,
    build_assignment_frame,
    build_cluster_size_summary,
    build_reproducibility_metadata,
    candidate_is_feasible,
    check_scaler_availability,
    detect_unprocessable_rows,
    evaluate_candidate_configs,
    evaluate_labels,
    fit_candidate_labels,
    preprocess_profile,
    run_profile_clustering,
    select_configuration,
    select_profile_features,
    variant_feature_list,
    write_cross_area_summary,
    write_profile_outputs,
)

AREA_A = "heliopolis"
AREA_B = "nasr_city"


# ---------------------------------------------------------------------------
# Synthetic builders
# ---------------------------------------------------------------------------
def _blob_frame(
    profile: str = PROFILE_INDICATOR,
    area: str = AREA_A,
    n_per: int = 25,
    seed: int = 0,
    separation: float = 6.0,
) -> pd.DataFrame:
    """Return a deterministic two-blob frame with the profile's features."""
    features = PROFILE_FEATURES[profile]
    rng = np.random.default_rng(seed)
    d = len(features)
    blocks = [
        rng.normal(loc=np.zeros(d), scale=1.0, size=(n_per, d)),
        rng.normal(loc=np.full(d, separation), scale=1.0, size=(n_per, d)),
    ]
    values = np.vstack(blocks)
    df = pd.DataFrame(values, columns=list(features))
    df.insert(0, ORIGIN_ID, [f"{area}_orig_{i:05d}" for i in range(len(df))])
    return df


def _candidate(
    algorithm: str = ALGORITHM_KMEANS,
    k: int = 2,
    silhouette: float = 0.5,
    ch: float = 100.0,
    db: float = 1.0,
    min_size: int = 10,
    noise_fraction: float = 0.0,
    valid: bool = True,
) -> dict:
    return {
        "algorithm": algorithm,
        "n_clusters_param": k,
        "n_clusters": k,
        "n_samples": 50,
        "n_noise": 0,
        "noise_fraction": noise_fraction,
        "min_cluster_size": min_size,
        "max_cluster_size": 40,
        "silhouette": silhouette,
        "calinski_harabasz": ch,
        "davies_bouldin": db,
        "metric_notes": [],
        "valid": valid,
        "invalid_reason": None if valid else "invalid",
        "feasible": False,
    }


# ---------------------------------------------------------------------------
# Feature-profile separation
# ---------------------------------------------------------------------------
def test_profile_feature_separation_dimension_vs_indicator():
    dim = variant_feature_list(PROFILE_DIMENSION, BASELINE_VARIANT)
    ind = variant_feature_list(PROFILE_INDICATOR, BASELINE_VARIANT)
    assert dim == DIMENSION_FEATURES
    assert ind == INDICATOR_FEATURES
    # The two profiles never share a feature.
    assert set(dim).isdisjoint(set(ind))


def test_select_profile_features_returns_only_profile_columns():
    dim_df = _blob_frame(PROFILE_DIMENSION)
    ind_df = _blob_frame(PROFILE_INDICATOR)
    selected = select_profile_features(ind_df, PROFILE_INDICATOR)
    assert list(selected.columns) == [ORIGIN_ID, *INDICATOR_FEATURES]
    assert set(selected.columns).isdisjoint(set(DIMENSION_FEATURES))
    # Selecting the dimension profile from the indicator frame fails clearly.
    with pytest.raises(Exception):
        select_profile_features(ind_df, PROFILE_DIMENSION)
    assert list(select_profile_features(dim_df, PROFILE_DIMENSION).columns) == [
        ORIGIN_ID,
        *DIMENSION_FEATURES,
    ]


def test_unknown_profile_is_rejected():
    with pytest.raises(UnknownProfileError):
        variant_feature_list("not_a_profile", BASELINE_VARIANT)


def test_profiles_are_clustered_separately():
    ind_df = _blob_frame(PROFILE_INDICATOR)
    dim_df = _blob_frame(PROFILE_DIMENSION)
    ind_result = run_profile_clustering(AREA_A, PROFILE_INDICATOR, ind_df)
    dim_result = run_profile_clustering(AREA_A, PROFILE_DIMENSION, dim_df)
    assert set(ind_result.feature_names) == set(INDICATOR_FEATURES)
    assert set(dim_result.feature_names) == set(DIMENSION_FEATURES)
    assert not (set(ind_result.feature_names) & set(dim_result.feature_names))


# ---------------------------------------------------------------------------
# Dependency-aware variants
# ---------------------------------------------------------------------------
def test_baseline_variant_preserves_full_indicator_list():
    assert variant_feature_list(PROFILE_INDICATOR, BASELINE_VARIANT) == INDICATOR_FEATURES


def test_sensitivity_variant_excludes_exactly_documented_features():
    name = "no_area_constant_scale_duplicates"
    spec = DEPENDENCY_SENSITIVITY_VARIANTS[name]
    remaining = variant_feature_list(PROFILE_INDICATOR, name)
    assert set(INDICATOR_FEATURES) - set(remaining) == set(spec["excluded_features"])
    # Baseline is untouched by any variant definition.
    assert set(INDICATOR_FEATURES) == set(variant_feature_list(PROFILE_INDICATOR, BASELINE_VARIANT))


def test_unknown_variant_is_rejected():
    with pytest.raises(UnknownVariantError):
        variant_feature_list(PROFILE_INDICATOR, "does_not_exist")


def test_known_dependency_findings_are_documented():
    pairs = {frozenset(d["features"]) for d in KNOWN_FEATURE_DEPENDENCIES}
    assert frozenset({"intersection_density_per_sqkm", "local_intersections_3plus"}) in pairs
    assert frozenset({"local_network_density_km_per_sqkm", "local_physical_length_km"}) in pairs
    # Each documented dependency states an action that never drops the feature.
    for dep in KNOWN_FEATURE_DEPENDENCIES:
        assert "drop" in dep["action"]
        assert dep["features"]


# ---------------------------------------------------------------------------
# Origin-id preservation and study-area isolation
# ---------------------------------------------------------------------------
def test_origin_ids_preserved_in_order():
    df = _blob_frame(PROFILE_INDICATOR)
    pre = preprocess_profile(df, PROFILE_INDICATOR)
    assert list(pre.scaled[ORIGIN_ID]) == list(df[ORIGIN_ID])
    result = run_profile_clustering(AREA_A, PROFILE_INDICATOR, df)
    assert list(result.assignment[ORIGIN_ID]) == list(df[ORIGIN_ID])


def test_assignment_length_mismatch_is_rejected():
    with pytest.raises(Exception):
        build_assignment_frame(np.array(["a", "b"]), np.array([0, 1, 0]))


def test_study_area_isolation_by_prefix():
    df_a = _blob_frame(PROFILE_INDICATOR, area=AREA_A)
    df_b = _blob_frame(PROFILE_INDICATOR, area=AREA_B)
    res_a = run_profile_clustering(AREA_A, PROFILE_INDICATOR, df_a)
    res_b = run_profile_clustering(AREA_B, PROFILE_INDICATOR, df_b)
    assert set(res_a.assignment[ORIGIN_ID]).isdisjoint(set(res_b.assignment[ORIGIN_ID]))
    assert all(o.startswith(AREA_A) for o in res_a.assignment[ORIGIN_ID])
    assert all(o.startswith(AREA_B) for o in res_b.assignment[ORIGIN_ID])


def test_unavailable_study_area_is_rejected():
    with pytest.raises(DisallowedStudyAreaError):
        run_profile_clustering("obour_city_nuca", PROFILE_INDICATOR, _blob_frame())


# ---------------------------------------------------------------------------
# Scaling behaviour
# ---------------------------------------------------------------------------
def test_standard_scaling_gives_zero_mean_unit_variance():
    df = _blob_frame(PROFILE_INDICATOR)
    pre = preprocess_profile(df, PROFILE_INDICATOR)
    assert pre.scaler_name == SCALER_STANDARD
    scaled = pre.scaled[list(INDICATOR_FEATURES)].to_numpy()
    assert np.allclose(scaled.mean(axis=0), 0.0, atol=1e-9)
    assert np.allclose(scaled.std(axis=0), 1.0, atol=1e-6)


def test_robust_scaling_records_median_and_iqr():
    df = _blob_frame(PROFILE_INDICATOR)
    pre = preprocess_profile(
        df, PROFILE_INDICATOR, ClusteringConfig(scaler=SCALER_ROBUST)
    )
    assert pre.scaler_name == SCALER_ROBUST
    for f in INDICATOR_FEATURES:
        assert "median" in pre.scaler_stats[f]
        assert "iqr" in pre.scaler_stats[f]


def test_scaling_is_fit_separately_per_area():
    df_a = _blob_frame(PROFILE_INDICATOR, area=AREA_A, seed=1)
    df_b = _blob_frame(PROFILE_INDICATOR, area=AREA_B, seed=2, separation=2.0)
    pre_a = preprocess_profile(df_a, PROFILE_INDICATOR)
    pre_b = preprocess_profile(df_b, PROFILE_INDICATOR)
    # Different inputs => different fitted scaling statistics (fit per call).
    assert pre_a.scaler_stats != pre_b.scaler_stats


def test_scaler_availability_reports_documented_scalers():
    availability = check_scaler_availability()
    assert availability[SCALER_STANDARD] is True
    assert availability[SCALER_ROBUST] is True


# ---------------------------------------------------------------------------
# Missing / non-finite handling
# ---------------------------------------------------------------------------
def test_missing_values_excluded_and_documented():
    df = _blob_frame(PROFILE_INDICATOR)
    df.loc[3, "local_real_nodes"] = np.nan
    keep_mask, excluded = detect_unprocessable_rows(df, INDICATOR_FEATURES, PROFILE_INDICATOR)
    assert keep_mask.sum() == len(df) - 1
    assert len(excluded) == 1
    assert excluded[0]["origin_id"] == df.loc[3, ORIGIN_ID]
    assert "missing" in excluded[0]["reason"]

    pre = preprocess_profile(df, PROFILE_INDICATOR)
    assert pre.n_excluded == 1
    assert pre.n_retained == len(df) - 1
    assert df.loc[3, ORIGIN_ID] not in set(pre.scaled[ORIGIN_ID])
    # Metadata records the exclusion (never a silent removal).
    meta = pre.metadata()
    assert meta["n_excluded_rows"] == 1
    assert meta["excluded_rows"][0]["origin_id"] == df.loc[3, ORIGIN_ID]
    assert meta["imputation"].startswith("none")


def test_non_finite_values_excluded_and_documented():
    df = _blob_frame(PROFILE_INDICATOR)
    df.loc[5, "acc_band_15m_score"] = np.inf
    keep_mask, excluded = detect_unprocessable_rows(df, INDICATOR_FEATURES, PROFILE_INDICATOR)
    assert keep_mask.sum() == len(df) - 1
    assert "non-finite" in excluded[0]["reason"]
    pre = preprocess_profile(df, PROFILE_INDICATOR)
    assert np.isfinite(pre.scaled[list(INDICATOR_FEATURES)].to_numpy()).all()


def test_no_silent_imputation_in_scaled_matrix():
    df = _blob_frame(PROFILE_INDICATOR)
    df.loc[0, INDICATOR_FEATURES[0]] = np.nan
    pre = preprocess_profile(df, PROFILE_INDICATOR)
    assert not pre.scaled[list(pre.feature_names)].isna().any().any()


def test_all_rows_unprocessable_raises_insufficient():
    df = _blob_frame(PROFILE_INDICATOR, n_per=5)
    for f in INDICATOR_FEATURES:
        df[f] = np.nan
    with pytest.raises(InsufficientSamplesError):
        preprocess_profile(df, PROFILE_INDICATOR)


def test_too_few_processable_origins_raises():
    df = _blob_frame(PROFILE_INDICATOR, n_per=3)
    with pytest.raises(InsufficientSamplesError):
        run_profile_clustering(
            AREA_A, PROFILE_INDICATOR, df, ClusteringConfig(min_samples_for_clustering=10)
        )


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------
def test_same_seed_reproduces_labels():
    df = _blob_frame(PROFILE_INDICATOR)
    config = ClusteringConfig(random_seed=7)
    r1 = run_profile_clustering(AREA_A, PROFILE_INDICATOR, df, config)
    r2 = run_profile_clustering(AREA_A, PROFILE_INDICATOR, df, config)
    assert list(r1.assignment["cluster_label"]) == list(r2.assignment["cluster_label"])


def test_reproducibility_metadata_records_seed_and_versions():
    meta = build_reproducibility_metadata(ClusteringConfig(random_seed=99))
    assert meta["random_seed"] == 99
    assert meta["software_versions"]["python"]
    assert meta["inputs_modified"] is False


# ---------------------------------------------------------------------------
# Candidate cluster-count validation + invalid configurations
# ---------------------------------------------------------------------------
def test_candidate_cluster_counts_are_validated_not_raised():
    df = _blob_frame(PROFILE_INDICATOR, n_per=6)  # n = 12
    pre = preprocess_profile(df, PROFILE_INDICATOR)
    config = ClusteringConfig(k_values=(2, 50), min_samples_for_clustering=2)
    candidates = evaluate_candidate_configs(pre.scaled[list(pre.feature_names)].to_numpy(), config)
    by_k = {c["n_clusters_param"]: c for c in candidates if c["algorithm"] == ALGORITHM_KMEANS}
    assert by_k[2]["valid"] is True
    assert by_k[50]["valid"] is False
    assert by_k[50]["invalid_reason"]


def test_fit_candidate_labels_rejects_k_ge_n():
    X = np.random.default_rng(0).normal(size=(5, 3))
    # k == n is a degenerate all-singletons partition and must be rejected.
    with pytest.raises(InvalidClusterConfigurationError):
        fit_candidate_labels(ALGORITHM_KMEANS, X, ClusteringConfig(), n_clusters=5)
    with pytest.raises(InvalidClusterConfigurationError):
        fit_candidate_labels(ALGORITHM_AGGLOMERATIVE, X, ClusteringConfig(), n_clusters=5)
    # k > n is impossible for any algorithm and must also be rejected.
    with pytest.raises(InvalidClusterConfigurationError):
        fit_candidate_labels(ALGORITHM_AGGLOMERATIVE, X, ClusteringConfig(), n_clusters=9)


def test_single_cluster_is_invalid():
    X = np.random.default_rng(0).normal(size=(20, 3))
    labels = np.zeros(20, dtype=int)
    record = evaluate_labels(labels, X)
    assert record["valid"] is False
    assert "two" in record["invalid_reason"]
    assert record["n_clusters"] == 1


def test_all_singletons_is_invalid():
    X = np.random.default_rng(0).normal(size=(20, 3))
    labels = np.arange(20)
    record = evaluate_labels(labels, X)
    assert record["valid"] is False
    assert "degenerate" in record["invalid_reason"]


def test_empty_input_is_invalid():
    record = evaluate_labels(np.array([], dtype=int), np.zeros((0, 3)))
    assert record["valid"] is False
    assert record["invalid_reason"]


def test_dbscan_is_not_enabled_by_default():
    assert ALGORITHM_DBSCAN not in DEFAULT_ALGORITHMS
    assert ALGORITHM_KMEANS in DEFAULT_ALGORITHMS
    assert ALGORITHM_AGGLOMERATIVE in DEFAULT_ALGORITHMS


# ---------------------------------------------------------------------------
# Metric calculation
# ---------------------------------------------------------------------------
def test_metric_calculation_on_two_well_separated_blobs():
    df = _blob_frame(PROFILE_INDICATOR, n_per=25, separation=8.0)
    pre = preprocess_profile(df, PROFILE_INDICATOR)
    X = pre.scaled[list(pre.feature_names)].to_numpy()
    labels = np.array([0] * 25 + [1] * 25)
    record = evaluate_labels(labels, X)
    assert record["valid"] is True
    assert record["n_clusters"] == 2
    assert record["cluster_sizes"] == {"0": 25, "1": 25}
    assert record["min_cluster_size"] == 25
    assert record["silhouette"] is not None and record["silhouette"] > 0.5
    assert record["calinski_harabasz"] is not None and record["calinski_harabasz"] > 0
    assert record["davies_bouldin"] is not None and record["davies_bouldin"] > 0


def test_metrics_handle_noise_labels_defensively():
    df = _blob_frame(PROFILE_INDICATOR, n_per=25, separation=8.0)
    pre = preprocess_profile(df, PROFILE_INDICATOR)
    X = pre.scaled[list(pre.feature_names)].to_numpy()
    labels = np.array([0] * 24 + [NOISE_LABEL] + [1] * 25)
    record = evaluate_labels(labels, X)
    assert record["n_noise"] == 1
    assert record["n_clusters"] == 2
    assert record["valid"] is True


# ---------------------------------------------------------------------------
# Recommendation rule (never "highest metric wins")
# ---------------------------------------------------------------------------
def test_feasibility_gates_respect_min_cluster_size():
    config = ClusteringConfig(min_cluster_size=5)
    good = _candidate(k=2, min_size=10)
    good["feasible"] = candidate_is_feasible(good, config)
    bad = _candidate(k=3, min_size=1)
    bad["feasible"] = candidate_is_feasible(bad, config)
    assert good["feasible"] is True
    assert bad["feasible"] is False


def test_selection_prefers_parsimony_within_tolerance():
    config = ClusteringConfig(selection_silhouette_tolerance=0.05)
    c2 = _candidate(k=2, silhouette=0.50)
    c3 = _candidate(k=3, silhouette=0.52)  # within 0.05 of best
    c5 = _candidate(k=5, silhouette=0.20)  # far below
    for c in (c2, c3, c5):
        c["feasible"] = candidate_is_feasible(c, config)
    selection = select_configuration([c2, c3, c5], config)
    assert selection["recommended"]["n_clusters"] == 2  # most parsimonious within tolerance
    assert selection["rule"] == SELECTION_RULE


def test_selection_returns_none_when_nothing_is_feasible():
    config = ClusteringConfig()
    infeasible = _candidate(k=9, silhouette=0.9)  # too many clusters
    infeasible["feasible"] = candidate_is_feasible(infeasible, config)
    selection = select_configuration([infeasible], config)
    assert selection["recommended"] is None
    assert "No feasible" in selection["rationale"]


# ---------------------------------------------------------------------------
# Output schema and metadata
# ---------------------------------------------------------------------------
def test_output_schema_and_metadata(tmp_path):
    df = _blob_frame(PROFILE_INDICATOR)
    config = ClusteringConfig(random_seed=3)
    result = run_profile_clustering(AREA_A, PROFILE_INDICATOR, df, config)
    paths = write_profile_outputs(result, config, tmp_path)

    for key in (
        "clusters",
        "candidate_metrics",
        "cluster_size_summary",
        "feature_cluster_map",
        "feature_input_map",
        "preprocessing",
        "selection",
        "summary",
    ):
        assert paths[key].exists(), key

    clusters = pd.read_csv(paths["clusters"])
    assert list(clusters.columns) == [ORIGIN_ID, "cluster_label", "is_noise"]
    assert len(clusters) == len(df)

    summary = json.loads(paths["summary"].read_text(encoding="utf-8"))
    assert summary["phase"] == "8.4"
    assert summary["profile"] == PROFILE_INDICATOR
    assert summary["variant"] == BASELINE_VARIANT
    assert summary["baseline_preserved"] is True
    assert summary["feature_names"] == list(INDICATOR_FEATURES)
    assert "exploratory_caveats" in summary
    assert summary["reproducibility"]["random_seed"] == 3

    preprocessing = json.loads(paths["preprocessing"].read_text(encoding="utf-8"))
    assert preprocessing["scaler"] == SCALER_STANDARD
    assert preprocessing["feature_names"] == list(INDICATOR_FEATURES)
    assert preprocessing["origin_ids_preserved"] is True

    metrics = pd.read_csv(paths["candidate_metrics"])
    assert {"algorithm", "n_clusters_param", "silhouette", "feasible"} <= set(metrics.columns)


def test_baseline_and_variant_outputs_are_separated(tmp_path):
    df = _blob_frame(PROFILE_INDICATOR)
    config = ClusteringConfig(random_seed=1)
    baseline = run_profile_clustering(AREA_A, PROFILE_INDICATOR, df, config)
    variant = run_profile_clustering(
        AREA_A, PROFILE_INDICATOR, df, config, variant="no_topology_redundancy"
    )
    write_profile_outputs(baseline, config, tmp_path)
    write_profile_outputs(variant, config, tmp_path)

    base_dir = tmp_path / AREA_A / "indicator_level"
    variant_dir = base_dir / "variants" / "no_topology_redundancy"
    assert (base_dir / f"{AREA_A}_indicator_level_clusters.csv").exists()
    assert (variant_dir / f"{AREA_A}_indicator_level_no_topology_redundancy_clusters.csv").exists()
    # The variant does not overwrite the baseline feature list.
    assert set(baseline.feature_names) == set(INDICATOR_FEATURES)
    assert "three_way_plus_pct" not in set(variant.feature_names)


def test_cluster_size_summary_schema():
    assignment = build_assignment_frame(
        np.array(["a", "b", "c", "d"]), np.array([0, 0, 1, NOISE_LABEL])
    )
    summary = build_cluster_size_summary(assignment)
    assert set(summary.columns) == {"cluster_label", "is_noise", "n_origins", "fraction"}
    counts = dict(zip(summary["cluster_label"], summary["n_origins"]))
    assert counts[0] == 2 and counts[1] == 1 and counts[NOISE_LABEL] == 1
    # Noise is represented separately, never merged into a regular cluster.
    is_noise = dict(zip(summary["cluster_label"], summary["is_noise"]))
    assert not bool(is_noise[0]) and not bool(is_noise[1]) and bool(is_noise[NOISE_LABEL])
    # Each origin is counted exactly once, so the fractions sum to 1.
    assert sum(counts.values()) == len(assignment) == 4
    assert float(summary["fraction"].sum()) == pytest.approx(1.0)


def test_cross_area_summary_schema(tmp_path):
    config = ClusteringConfig()
    area_summaries = [
        {"study_area_id": AREA_A, "profiles": {}, "exploratory_caveats": {}},
    ]
    path = write_cross_area_summary(area_summaries, config, tmp_path)
    assert path.exists()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["phase"] == "8.4"
    assert "selection_rule" in payload
    assert "spatial_note" in payload
    assert payload["scaling"]["default"] == SCALER_STANDARD
    assert payload["algorithms"]["default"]


def test_exploratory_caveats_preserved_for_all_areas():
    for area in ("heliopolis", "nasr_city", "obour_city"):
        assert area in EXPLORATORY_CAVEATS
    assert "140" in EXPLORATORY_CAVEATS["heliopolis"]
    assert "250" in EXPLORATORY_CAVEATS["nasr_city"]
    assert "19" in EXPLORATORY_CAVEATS["obour_city"]
    assert "Phase 8.5" in EXPLORATORY_CAVEATS["global"]
