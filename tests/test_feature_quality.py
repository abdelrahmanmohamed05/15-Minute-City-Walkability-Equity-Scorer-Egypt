"""Phase 8.2 — feature-quality analysis tests (distribution, variability,
outliers, correlation, cross-area, schema validation)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from geospatial.clustering.feature_matrix import (
    DIMENSION_FEATURES,
    DisallowedStudyAreaError,
    DuplicateOriginError,
    MissingSourceColumnError,
)
from geospatial.clustering.feature_quality import (
    DEFAULT_CONFIG,
    PROFILE_DIMENSION,
    FeatureQualityConfig,
    NonFiniteFeatureError,
    analyze_correlations,
    analyze_outliers,
    analyze_variability,
    build_cross_area_comparison,
    compute_feature_statistics,
    load_profile_features,
)

AREA = "heliopolis"


# ---------------------------------------------------------------------------
# Helpers — synthetic data only, never touching real processed artifacts.
# ---------------------------------------------------------------------------
def _series(values: list[float | None]) -> pd.Series:
    return pd.Series(values, dtype="float64")


def _valid_dim_df(n: int = 6) -> pd.DataFrame:
    data: dict[str, object] = {"origin_id": [f"{AREA}_orig_{i + 1:05d}" for i in range(n)]}
    for idx, col in enumerate(DIMENSION_FEATURES):
        data[col] = np.linspace(1.0, 2.0, n) + idx
    return pd.DataFrame(data)


def _write_dim_csv(root, df: pd.DataFrame, area: str = AREA):
    out = root / "data" / "processed" / "ml"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{area}_dimension_features.csv"
    df.to_csv(path, index=False)
    return path


# ---------------------------------------------------------------------------
# Distribution statistics
# ---------------------------------------------------------------------------
def test_distribution_statistics_basic():
    stats = compute_feature_statistics(_series([1, 2, 3, 4, 5]))
    assert stats["sample_count"] == 5
    assert stats["missing_count"] == 0
    assert stats["mean"] == pytest.approx(3.0)
    assert stats["median"] == pytest.approx(3.0)
    assert stats["std"] == pytest.approx(np.sqrt(2.5))
    assert stats["variance"] == pytest.approx(2.5)
    assert stats["min"] == pytest.approx(1.0)
    assert stats["max"] == pytest.approx(5.0)
    assert stats["q25"] == pytest.approx(2.0)
    assert stats["q75"] == pytest.approx(4.0)
    assert stats["iqr"] == pytest.approx(2.0)
    assert stats["unique_count"] == 5
    assert stats["zero_count"] == 0


def test_missing_values_are_counted_not_filled():
    stats = compute_feature_statistics(_series([1, 2, None, 4]))
    assert stats["sample_count"] == 3
    assert stats["missing_count"] == 1
    assert stats["missing_pct"] == pytest.approx(25.0)
    # Missing value must NOT be treated as a zero: mean stays 7/3, not 7/4.
    assert stats["mean"] == pytest.approx(7.0 / 3.0)
    assert stats["zero_count"] == 0


def test_insufficient_sample_returns_none_statistics():
    stats = compute_feature_statistics(_series([]))
    assert stats["sample_count"] == 0
    assert stats["mean"] is None
    assert stats["std"] is None
    assert stats["skewness"] is None
    assert stats["kurtosis"] is None
    assert stats["unique_count"] == 0


def test_single_sample_undefined_moments_are_none():
    stats = compute_feature_statistics(_series([5.0]))
    assert stats["sample_count"] == 1
    assert stats["mean"] == pytest.approx(5.0)
    assert stats["std"] is None
    assert stats["variance"] is None
    assert stats["skewness"] is None
    assert stats["kurtosis"] is None
    assert stats["unique_count"] == 1


# ---------------------------------------------------------------------------
# Variability
# ---------------------------------------------------------------------------
def test_constant_feature_flagged_with_reason():
    result = analyze_variability(_series([7, 7, 7, 7]), DEFAULT_CONFIG)
    assert "constant" in result["flags"]
    assert result["variance"] == pytest.approx(0.0)
    assert result["reasons"]["constant"]


def test_near_constant_feature_flagged():
    values = [1.0] * 96 + [2.0, 3.0, 4.0, 5.0]
    result = analyze_variability(_series(values), DEFAULT_CONFIG)
    assert "near_constant" in result["flags"]
    assert result["dominant_freq"] == pytest.approx(0.96)
    assert "constant" not in result["flags"]


def test_low_unique_ratio_flagged():
    values = [float(i % 5) for i in range(1000)]
    result = analyze_variability(_series(values), DEFAULT_CONFIG)
    assert "low_unique_ratio" in result["flags"]
    assert result["unique_count"] == 5


def test_healthy_feature_has_no_flags():
    values = np.linspace(0.0, 100.0, 200)
    result = analyze_variability(_series(list(values)), DEFAULT_CONFIG)
    assert result["flags"] == []


def test_configurable_threshold_changes_flagging():
    values = [1.0] * 80 + list(np.linspace(2.0, 100.0, 20))
    strict = FeatureQualityConfig(near_constant_dominant_freq=0.5)
    lax = FeatureQualityConfig(near_constant_dominant_freq=0.99)
    assert "near_constant" in analyze_variability(_series(values), strict)["flags"]
    assert "near_constant" not in analyze_variability(_series(values), lax)["flags"]


# ---------------------------------------------------------------------------
# Outliers
# ---------------------------------------------------------------------------
def test_iqr_outlier_boundaries_and_count():
    values = list(range(1, 21)) + [500]
    result = analyze_outliers(_series([float(v) for v in values]), DEFAULT_CONFIG)
    iqr = result["iqr"]
    assert iqr["outlier_count"] == 1
    assert iqr["upper_bound"] == pytest.approx(16.0 + 1.5 * 10.0)  # q75 + k*iqr
    assert iqr["lower_bound"] == pytest.approx(6.0 - 1.5 * 10.0)
    assert result["extreme_iqr"]["outlier_count"] == 1


def test_iqr_zero_spread_detects_extreme():
    values = [10.0] * 10 + [1000.0]
    result = analyze_outliers(_series(values), DEFAULT_CONFIG)
    assert result["iqr"]["iqr"] == pytest.approx(0.0)
    assert result["iqr"]["outlier_count"] == 1


def test_zscore_applicable_for_large_sample():
    values = list(np.arange(50, dtype=float)) + [1000.0]
    result = analyze_outliers(_series(values), DEFAULT_CONFIG)
    assert result["zscore"]["applicable"] is True
    assert result["zscore"]["outlier_count"] >= 1


def test_zscore_not_applicable_for_small_sample():
    result = analyze_outliers(_series([1.0, 2.0, 3.0, 4.0, 5.0]), DEFAULT_CONFIG)
    assert result["zscore"]["applicable"] is False
    assert result["zscore"]["outlier_count"] is None
    assert "small sample" in result["zscore"]["reason"].lower()


def test_zscore_not_applicable_for_constant_feature():
    result = analyze_outliers(_series([3.0] * 50), DEFAULT_CONFIG)
    assert result["zscore"]["applicable"] is False
    assert "zero" in result["zscore"]["reason"].lower()


# ---------------------------------------------------------------------------
# Correlation
# ---------------------------------------------------------------------------
def test_pearson_and_spearman_correlation_values():
    a = np.arange(1, 21, dtype=float)
    df = pd.DataFrame({"origin_id": [f"o{i}" for i in range(20)], "a": a, "b": 2 * a})
    cfg = DEFAULT_CONFIG
    result = analyze_correlations(df, ("a", "b"), cfg, AREA, PROFILE_DIMENSION)
    assert result["applicable"] is True
    assert result["pearson"]["a"]["b"] == pytest.approx(1.0)
    assert result["spearman"]["a"]["b"] == pytest.approx(1.0)


def test_spearman_detects_monotonic_nonlinear_relation():
    a = np.arange(1, 21, dtype=float)
    df = pd.DataFrame({"origin_id": [f"o{i}" for i in range(20)], "a": a, "b": a ** 3})
    result = analyze_correlations(df, ("a", "b"), DEFAULT_CONFIG, AREA, PROFILE_DIMENSION)
    assert result["spearman"]["a"]["b"] == pytest.approx(1.0)
    assert result["pearson"]["a"]["b"] < 0.99  # strictly linear correlation is weaker


def test_high_correlation_pair_flagged_not_removed():
    a = np.arange(1, 21, dtype=float)
    df = pd.DataFrame({"origin_id": [f"o{i}" for i in range(20)], "a": a, "b": 3 * a})
    result = analyze_correlations(df, ("a", "b"), DEFAULT_CONFIG, AREA, PROFILE_DIMENSION)
    pairs = result["high_correlation_pairs"]
    assert len(pairs) == 2  # pearson + spearman
    assert all(p["multicollinearity_concern"] for p in pairs)
    # feature columns remain present in the input frame (nothing removed)
    assert set(df.columns) == {"origin_id", "a", "b"}


def test_correlation_not_applicable_with_single_feature():
    df = pd.DataFrame({"origin_id": ["o1", "o2"], "a": [1.0, 2.0]})
    result = analyze_correlations(df, ("a",), DEFAULT_CONFIG, AREA, PROFILE_DIMENSION)
    assert result["applicable"] is False
    assert result["high_correlation_pairs"] == []


# ---------------------------------------------------------------------------
# Cross-area comparison
# ---------------------------------------------------------------------------
def _blocks(df: pd.DataFrame, features: tuple[str, ...]) -> dict:
    return {
        "n_rows": int(len(df)),
        "distribution": {f: compute_feature_statistics(df[f]) for f in features},
        "variability": {f: analyze_variability(df[f], DEFAULT_CONFIG) for f in features},
        "outliers": {f: analyze_outliers(df[f], DEFAULT_CONFIG) for f in features},
    }


def test_cross_area_comparison_structure_and_ranges():
    small = pd.DataFrame(
        {"origin_id": [f"s{i}" for i in range(5)],
         **{f: np.full(5, 10.0) for f in DIMENSION_FEATURES}}
    )
    large = pd.DataFrame(
        {"origin_id": [f"l{i}" for i in range(30)],
         **{f: np.linspace(0.0, 40.0, 30) for f in DIMENSION_FEATURES}}
    )
    comparison = build_cross_area_comparison(
        {"heliopolis": _blocks(small, DIMENSION_FEATURES),
         "nasr_city": _blocks(large, DIMENSION_FEATURES)},
        PROFILE_DIMENSION,
    )
    assert comparison["sample_sizes"] == {"heliopolis": 5, "nasr_city": 30}
    feat = DIMENSION_FEATURES[0]
    assert comparison["features"][feat]["by_area"]["heliopolis"]["mean"] == pytest.approx(10.0)
    assert comparison["features"][feat]["by_area"]["heliopolis"]["flags"] == ["constant"]
    assert comparison["features"][feat]["mean_range_across_areas"] == pytest.approx(10.0)


# ---------------------------------------------------------------------------
# Loader: schema validation, duplicates, non-finite, allowlist
# ---------------------------------------------------------------------------
def test_load_profile_features_valid(tmp_path):
    _write_dim_csv(tmp_path, _valid_dim_df())
    df = load_profile_features(AREA, PROFILE_DIMENSION, root=tmp_path)
    assert len(df) == 6
    assert set(DIMENSION_FEATURES).issubset(df.columns)


def test_schema_validation_missing_feature_column(tmp_path):
    df = _valid_dim_df().drop(columns=[DIMENSION_FEATURES[0]])
    _write_dim_csv(tmp_path, df)
    with pytest.raises(MissingSourceColumnError):
        load_profile_features(AREA, PROFILE_DIMENSION, root=tmp_path)


def test_duplicate_origin_ids_rejected(tmp_path):
    df = _valid_dim_df()
    df.loc[1, "origin_id"] = df.loc[0, "origin_id"]
    _write_dim_csv(tmp_path, df)
    with pytest.raises(DuplicateOriginError):
        load_profile_features(AREA, PROFILE_DIMENSION, root=tmp_path)


def test_non_finite_feature_values_rejected(tmp_path):
    df = _valid_dim_df()
    df.loc[0, DIMENSION_FEATURES[0]] = np.inf
    _write_dim_csv(tmp_path, df)
    with pytest.raises(NonFiniteFeatureError):
        load_profile_features(AREA, PROFILE_DIMENSION, root=tmp_path)


def test_disallowed_area_rejected_before_io():
    with pytest.raises(DisallowedStudyAreaError):
        load_profile_features("obour_city_nuca", PROFILE_DIMENSION)
