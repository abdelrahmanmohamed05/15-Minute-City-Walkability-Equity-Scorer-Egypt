"""Phase 8.2 — Feature quality analysis and distribution profiling.

This module performs a **descriptive, non-modelling** analysis of the Phase 8.1
feature matrices. For each active study area and for each of the two independent
feature profiles it computes:

- distribution statistics (count, missingness, central tendency, spread,
  quartiles, IQR, skewness, kurtosis, unique-value counts, zero counts);
- variability flags (constant / near-constant / very low variance / low
  unique-value ratio);
- descriptive outlier detection (IQR and, where statistically appropriate,
  Z-score);
- correlation structure (Pearson and Spearman) with highly correlated pairs;
- cross-area comparison of means, medians, spread, variability and outlier
  rates.

Scope guardrails (Phase 8.2):

- Read-only: the Phase 8.1 matrices and every Phase 2–5 source remain unchanged.
- No imputation, no scaling/normalization, no outlier removal, no feature
  removal, no model training.
- Missing values are reported and excluded from statistics, never set to zero.
- The dimension-level and indicator-level profiles are analysed **separately**
  and are never merged into one correlation matrix.
- Spatially correlated origins are **not** treated as independent observations.
"""

from __future__ import annotations

import json
import platform
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")  # deterministic, headless figure rendering

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from geospatial.clustering.feature_matrix import (  # noqa: E402
    ALLOWED_STUDY_AREAS,
    DIMENSION_FEATURES,
    INDICATOR_FEATURES,
    ORIGIN_ID,
    assert_allowed_area,
    assert_no_forbidden_columns,
    assert_unique_origin_ids,
    validate_required_columns,
)
from geospatial.config.loader import get_project_root  # noqa: E402

# ---------------------------------------------------------------------------
# Profile definitions
# ---------------------------------------------------------------------------
PROFILE_DIMENSION = "dimension"
PROFILE_INDICATOR = "indicator"

PROFILE_FEATURES: dict[str, tuple[str, ...]] = {
    PROFILE_DIMENSION: DIMENSION_FEATURES,
    PROFILE_INDICATOR: INDICATOR_FEATURES,
}

PROFILE_LABELS: dict[str, str] = {
    PROFILE_DIMENSION: "dimension_level",
    PROFILE_INDICATOR: "indicator_level",
}

#: The three study areas analysed in Phase 8.2 (must match the Phase 8.1 allowlist).
ACTIVE_STUDY_AREAS: tuple[str, ...] = ALLOWED_STUDY_AREAS

#: Known, non-negotiable data-coverage limitations that must be preserved in the
#: report (documented Phase 8.0 context — not freshly verified measurements).
KNOWN_LIMITATIONS: tuple[str, ...] = (
    "Heliopolis has a relatively small eligible sample; results must not be "
    "assumed to generalize automatically to larger areas.",
    "Nasr City isochrone coverage is incomplete (sampled) and must not be "
    "assumed to cover every eligible origin.",
    "Obour City has limited mapped POI coverage: 19 POIs across 3 of 5 "
    "categories. Low observed accessibility must not be interpreted as "
    "confirmed real-world service absence.",
)


class FeatureQualityError(ValueError):
    """Base class for Phase 8.2 feature-quality failures."""


class NonFiniteFeatureError(FeatureQualityError):
    """Raised when a feature column contains non-finite (+/-inf) values."""


class InsufficientDataError(FeatureQualityError):
    """Raised when an analysis cannot be performed on the available data."""


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FeatureQualityConfig:
    """Documented, configurable thresholds for the Phase 8.2 analyses."""

    # --- Variability -------------------------------------------------------
    constant_max_unique: int = 1
    near_constant_dominant_freq: float = 0.95
    low_unique_ratio_threshold: float = 0.01
    low_variance_threshold: float = 1e-12

    # --- Outliers ----------------------------------------------------------
    iqr_multiplier: float = 1.5
    extreme_iqr_multiplier: float = 3.0
    zscore_threshold: float = 3.0
    zscore_min_sample: int = 30

    # --- Correlation -------------------------------------------------------
    high_correlation_threshold: float = 0.8

    def as_dict(self) -> dict[str, Any]:
        """Return the threshold set as a plain mapping (for the JSON summary)."""
        return asdict(self)


DEFAULT_CONFIG = FeatureQualityConfig()


# ---------------------------------------------------------------------------
# Numeric helpers
# ---------------------------------------------------------------------------
def _num(value: Any) -> float | None:
    """Return a JSON-safe float, mapping NaN/±inf/None to ``None``."""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if math_is_non_finite(f):
        return None
    return f


def math_is_non_finite(f: float) -> bool:
    """Return True if ``f`` is NaN or infinite."""
    return bool(np.isnan(f) or np.isinf(f))


def _int(value: Any) -> int | None:
    """Return a JSON-safe int, mapping NaN/None to ``None``."""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if math_is_non_finite(f):
        return None
    return int(f)


def _assert_finite(series: pd.Series, feature: str, area_id: str, profile: str) -> None:
    """Raise ``NonFiniteFeatureError`` if ``series`` holds ±inf values."""
    values = series.to_numpy(dtype="float64", copy=False)
    if np.isinf(values).any():
        n_inf = int(np.isinf(values).sum())
        raise NonFiniteFeatureError(
            f"{area_id}/{profile}: feature '{feature}' contains {n_inf} non-finite "
            "(infinite) value(s); Phase 8.2 cannot analyse non-finite features."
        )


# ---------------------------------------------------------------------------
# Input loading + validation
# ---------------------------------------------------------------------------
def resolve_area_feature_paths(area_id: str, root: Path | None = None) -> dict[str, Path]:
    """Return the Phase 8.1 artifact paths for one study area (no I/O).

    Rejects any area outside the Phase 8.1 allowlist *before* touching disk.
    """
    assert_allowed_area(area_id)
    base = (root or get_project_root()) / "data" / "processed" / "ml"
    return {
        "dimension_features": base / f"{area_id}_dimension_features.csv",
        "indicator_features": base / f"{area_id}_indicator_features.csv",
        "feature_metadata": base / f"{area_id}_feature_metadata.csv",
        "feature_quality": base / f"{area_id}_feature_quality.json",
    }


def load_profile_features(
    area_id: str,
    profile: str,
    root: Path | None = None,
) -> pd.DataFrame:
    """Load and validate one Phase 8.1 feature profile for one study area.

    Validation mirrors Phase 8.1: required columns present, unique non-null
    ``origin_id``, no forbidden/derived columns selected as features, numeric
    feature dtypes and no ±inf. Missing (NaN) values are permitted and reported
    by the analyses; they are never filled.
    """
    if profile not in PROFILE_FEATURES:
        raise FeatureQualityError(
            f"Unknown profile '{profile}'; expected one of {list(PROFILE_FEATURES)}."
        )
    assert_allowed_area(area_id)

    features = PROFILE_FEATURES[profile]
    paths = resolve_area_feature_paths(area_id, root)
    key = "dimension_features" if profile == PROFILE_DIMENSION else "indicator_features"
    path = paths[key]
    if not path.exists():
        raise FileNotFoundError(
            f"Missing Phase 8.1 input for {area_id} ({profile}): {path}"
        )

    df = pd.read_csv(path)
    table = f"{area_id}_{profile}_features"
    validate_required_columns(df, [ORIGIN_ID, *features], table)
    assert_unique_origin_ids(df, table)
    assert_no_forbidden_columns(list(features), profile)
    non_numeric = [c for c in features if not pd.api.types.is_numeric_dtype(df[c])]
    if non_numeric:
        raise FeatureQualityError(
            f"Table '{table}' contains non-numeric feature column(s): {non_numeric}."
        )
    for f in features:
        _assert_finite(df[f], f, area_id, profile)
    return df


# ---------------------------------------------------------------------------
# Distribution statistics
# ---------------------------------------------------------------------------
def compute_feature_statistics(series: pd.Series) -> dict[str, Any]:
    """Return descriptive statistics for a single feature.

    Missing values are excluded from the computed statistics and reported
    separately. Undefined values (e.g. skewness with <3 samples, kurtosis with
    <4 samples, variance with <2 samples) are returned as ``None`` rather than
    being fabricated.
    """
    n_total = int(len(series))
    s = series.dropna()
    n = int(len(s))
    n_missing = n_total - n

    stats: dict[str, Any] = {
        "sample_count": n,
        "missing_count": n_missing,
        "missing_pct": round(100.0 * n_missing / n_total, 4) if n_total else 0.0,
        "mean": None,
        "median": None,
        "std": None,
        "variance": None,
        "min": None,
        "max": None,
        "q25": None,
        "q75": None,
        "iqr": None,
        "skewness": None,
        "kurtosis": None,
        "unique_count": int(s.nunique()) if n else 0,
        "unique_ratio": round(s.nunique() / n, 6) if n else None,
        "zero_count": int((s == 0).sum()) if n else 0,
        "zero_pct": round(100.0 * float((s == 0).sum()) / n, 4) if n else 0.0,
    }
    if n == 0:
        return stats

    q25 = float(s.quantile(0.25))
    q75 = float(s.quantile(0.75))
    stats.update(
        {
            "mean": _num(s.mean()),
            "median": _num(s.median()),
            "std": _num(s.std()) if n >= 2 else None,
            "variance": _num(s.var()) if n >= 2 else None,
            "min": _num(s.min()),
            "max": _num(s.max()),
            "q25": _num(q25),
            "q75": _num(q75),
            "iqr": _num(q75 - q25),
            "skewness": _num(s.skew()) if n >= 3 else None,
            "kurtosis": _num(s.kurt()) if n >= 4 else None,
        }
    )
    return stats


def compute_profile_distribution(df: pd.DataFrame, features: tuple[str, ...]) -> dict[str, Any]:
    """Compute distribution statistics for every feature in a profile."""
    return {f: compute_feature_statistics(df[f]) for f in features}


# ---------------------------------------------------------------------------
# Variability analysis
# ---------------------------------------------------------------------------
def analyze_variability(
    series: pd.Series, config: FeatureQualityConfig
) -> dict[str, Any]:
    """Flag constant / near-constant / low-variance / low-uniqueness features.

    Returns the computed evidence (unique count, dominant value and its
    frequency, variance) plus the list of flags and a per-flag explanation.
    No transformation or removal is performed.
    """
    s = series.dropna()
    n = int(len(s))
    nunique = int(s.nunique()) if n else 0
    flags: list[str] = []
    reasons: dict[str, str] = {}

    if n == 0:
        return {
            "sample_count": 0,
            "unique_count": 0,
            "dominant_value": None,
            "dominant_freq": None,
            "variance": None,
            "flags": ["empty"],
            "reasons": {"empty": "No non-missing observations to analyse."},
        }

    counts = s.value_counts()
    dominant_value = counts.index[0]
    dominant_freq = float(counts.iloc[0]) / n
    variance = _num(s.var()) if n >= 2 else None

    if nunique <= config.constant_max_unique:
        flags.append("constant")
        reasons["constant"] = (
            f"Only {nunique} unique value(s) (threshold <= "
            f"{config.constant_max_unique}); the feature carries no variation."
        )
    else:
        if dominant_freq >= config.near_constant_dominant_freq:
            flags.append("near_constant")
            reasons["near_constant"] = (
                f"The single most frequent value accounts for "
                f"{dominant_freq:.4f} of observations (threshold >= "
                f"{config.near_constant_dominant_freq}); variation is dominated "
                "by one value."
            )
        if nunique / n <= config.low_unique_ratio_threshold:
            flags.append("low_unique_ratio")
            reasons["low_unique_ratio"] = (
                f"Unique-value ratio {nunique}/{n} = {nunique / n:.6f} is below the "
                f"threshold {config.low_unique_ratio_threshold}; effective variety "
                "is very low."
            )
        if variance is not None and variance <= config.low_variance_threshold:
            flags.append("very_low_variance")
            reasons["very_low_variance"] = (
                f"Variance {variance:.3e} is at or below the threshold "
                f"{config.low_variance_threshold:.1e}, indicating an "
                "effectively degenerate numeric spread."
            )

    return {
        "sample_count": n,
        "unique_count": nunique,
        "dominant_value": _num(dominant_value),
        "dominant_freq": round(dominant_freq, 6),
        "variance": variance,
        "flags": flags,
        "reasons": reasons,
    }


def analyze_profile_variability(
    df: pd.DataFrame, features: tuple[str, ...], config: FeatureQualityConfig
) -> dict[str, Any]:
    """Run the variability analysis for every feature in a profile."""
    return {f: analyze_variability(df[f], config) for f in features}


# ---------------------------------------------------------------------------
# Outlier analysis
# ---------------------------------------------------------------------------
def analyze_outliers(series: pd.Series, config: FeatureQualityConfig) -> dict[str, Any]:
    """Descriptive outlier detection via the IQR and, optionally, Z-score.

    Outliers are **reported only** — no row is removed, clipped or winsorized and
    no outlier is assumed to be an error. The Z-score method is applied only when
    the sample is large enough (``zscore_min_sample``) and the standard deviation
    is strictly positive; otherwise it is marked not applicable with a reason.
    """
    s = series.dropna()
    n = int(len(s))

    result: dict[str, Any] = {
        "sample_count": n,
        "iqr": {
            "method": "IQR (Tukey)",
            "multiplier": config.iqr_multiplier,
            "q25": None,
            "q75": None,
            "iqr": None,
            "lower_bound": None,
            "upper_bound": None,
            "outlier_count": 0,
            "outlier_pct": 0.0,
        },
        "extreme_iqr": {
            "method": "IQR (Tukey, extreme)",
            "multiplier": config.extreme_iqr_multiplier,
            "lower_bound": None,
            "upper_bound": None,
            "outlier_count": 0,
            "outlier_pct": 0.0,
        },
        "zscore": {
            "method": "Z-score",
            "threshold": config.zscore_threshold,
            "applicable": False,
            "reason": None,
            "outlier_count": None,
            "outlier_pct": None,
        },
    }
    if n == 0:
        result["iqr"]["reason"] = "No non-missing observations."
        result["zscore"]["reason"] = "No non-missing observations."
        return result

    q25 = float(s.quantile(0.25))
    q75 = float(s.quantile(0.75))
    iqr = q75 - q25
    lower = q25 - config.iqr_multiplier * iqr
    upper = q75 + config.iqr_multiplier * iqr
    mask = (s < lower) | (s > upper)
    n_out = int(mask.sum())
    result["iqr"].update(
        {
            "q25": _num(q25),
            "q75": _num(q75),
            "iqr": _num(iqr),
            "lower_bound": _num(lower),
            "upper_bound": _num(upper),
            "outlier_count": n_out,
            "outlier_pct": round(100.0 * n_out / n, 4),
        }
    )

    ex_lower = q25 - config.extreme_iqr_multiplier * iqr
    ex_upper = q75 + config.extreme_iqr_multiplier * iqr
    ex_mask = (s < ex_lower) | (s > ex_upper)
    n_ex = int(ex_mask.sum())
    result["extreme_iqr"].update(
        {
            "lower_bound": _num(ex_lower),
            "upper_bound": _num(ex_upper),
            "outlier_count": n_ex,
            "outlier_pct": round(100.0 * n_ex / n, 4),
        }
    )

    std = s.std()
    if n < config.zscore_min_sample:
        result["zscore"]["reason"] = (
            f"Sample size {n} < minimum {config.zscore_min_sample}; the Z-score is "
            "not statistically appropriate for such a small sample."
        )
    elif not (std is not None and float(std) > 0.0):
        result["zscore"]["reason"] = (
            "Standard deviation is zero (constant feature); Z-score is undefined."
        )
    else:
        z = (s - s.mean()) / float(std)
        z_mask = z.abs() > config.zscore_threshold
        n_z = int(z_mask.sum())
        result["zscore"].update(
            {
                "applicable": True,
                "outlier_count": n_z,
                "outlier_pct": round(100.0 * n_z / n, 4),
            }
        )

    return result


def analyze_profile_outliers(
    df: pd.DataFrame, features: tuple[str, ...], config: FeatureQualityConfig
) -> dict[str, Any]:
    """Run outlier detection for every feature in a profile."""
    return {f: analyze_outliers(df[f], config) for f in features}


# ---------------------------------------------------------------------------
# Correlation analysis
# ---------------------------------------------------------------------------
def _matrix_to_dict(matrix: pd.DataFrame) -> dict[str, dict[str, float | None]]:
    """Convert a correlation matrix to a JSON-safe nested dict (NaN -> None)."""
    out: dict[str, dict[str, float | None]] = {}
    for row in matrix.index:
        out[str(row)] = {str(col): _num(matrix.loc[row, col]) for col in matrix.columns}
    return out


def _high_correlation_pairs(
    pearson: pd.DataFrame,
    spearman: pd.DataFrame,
    threshold: float,
    area_id: str,
    profile: str,
) -> list[dict[str, Any]]:
    """Return the feature pairs whose |correlation| reaches ``threshold``."""
    cols = list(pearson.columns)
    pairs: list[dict[str, Any]] = []
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            a, b = cols[i], cols[j]
            for method, mat in (("pearson", pearson), ("spearman", spearman)):
                value = _num(mat.loc[a, b])
                if value is not None and abs(value) >= threshold:
                    pairs.append(
                        {
                            "study_area": area_id,
                            "profile": profile,
                            "feature_a": str(a),
                            "feature_b": str(b),
                            "method": method,
                            "correlation": value,
                            "abs_correlation": round(abs(value), 6),
                            "multicollinearity_concern": (
                                "Potential multicollinearity: these features share "
                                "substantial linear/monotonic variance. Correlation "
                                "is not causation and this pair is NOT removed."
                            ),
                        }
                    )
    pairs.sort(key=lambda p: (-p["abs_correlation"], p["method"], p["feature_a"]))
    return pairs


def analyze_correlations(
    df: pd.DataFrame,
    features: tuple[str, ...],
    config: FeatureQualityConfig,
    area_id: str = "",
    profile: str = "",
) -> dict[str, Any]:
    """Compute Pearson and Spearman correlations for a single profile.

    The two feature profiles are never combined here: ``features`` always belongs
    to exactly one profile. Constant features yield NaN correlations, which are
    serialised as ``None``. When fewer than two features (or fewer than two
    observations) are available, the analysis is recorded as not applicable.
    """
    n = int(df[list(features)].dropna(how="all").shape[0]) if features else 0
    if len(features) < 2:
        return {
            "applicable": False,
            "reason": "Fewer than two features available for correlation.",
            "pearson": {},
            "spearman": {},
            "high_correlation_pairs": [],
        }

    numeric = df[list(features)]
    pearson = numeric.corr(method="pearson", numeric_only=True)
    spearman = numeric.corr(method="spearman", numeric_only=True)
    pairs = _high_correlation_pairs(
        pearson, spearman, config.high_correlation_threshold, area_id, profile
    )
    return {
        "applicable": True,
        "reason": None,
        "sample_count": n,
        "pearson": _matrix_to_dict(pearson),
        "spearman": _matrix_to_dict(spearman),
        "high_correlation_pairs": pairs,
    }


# ---------------------------------------------------------------------------
# Cross-area comparison
# ---------------------------------------------------------------------------
def build_cross_area_comparison(
    per_area_profile: dict[str, dict[str, Any]],
    profile: str,
) -> dict[str, Any]:
    """Combine per-area results into a per-feature cross-area comparison.

    ``per_area_profile`` maps ``area_id -> {distribution, variability, outliers}``
    for one profile. The output maps ``feature -> {area -> summary}`` plus a
    ``sample_sizes`` block, so differing sample sizes are always visible.
    """
    features = PROFILE_FEATURES[profile]
    comparison: dict[str, Any] = {
        "sample_sizes": {
            area: per_area_profile[area]["n_rows"] for area in per_area_profile
        },
        "features": {},
    }
    for f in features:
        by_area: dict[str, Any] = {}
        means: dict[str, float | None] = {}
        for area, blocks in per_area_profile.items():
            dist = blocks["distribution"][f]
            var = blocks["variability"][f]
            out = blocks["outliers"][f]
            by_area[area] = {
                "sample_count": dist["sample_count"],
                "mean": dist["mean"],
                "median": dist["median"],
                "std": dist["std"],
                "iqr": dist["iqr"],
                "flags": var["flags"],
                "iqr_outlier_pct": out["iqr"]["outlier_pct"],
                "zscore_outlier_pct": out["zscore"]["outlier_pct"],
            }
            means[area] = dist["mean"]
        present = [m for m in means.values() if m is not None]
        spread = (max(present) - min(present)) if len(present) >= 2 else None
        comparison["features"][f] = {
            "by_area": by_area,
            "mean_range_across_areas": _num(spread),
        }
    return comparison


# ---------------------------------------------------------------------------
# Result containers
# ---------------------------------------------------------------------------
@dataclass
class ProfileQuality:
    """Phase 8.2 analysis blocks for one profile of one study area."""

    profile: str
    profile_label: str
    features: tuple[str, ...]
    n_rows: int
    distribution: dict[str, Any]
    variability: dict[str, Any]
    outliers: dict[str, Any]
    correlation: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe mapping of this profile's results."""
        return {
            "profile": self.profile,
            "profile_label": self.profile_label,
            "features": list(self.features),
            "n_rows": self.n_rows,
            "distribution": self.distribution,
            "variability": self.variability,
            "outliers": self.outliers,
            "correlation": self.correlation,
        }


@dataclass
class AreaQuality:
    """Phase 8.2 results for one study area (both profiles)."""

    area_id: str
    profiles: dict[str, ProfileQuality] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe mapping of this area's results."""
        return {
            "study_area_id": self.area_id,
            "profiles": {p.profile_label: p.to_dict() for p in self.profiles.values()},
        }


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def analyze_area(
    area_id: str,
    root: Path | None = None,
    config: FeatureQualityConfig = DEFAULT_CONFIG,
) -> AreaQuality:
    """Run the full Phase 8.2 analysis for one study area (both profiles)."""
    assert_allowed_area(area_id)
    result = AreaQuality(area_id=area_id)
    for profile in (PROFILE_DIMENSION, PROFILE_INDICATOR):
        features = PROFILE_FEATURES[profile]
        df = load_profile_features(area_id, profile, root)
        result.profiles[profile] = ProfileQuality(
            profile=profile,
            profile_label=PROFILE_LABELS[profile],
            features=features,
            n_rows=int(len(df)),
            distribution=compute_profile_distribution(df, features),
            variability=analyze_profile_variability(df, features, config),
            outliers=analyze_profile_outliers(df, features, config),
            correlation=analyze_correlations(df, features, config, area_id, profile),
        )
    return result


# ---------------------------------------------------------------------------
# Output paths
# ---------------------------------------------------------------------------
OUTPUT_SUBDIRS: tuple[str, ...] = (
    "distribution_statistics",
    "variability_analysis",
    "outlier_analysis",
    "correlation_analysis",
    "cross_area_comparison",
    "figures",
)


def resolve_output_dir(root: Path | None = None) -> Path:
    """Return the dedicated Phase 8.2 output directory."""
    return (root or get_project_root()) / "data" / "processed" / "ml" / "phase8_2"


def resolve_report_path(root: Path | None = None) -> Path:
    """Return the Phase 8.2 Markdown report path."""
    return (root or get_project_root()) / "docs" / "phase8" / "phase8_2_feature_quality_analysis.md"


# ---------------------------------------------------------------------------
# CSV writers
# ---------------------------------------------------------------------------
def _distribution_frame(profile_quality: ProfileQuality) -> pd.DataFrame:
    rows = []
    for f in profile_quality.features:
        rows.append({"feature": f, **profile_quality.distribution[f]})
    return pd.DataFrame(rows)


def _variability_frame(profile_quality: ProfileQuality) -> pd.DataFrame:
    rows = []
    for f in profile_quality.features:
        var = profile_quality.variability[f]
        rows.append(
            {
                "feature": f,
                "sample_count": var["sample_count"],
                "unique_count": var["unique_count"],
                "dominant_value": var["dominant_value"],
                "dominant_freq": var["dominant_freq"],
                "variance": var["variance"],
                "flags": ";".join(var["flags"]),
                "reasons": " | ".join(f"{k}: {v}" for k, v in var["reasons"].items()),
            }
        )
    return pd.DataFrame(rows)


def _outlier_frame(profile_quality: ProfileQuality) -> pd.DataFrame:
    rows = []
    for f in profile_quality.features:
        o = profile_quality.outliers[f]
        rows.append(
            {
                "feature": f,
                "sample_count": o["sample_count"],
                "iqr_method": o["iqr"]["method"],
                "iqr_multiplier": o["iqr"]["multiplier"],
                "iqr_q25": o["iqr"]["q25"],
                "iqr_q75": o["iqr"]["q75"],
                "iqr_iqr": o["iqr"]["iqr"],
                "iqr_lower_bound": o["iqr"]["lower_bound"],
                "iqr_upper_bound": o["iqr"]["upper_bound"],
                "iqr_outlier_count": o["iqr"]["outlier_count"],
                "iqr_outlier_pct": o["iqr"]["outlier_pct"],
                "extreme_lower_bound": o["extreme_iqr"]["lower_bound"],
                "extreme_upper_bound": o["extreme_iqr"]["upper_bound"],
                "extreme_outlier_count": o["extreme_iqr"]["outlier_count"],
                "extreme_outlier_pct": o["extreme_iqr"]["outlier_pct"],
                "zscore_method": o["zscore"]["method"],
                "zscore_threshold": o["zscore"]["threshold"],
                "zscore_applicable": o["zscore"]["applicable"],
                "zscore_outlier_count": o["zscore"]["outlier_count"],
                "zscore_outlier_pct": o["zscore"]["outlier_pct"],
                "zscore_reason": o["zscore"]["reason"],
            }
        )
    return pd.DataFrame(rows)


def write_profile_outputs(
    area_id: str, profile_quality: ProfileQuality, base: Path
) -> dict[str, Path]:
    """Write the distribution/variability/outlier/correlation CSV outputs."""
    profile = profile_quality.profile
    written: dict[str, Path] = {}

    dist_path = base / "distribution_statistics" / f"{area_id}_{profile}_distribution_statistics.csv"
    _distribution_frame(profile_quality).to_csv(dist_path, index=False)
    written["distribution"] = dist_path

    var_path = base / "variability_analysis" / f"{area_id}_{profile}_variability.csv"
    _variability_frame(profile_quality).to_csv(var_path, index=False)
    written["variability"] = var_path

    out_path = base / "outlier_analysis" / f"{area_id}_{profile}_outliers.csv"
    _outlier_frame(profile_quality).to_csv(out_path, index=False)
    written["outliers"] = out_path

    corr = profile_quality.correlation
    if corr.get("applicable"):
        for method in ("pearson", "spearman"):
            mat = corr[method]
            frame = pd.DataFrame(mat)
            frame.index.name = "feature"
            mat_path = base / "correlation_analysis" / f"{area_id}_{profile}_correlation_{method}.csv"
            frame.to_csv(mat_path)
            written[f"correlation_{method}"] = mat_path
        pairs_path = base / "correlation_analysis" / f"{area_id}_{profile}_high_correlation_pairs.csv"
        pd.DataFrame(corr["high_correlation_pairs"]).to_csv(pairs_path, index=False)
        written["high_correlation_pairs"] = pairs_path
    return written


def write_cross_area_outputs(
    comparison: dict[str, Any], profile: str, base: Path
) -> Path:
    """Write the cross-area comparison table for one profile."""
    rows = []
    for feature, block in comparison["features"].items():
        for area, summary in block["by_area"].items():
            rows.append(
                {
                    "feature": feature,
                    "study_area": area,
                    "sample_count": summary["sample_count"],
                    "mean": summary["mean"],
                    "median": summary["median"],
                    "std": summary["std"],
                    "iqr": summary["iqr"],
                    "flags": ";".join(summary["flags"]),
                    "iqr_outlier_pct": summary["iqr_outlier_pct"],
                    "zscore_outlier_pct": summary["zscore_outlier_pct"],
                    "mean_range_across_areas": block["mean_range_across_areas"],
                }
            )
    path = base / "cross_area_comparison" / f"cross_area_{profile}_summary.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def _save_figure(fig: "plt.Figure", path: Path) -> None:
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)


def _grid(n_items: int, ncols: int) -> tuple[int, int]:
    return (n_items + ncols - 1) // ncols, ncols


def plot_distributions(
    df: pd.DataFrame,
    features: tuple[str, ...],
    area_id: str,
    profile: str,
    out_path: Path,
) -> bool:
    """Histogram grid for a profile. Returns False if there is nothing to plot."""
    if not features:
        return False
    nrows, ncols = _grid(len(features), 2)
    fig, axes = plt.subplots(nrows, ncols, figsize=(13, 2.9 * nrows))
    axes = np.atleast_1d(axes).ravel()
    for ax, f in zip(axes, features):
        s = df[f].dropna()
        nun = int(s.nunique())
        bins = max(1, min(30, nun)) if nun else 10
        ax.hist(s.to_numpy(dtype="float64"), bins=bins, color="#3b6ea5", edgecolor="black")
        ax.set_title(f, fontsize=10)
        ax.set_xlabel("value")
        ax.set_ylabel("count")
    for ax in axes[len(features):]:
        ax.axis("off")
    fig.suptitle(
        f"{area_id} — {PROFILE_LABELS[profile]} feature distributions",
        fontsize=13,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    _save_figure(fig, out_path)
    return True


def plot_boxplots(
    df: pd.DataFrame,
    features: tuple[str, ...],
    area_id: str,
    profile: str,
    out_path: Path,
) -> bool:
    """Per-feature boxplots (independent axes) for outlier inspection."""
    if not features:
        return False
    nrows, ncols = _grid(len(features), 2)
    fig, axes = plt.subplots(nrows, ncols, figsize=(13, 2.9 * nrows))
    axes = np.atleast_1d(axes).ravel()
    for ax, f in zip(axes, features):
        s = df[f].dropna()
        ax.boxplot(s.to_numpy(dtype="float64"), vert=True, patch_artist=True,
                   boxprops={"facecolor": "#cfe0f3"})
        ax.set_title(f, fontsize=10)
        ax.set_ylabel("value")
        ax.set_xticks([])
    for ax in axes[len(features):]:
        ax.axis("off")
    fig.suptitle(
        f"{area_id} — {PROFILE_LABELS[profile]} feature boxplots (independent scales)",
        fontsize=13,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    _save_figure(fig, out_path)
    return True


def plot_correlation(
    correlation: dict[str, Any],
    area_id: str,
    profile: str,
    out_path: Path,
) -> bool:
    """Pearson + Spearman heatmaps side by side. Returns False if not applicable."""
    if not correlation.get("applicable"):
        return False
    fig, axes = plt.subplots(1, 2, figsize=(16, 7))
    for ax, method in zip(axes, ("pearson", "spearman")):
        mat = pd.DataFrame(correlation[method])
        data = mat.to_numpy(dtype="float64")
        im = ax.imshow(data, cmap="RdBu_r", vmin=-1.0, vmax=1.0)
        ax.set_xticks(range(len(mat.columns)))
        ax.set_yticks(range(len(mat.index)))
        ax.set_xticklabels(mat.columns, rotation=45, ha="right", fontsize=8)
        ax.set_yticklabels(mat.index, fontsize=8)
        ax.set_title(f"{method.capitalize()} correlation", fontsize=11)
        for i in range(len(mat.index)):
            for j in range(len(mat.columns)):
                if np.isnan(data[i, j]):
                    continue
                ax.text(
                    j, i, f"{data[i, j]:.2f}", ha="center", va="center",
                    fontsize=7, color="black",
                )
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.suptitle(
        f"{area_id} — {PROFILE_LABELS[profile]} correlation structure", fontsize=13
    )
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    _save_figure(fig, out_path)
    return True


def plot_cross_area_means(
    comparison: dict[str, Any],
    profile: str,
    out_path: Path,
) -> bool:
    """Per-feature bar chart of the per-area means (independent scales)."""
    features = list(comparison["features"].keys())
    if not features:
        return False
    areas = list(comparison["sample_sizes"].keys())
    nrows, ncols = _grid(len(features), 2)
    fig, axes = plt.subplots(nrows, ncols, figsize=(13, 2.9 * nrows))
    axes = np.atleast_1d(axes).ravel()
    for ax, f in zip(axes, features):
        means = [comparison["features"][f]["by_area"][a]["mean"] for a in areas]
        vals = [0.0 if m is None else m for m in means]
        ax.bar(range(len(areas)), vals, color="#4a7c59")
        ax.set_xticks(range(len(areas)))
        ax.set_xticklabels(
            [f"{a}\n(n={comparison['sample_sizes'][a]})" for a in areas], fontsize=8
        )
        ax.set_title(f, fontsize=10)
        ax.set_ylabel("mean")
    for ax in axes[len(features):]:
        ax.axis("off")
    fig.suptitle(
        f"Cross-area mean comparison — {PROFILE_LABELS[profile]} (independent scales)",
        fontsize=13,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    _save_figure(fig, out_path)
    return True


def generate_figures(
    area_results: list[AreaQuality],
    comparisons: dict[str, dict[str, Any]],
    loaded: dict[str, dict[str, pd.DataFrame]],
    base: Path,
) -> list[dict[str, Any]]:
    """Generate all Phase 8.2 figures; record any that could not be produced."""
    figures_dir = base / "figures"
    notes: list[dict[str, Any]] = []

    def note(name: str, produced: bool, reason: str | None = None) -> None:
        notes.append({"figure": name, "produced": produced, "reason": reason})

    for area in area_results:
        area_id = area.area_id
        for profile, pq in area.profiles.items():
            df = loaded[area_id][profile]
            dist_name = f"{area_id}_{profile}_distributions.png"
            ok = plot_distributions(df, pq.features, area_id, profile, figures_dir / dist_name)
            note(dist_name, ok, None if ok else "No features available.")

            box_name = f"{area_id}_{profile}_boxplots.png"
            ok = plot_boxplots(df, pq.features, area_id, profile, figures_dir / box_name)
            note(box_name, ok, None if ok else "No features available.")

            corr_name = f"{area_id}_{profile}_correlation_heatmaps.png"
            ok = plot_correlation(pq.correlation, area_id, profile, figures_dir / corr_name)
            note(
                corr_name,
                ok,
                None if ok else pq.correlation.get("reason", "Correlation not applicable."),
            )

    for profile, comparison in comparisons.items():
        name = f"cross_area_{profile}_mean_comparison.png"
        ok = plot_cross_area_means(comparison, profile, figures_dir / name)
        note(name, ok, None if ok else "No features available.")
    return notes


# ---------------------------------------------------------------------------
# JSON summary
# ---------------------------------------------------------------------------
def _software_versions() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "matplotlib": matplotlib.__version__,
    }


def build_summary(
    area_results: list[AreaQuality],
    comparisons: dict[str, dict[str, Any]],
    config: FeatureQualityConfig,
    figure_notes: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assemble the machine-readable Phase 8.2 JSON summary."""
    return {
        "phase": "8.2",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "software_versions": _software_versions(),
        "config": config.as_dict(),
        "profiles": {
            "dimension_level": list(DIMENSION_FEATURES),
            "indicator_level": list(INDICATOR_FEATURES),
        },
        "active_study_areas": list(ACTIVE_STUDY_AREAS),
        "study_areas": {a.area_id: a.to_dict() for a in area_results},
        "cross_area_comparison": comparisons,
        "figures": figure_notes,
        "known_limitations": list(KNOWN_LIMITATIONS),
        "guardrails": [
            "Descriptive analysis only — no model training in Phase 8.2.",
            "Phase 8.1 feature matrices and all Phase 2–5 sources left unchanged.",
            "No imputation; missing values reported, never set to zero.",
            "No scaling or normalization applied to source matrices.",
            "No outliers removed, clipped or winsorized; no features removed.",
            "Profiles analysed separately; never merged into one correlation matrix.",
            "Spatially correlated origins are not treated as independent observations.",
        ],
    }


# ---------------------------------------------------------------------------
# Markdown report
# ---------------------------------------------------------------------------
def _fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def build_markdown_report(
    summary: dict[str, Any],
    area_results: list[AreaQuality],
    comparisons: dict[str, dict[str, Any]],
    figure_notes: list[dict[str, Any]],
) -> str:
    """Render the comprehensive Phase 8.2 Markdown report from actual results."""
    cfg = summary["config"]
    lines: list[str] = []
    lines.append("# Phase 8.2 — Feature Quality Analysis & Distribution Profiling")
    lines.append("")
    lines.append("**Project:** 15-Minute City Walkability & Equity Scorer — Egypt  ")
    lines.append(f"**Generated (UTC):** {summary['generated_at_utc']}  ")
    lines.append(f"**Active study areas:** {', '.join(summary['active_study_areas'])}")
    lines.append("")
    lines.append("This is a descriptive, non-modelling stage. It inspects the validated")
    lines.append("Phase 8.1 feature matrices only; it does not train models, impute,")
    lines.append("scale, remove outliers, or modify any upstream dataset.")
    lines.append("")

    # Methodology
    lines.append("## 1. Methodology and thresholds")
    lines.append("")
    lines.append("Two independent feature profiles are analysed separately and are never")
    lines.append("merged:")
    lines.append("")
    lines.append(f"- **Dimension level** (4 features): {', '.join(summary['profiles']['dimension_level'])}")
    lines.append(f"- **Indicator level** (11 features): {', '.join(summary['profiles']['indicator_level'])}")
    lines.append("")
    lines.append("| Analysis | Method | Threshold / parameter |")
    lines.append("| --- | --- | --- |")
    lines.append(
        f"| Distribution | count/missing/mean/median/std/variance/min/max/q25/q75/IQR/skew/kurt/nunique/zero | n/a |"
    )
    lines.append(f"| Constant | unique count | <= {cfg['constant_max_unique']} |")
    lines.append(f"| Near-constant | dominant-value frequency | >= {cfg['near_constant_dominant_freq']} |")
    lines.append(f"| Low unique ratio | nunique / n | <= {cfg['low_unique_ratio_threshold']} |")
    lines.append(f"| Very low variance | variance | <= {cfg['low_variance_threshold']:.1e} |")
    lines.append(f"| Outlier (IQR) | Tukey fences | k = {cfg['iqr_multiplier']} (extreme k = {cfg['extreme_iqr_multiplier']}) |")
    lines.append(
        f"| Outlier (Z-score) | |z| > threshold, n >= {cfg['zscore_min_sample']} | z = {cfg['zscore_threshold']} |"
    )
    lines.append(f"| High correlation | |r| | >= {cfg['high_correlation_threshold']} |")
    lines.append("")
    lines.append("**Undefined statistics** (e.g. skewness with <3 samples, kurtosis with")
    lines.append("<4 samples, variance with <2 samples) are reported as *n/a*, never")
    lines.append("fabricated. Missing values are excluded from statistics and counted, never")
    lines.append("replaced with zero.")
    lines.append("")

    # Inputs
    lines.append("## 2. Inputs and sample sizes")
    lines.append("")
    lines.append("| Study area | Rows (dimension) | Rows (indicator) |")
    lines.append("| --- | --- | --- |")
    for area in area_results:
        d = area.profiles[PROFILE_DIMENSION].n_rows
        i = area.profiles[PROFILE_INDICATOR].n_rows
        lines.append(f"| {area.area_id} | {d} | {i} |")
    lines.append("")

    # Per-area findings
    lines.append("## 3. Per-area findings")
    lines.append("")
    for area in area_results:
        lines.append(f"### 3.{list(a.area_id for a in area_results).index(area.area_id) + 1} {area.area_id}")
        lines.append("")
        for profile, pq in area.profiles.items():
            lines.append(f"#### {pq.profile_label}")
            lines.append("")
            lines.append("| Feature | n | mean | median | std | IQR | skew | zero% | nunique | flags | IQR out% | Z out% |")
            lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
            for f in pq.features:
                d = pq.distribution[f]
                v = pq.variability[f]
                o = pq.outliers[f]
                z = o["zscore"]["outlier_pct"]
                flags = ",".join(v["flags"]) if v["flags"] else "-"
                lines.append(
                    "| {f} | {n} | {mean} | {med} | {std} | {iqr} | {skew} | {zp} | {nu} | {fl} | {io} | {zo} |".format(
                        f=f,
                        n=d["sample_count"],
                        mean=_fmt(d["mean"]),
                        med=_fmt(d["median"]),
                        std=_fmt(d["std"]),
                        iqr=_fmt(d["iqr"]),
                        skew=_fmt(d["skewness"]),
                        zp=_fmt(d["zero_pct"], 2),
                        nu=d["unique_count"],
                        fl=flags,
                        io=_fmt(o["iqr"]["outlier_pct"], 2),
                        zo=_fmt(z, 2),
                    )
                )
            lines.append("")
            flagged = {f: v for f, v in pq.variability.items() if v["flags"]}
            if flagged:
                lines.append("Variability flags and reasons:")
                lines.append("")
                for f, v in flagged.items():
                    lines.append(f"- **{f}** → `{', '.join(v['flags'])}`")
                    for reason in v["reasons"].values():
                        lines.append(f"  - {reason}")
                lines.append("")
            else:
                lines.append("No features were flagged as constant, near-constant, very-low-variance or low-uniqueness.")
                lines.append("")
            if pq.correlation.get("applicable"):
                pairs = pq.correlation["high_correlation_pairs"]
                if pairs:
                    lines.append(
                        f"Highly correlated pairs (|r| >= {cfg['high_correlation_threshold']}):"
                    )
                    lines.append("")
                    for p in pairs:
                        lines.append(
                            f"- {p['feature_a']} ~ {p['feature_b']} ({p['method']}): "
                            f"r = {_fmt(p['correlation'])} — potential multicollinearity (not causation; pair retained)."
                        )
                    lines.append("")
                else:
                    lines.append(
                        f"No feature pair reached |r| >= {cfg['high_correlation_threshold']} "
                        "for this profile."
                    )
                    lines.append("")
            else:
                lines.append(f"Correlation not applicable: {pq.correlation.get('reason')}")
                lines.append("")
        lines.append("")

    # Cross-area
    lines.append("## 4. Cross-area comparison")
    lines.append("")
    lines.append("Sample sizes differ by area and are reported alongside every statistic:")
    lines.append("")
    lines.append("| Profile | Feature | " + " | ".join(a.area_id + " mean" for a in area_results) + " | mean range |")
    lines.append("| --- | --- |" + " --- |" * (len(area_results) + 1))
    for profile, comparison in comparisons.items():
        for f, block in comparison["features"].items():
            cells = []
            for area in area_results:
                cells.append(_fmt(block["by_area"][area.area_id]["mean"]))
            lines.append(
                f"| {PROFILE_LABELS[profile]} | {f} | " + " | ".join(cells)
                + f" | {_fmt(block['mean_range_across_areas'])} |"
            )
    lines.append("")
    for profile, comparison in comparisons.items():
        sizes = ", ".join(f"{k}={v}" for k, v in comparison["sample_sizes"].items())
        lines.append(f"- **{PROFILE_LABELS[profile]}** sample sizes: {sizes}.")
    lines.append("")

    # Figures
    lines.append("## 5. Figures")
    lines.append("")
    produced = [n for n in figure_notes if n["produced"]]
    skipped = [n for n in figure_notes if not n["produced"]]
    lines.append(f"Produced {len(produced)} figures under `data/processed/ml/phase8_2/figures/`.")
    lines.append("")
    for n in produced:
        lines.append(f"- `{n['figure']}`")
    if skipped:
        lines.append("")
        lines.append("**Not produced (insufficient data / not applicable):**")
        lines.append("")
        for n in skipped:
            lines.append(f"- `{n['figure']}` — {n['reason']}")
    lines.append("")

    # Limitations
    lines.append("## 6. Scientific limitations")
    lines.append("")
    lines.append("- Outlier detection (IQR/Z-score) is descriptive only. Skewed and")
    lines.append("  spatially heterogeneous distributions can generate observations that are")
    lines.append("  statistically extreme yet entirely legitimate; outliers are **not**")
    lines.append("  errors and are **not** removed, clipped or winsorized.")
    lines.append("- Correlation is not causation, and these observations are spatially")
    lines.append("  correlated; origins are **not** independent samples. Correlation")
    lines.append("  structure must not be over-interpreted and no feature is removed on the")
    lines.append("  basis of correlation alone.")
    lines.append("- Cross-area differences reflect *measured/covered* data, not confirmed")
    lines.append("  real-world differences. The following documented coverage limitations are")
    lines.append("  preserved verbatim from the Phase 8.0 audit:")
    lines.append("")
    for lim in summary["known_limitations"]:
        lines.append(f"  - {lim}")
    lines.append("")
    lines.append("- No missing observations were fabricated and no unobserved service")
    lines.append("  availability was inferred.")
    lines.append("")

    # Recommendations
    lines.append("## 7. Recommendations for Phase 8.3 — Spatial Validation Design")
    lines.append("")
    lines.append("1. Carry forward the variability flags so Phase 8.3 can decide — explicitly")
    lines.append("   and with justification — whether flagged features enter clustering.")
    lines.append("2. Treat any feature pair at or above the correlation threshold as a")
    lines.append("   multicollinearity candidate for dimension-reduction or feature-choice")
    lines.append("   discussion, not as an automatic removal.")
    lines.append("3. Design clustering validation to respect spatial autocorrelation (e.g.")
    lines.append("   spatially blocked resampling) rather than assuming independent origins.")
    lines.append("4. Keep per-area sample sizes visible in all downstream comparisons; do not")
    lines.append("   pool areas without accounting for unequal coverage (Heliopolis small,")
    lines.append("   Nasr City partially sampled, Obour City sparse POI coverage).")
    lines.append("5. Retain the descriptive outlier lists for sensitivity review, but do not")
    lines.append("   delete or clip observations in the source matrices.")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(
        "Phase 8.2 is a descriptive analytical stage. No models were trained, no"
    )
    lines.append(
        "imputation/scaling was applied, no observations were removed, and no upstream"
    )
    lines.append("dataset or Phase 8.1 artifact was modified.")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Top-level pipeline
# ---------------------------------------------------------------------------
def run_phase8_2(
    areas: tuple[str, ...] = ACTIVE_STUDY_AREAS,
    root: Path | None = None,
    config: FeatureQualityConfig = DEFAULT_CONFIG,
    output_dir: Path | None = None,
    report_path: Path | None = None,
) -> dict[str, Any]:
    """Execute the full Phase 8.2 pipeline and write all artifacts.

    Returns a mapping with the output directory, the JSON summary, the list of
    :class:`AreaQuality` results and the figure notes.
    """
    for area in areas:
        assert_allowed_area(area)

    base = output_dir or resolve_output_dir(root)
    for sub in OUTPUT_SUBDIRS:
        (base / sub).mkdir(parents=True, exist_ok=True)

    area_results: list[AreaQuality] = []
    loaded: dict[str, dict[str, pd.DataFrame]] = {}
    for area in areas:
        result = analyze_area(area, root, config)
        area_results.append(result)
        loaded[area] = {
            profile: load_profile_features(area, profile, root)
            for profile in (PROFILE_DIMENSION, PROFILE_INDICATOR)
        }
        for pq in result.profiles.values():
            write_profile_outputs(area, pq, base)

    # Cross-area comparison (per profile, kept separate).
    comparisons: dict[str, dict[str, Any]] = {}
    for profile in (PROFILE_DIMENSION, PROFILE_INDICATOR):
        blocks = {
            a.area_id: {
                "n_rows": a.profiles[profile].n_rows,
                "distribution": a.profiles[profile].distribution,
                "variability": a.profiles[profile].variability,
                "outliers": a.profiles[profile].outliers,
            }
            for a in area_results
        }
        comparisons[profile] = build_cross_area_comparison(blocks, profile)
        write_cross_area_outputs(comparisons[profile], profile, base)

    figure_notes = generate_figures(area_results, comparisons, loaded, base)

    summary = build_summary(area_results, comparisons, config, figure_notes)
    summary_path = base / "phase8_2_feature_quality_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    markdown = build_markdown_report(summary, area_results, comparisons, figure_notes)
    md_path = report_path or resolve_report_path(root)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(markdown, encoding="utf-8")

    return {
        "output_dir": base,
        "summary_path": summary_path,
        "report_path": md_path,
        "summary": summary,
        "area_results": area_results,
        "figure_notes": figure_notes,
    }
