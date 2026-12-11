"""Phase 8.6 — clustering explainability for the exploratory Phase 8.4 clusters.

This module is a **read-only, descriptive explainability layer** built on top of
the exploratory Phase 8.4 baseline clustering (the primary source of cluster
membership) and the Phase 8.5 spatial-fold validation artifacts (supporting
stability evidence). It answers a deliberately narrow question: *what
descriptively distinguishes each discovered group, and how much of that
description is supported by the project's own spatial-fold stability evidence?*

What this module is **not**:

- It is **not** causal inference. Every statement describes *measured*
  differences between groups of origins; no statement claims that any feature
  causes membership in a group.
- It is **not** supervised feature importance. There is no target, no label to
  predict, and no model to attribute. ``walkability_score`` is never a feature,
  a target, an explanatory variable or an importance source.
- It is **not** ground truth. The Phase 8.4 clustering is an *exploratory,
  descriptive* grouping; the Phase 8.5 stability metrics describe internal
  consistency, not scientific validity.

Design guardrails (Phase 8.6):

- **Read-only inputs.** Every Phase 2–8.5 artifact is read, never written. All
  Phase 8.6 output lives under ``data/processed/ml/phase8_6/``.
- **Membership by origin id only.** Clusters are joined to features by
  ``origin_id``; row position is never used and one-to-one alignment is
  asserted.
- **Two independent profiles.** Dimension-level (4 features) and indicator-level
  (11 features) explainability run as separate workflows and are never merged.
- **Study areas are never combined.** Each area is explained on its own
  population; ``obour_city_nuca`` is never loaded.
- **No forbidden features.** The derived composite target, its classifications,
  identifier/coordinate/provenance columns, equity flags and the metric
  coordinate / block / fold columns are rejected as explanatory features.
- **No imputation.** Missing feature values are excluded from statistics and
  reported as counts; they are never filled.
- **No coordinates as explanatory features.** Geography is reported only as
  *separate supporting context* in the project metric CRS (EPSG:32636).
- **Report the limitation.** Zero-variance groups, missing values and absent
  stability artifacts are reported explicitly rather than hidden.

The distinction math is documented in :func:`build_distinction_metrics`.
"""

from __future__ import annotations

import json
import math
import platform
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd

from geospatial.clustering.feature_matrix import (
    ALLOWED_STUDY_AREAS,
    DIMENSION_FEATURES,
    FORBIDDEN_FEATURE_COLUMNS,
    ORIGIN_ID,
    assert_allowed_area,
    assert_no_forbidden_columns,
    assert_unique_origin_ids,
    validate_required_columns,
)
from geospatial.clustering.feature_quality import (
    PROFILE_DIMENSION,
    PROFILE_FEATURES,
    PROFILE_INDICATOR,
    PROFILE_LABELS,
    compute_feature_statistics,
    load_profile_features,
    resolve_area_feature_paths,
)
from geospatial.clustering.spatial_validation import (
    BLOCK_ID_COLUMN,
    DOCUMENTED_ELIGIBLE_ORIGINS,
    FOLD_ID_COLUMN,
    METRIC_CRS,
    METRIC_X_COLUMN,
    METRIC_Y_COLUMN,
    MORAN_I_REFERENCE,
    load_origin_cohort_metric,
)
from geospatial.clustering.unsupervised_clustering import (
    NOISE_LABEL,
    resolve_clustering_output_dir,
)
from geospatial.clustering.clustering_validation import (
    GAP_INTERPRETATION_NOTE,
    VALIDATION_CAVEATS,
    ReferenceClustering,
    build_cluster_profiles,
    build_cluster_sizes,
    build_geographic_summary,
    resolve_phase8_5_output_dir,
    resolve_reference_clustering_dir,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
#: Phase 8.6 output subdirectory (never overlaps Phase 8.4 / 8.5).
OUTPUT_SUBDIR: str = "phase8_6"

#: Spatial-gap sensitivity configurations whose Phase 8.5 evidence is integrated.
DEFAULT_GAPS_M: tuple[int, ...] = (0, 500)

#: Columns that must never be used as explanatory features in Phase 8.6. This is
#: the Phase 8.1 forbidden set plus the metric coordinate / spatial design
#: columns (which are *context*, never explanations).
EXPLAINABILITY_FORBIDDEN_FEATURES: frozenset[str] = frozenset(
    set(FORBIDDEN_FEATURE_COLUMNS)
    | {
        METRIC_X_COLUMN,
        METRIC_Y_COLUMN,
        BLOCK_ID_COLUMN,
        FOLD_ID_COLUMN,
        "cluster_label",
        "is_noise",
    }
)

#: Substrings that must never appear in an auto-generated interpretation label.
#: These encode value judgements or equity/socio-economic claims the data cannot
#: support. The interpretation layer uses neutral, feature-derived wording only.
BANNED_INTERPRETATION_TOKENS: tuple[str, ...] = (
    "income",
    "poor",
    "wealthy",
    "rich",
    "affluent",
    "slum",
    "ghetto",
    "deprived",
    "disadvantaged",
    "advantaged",
    "privileged",
    "underserved",
    "vulnerable",
    "segregat",
    "safe",
    "unsafe",
    "crime",
    "gentrif",
)

#: Documented indicator -> parent-dimension mapping. Mirrors the composition in
#: ``geospatial/scoring/dimensions.py`` and ``geospatial/config/walkability.yaml``
#: (accessibility = time-band bands; connectivity = 5 network indicators;
#: service_diversity = active categories; network_density = local length /
#: density). Used **only** to describe qualitative family overlap between the two
#: profiles; it is never a feature and never a target.
DIMENSION_OF_INDICATOR: dict[str, str] = {
    "acc_band_5m_score": "accessibility_score",
    "acc_band_10m_score": "accessibility_score",
    "acc_band_15m_score": "accessibility_score",
    "local_real_nodes": "connectivity_score",
    "local_intersections_3plus": "connectivity_score",
    "intersection_density_per_sqkm": "connectivity_score",
    "three_way_plus_pct": "connectivity_score",
    "non_dead_end_pct": "connectivity_score",
    "local_physical_length_km": "network_density_score",
    "local_network_density_km_per_sqkm": "network_density_score",
    "active_categories_15m": "service_diversity_score",
}

#: Feature -> dimension family (dimension features map to themselves).
FEATURE_DIMENSION_FAMILY: dict[str, str] = {
    **{d: d for d in DIMENSION_FEATURES},
    **DIMENSION_OF_INDICATOR,
}

#: Explicit, human-readable explanation of the distinction math.
DISTINCTION_METHOD_NOTE: str = (
    "Each feature is compared between (a) a cluster's origins and (b) the "
    "complement (every other origin in the same area cohort). These differences "
    "are descriptive statements about measured values only; they are NOT causal. "
    "No cluster-feature difference is asserted to cause cluster membership, and "
    "no cluster membership is asserted to cause a feature value. Three kinds of "
    "quantity are reported and must not be conflated. "
    "(1) RAW DESCRIPTIVE DIFFERENCES: ``mean_difference`` and "
    "``median_difference`` are raw-scale differences against the complement, and "
    "``mean_difference_vs_area`` is the shift from the area-wide mean "
    "(descriptive context). These are always reported and are NOT comparable "
    "across features with different units. "
    "(2) DEFINED STANDARDIZED EFFECT SIZES: ``standardized_mean_difference`` is "
    "Cohen's d = (mean_cluster - mean_complement) / pooled_std, where pooled_std "
    "uses both groups' standard deviations. "
    "(3) UNDEFINED SEPARATION METRICS: ``normalized_separation_score`` = "
    "|mean_cluster - mean_complement| / (|mean_cluster - mean_complement| + "
    "pooled_std) is a bounded [0, 1], unit-free descriptive measure of "
    "separation. Cohen's d AND the separation score are both reported as "
    "``None`` (with an ``undefined_reason``) whenever a defensible pooled spread "
    "cannot be formed: a group with fewer than two non-missing observations, or a "
    "pooled standard deviation that is zero or numerically indistinguishable from "
    "zero. In particular a constant-but-different pair is NOT converted into an "
    "artificially maximal standardized distinction, and undefined scores never "
    "enter feature ranking as if valid. Cross-feature ranking uses only the "
    "unit-free separation score. No significance test is claimed."
)

#: Explicit statement of how the two profiles are compared.
PROFILE_COMPARISON_NOTE: str = (
    "Cluster indices are arbitrary identifier labels produced independently by "
    "each clustering run. A cluster named '0' in the dimension profile is NOT the "
    "same group as a cluster named '0' in the indicator profile, and cluster "
    "counts need not match. No cluster-id matching is performed; the two profiles "
    "are compared only through the qualitative family of the features that "
    "distinguish their clusters."
)

#: Explicit statement about the geographic section.
GEOGRAPHIC_CONTEXT_NOTE: str = (
    "Geographic summaries (EPSG:32636) are SUPPORTING CONTEXT only. Coordinates "
    "are never explanatory features and are never used to distinguish clusters. "
    "No neighbourhood names are inferred and no neighbourhood-level claim is made "
    "from geographic position alone. Observed spatial separation does not imply "
    "that origins are independent observations."
)

#: Safeguards carried verbatim into every Phase 8.6 machine-readable output.
EXPLAINABILITY_SAFEGUARDS: tuple[str, ...] = (
    "Unsupervised clustering explainability only — no causal claim is made.",
    "This is not supervised feature importance: there is no target and no model "
    "to attribute.",
    "walkability_score is never a feature, a target, an explanatory variable or "
    "an importance source.",
    "Cluster profiles are descriptive of measured/covered data, not proof of "
    "real-world conditions.",
    "The Phase 8.4 clustering is an exploratory grouping, not ground truth.",
    "The Phase 8.5 stability metrics describe internal consistency, not "
    "scientific validity.",
    "Coordinates are never explanatory features; geography is supporting context "
    "only.",
    "Missing values are excluded from statistics and reported, never imputed.",
    "Profiles (dimension / indicator) and study areas are kept strictly separate.",
)

#: Column name used to mark the area-wide baseline rows in profile tables.
AREA_WIDE_SCOPE: str = "area_wide"
CLUSTER_SCOPE: str = "cluster"


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class ExplainabilityError(ValueError):
    """Base class for Phase 8.6 explainability failures."""


class MissingExplainabilityArtifactError(ExplainabilityError):
    """Raised when a required read-only Phase 8.4 / 8.5 input is absent."""


class ClusterInputValidationError(ExplainabilityError):
    """Raised when the raw Phase 8.4 cluster membership fails strict validation.

    Phase 8.6 refuses to accept corrupted Phase 8.4 cluster membership (null or
    duplicate ``origin_id`` values, conflicting labels, invalid cluster labels,
    or a recorded cluster count / feature profile that disagrees with the raw
    artifacts). The message always names the exact artifact and the failed check.
    """


class OriginAlignmentError(ExplainabilityError):
    """Raised when cluster membership cannot be aligned one-to-one to features."""


class InvalidExplainabilityFeatureError(ExplainabilityError):
    """Raised when a forbidden column is proposed as an explanatory feature."""


class NonNeutralLabelError(ExplainabilityError):
    """Raised when an interpretation label contains a banned value judgement."""


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ExplainabilityConfig:
    """Documented, reproducible Phase 8.6 thresholds and settings.

    All thresholds are explicit and applied uniformly. They are *not* tuned to
    force a conclusion; the observed distribution of separation scores is always
    reported alongside the classification so the reader can judge the thresholds.
    """

    # --- §4.2 / §4.3 separation thresholds (unit-free separation score) ------
    #: Separation score at or above which a feature is called distinguishing.
    distinguishing_separation_threshold: float = 0.50
    #: Separation score at or above which a feature is called moderate.
    moderate_separation_threshold: float = 0.15
    #: Minimum cluster size for a descriptive interpretation to be attempted.
    min_cluster_size_for_interpretation: int = 5
    #: Maximum number of distinguishing features quoted per cluster summary.
    top_k_features: int = 3
    #: Absolute raw-difference below which the direction is reported as similar.
    direction_epsilon: float = 0.0

    # --- §4.5 stability-aware confidence rule (rule-based, not a score) ------
    #: Mean held-out-vs-reference ARI (per gap) required for "supported".
    stability_stable_ari_threshold: float = 0.60
    #: Mean held-out-vs-reference ARI (per gap) required for "partially supported".
    stability_partial_ari_threshold: float = 0.40
    #: Minimum per-gap retained training fraction required for "supported".
    stability_min_retention_fraction: float = 0.50
    #: Minimum feasible folds (per gap) required to consider a gap at all.
    stability_min_feasible_folds: int = 1

    #: Spatial-gap sensitivity configurations to integrate from Phase 8.5.
    gaps_m: tuple[int, ...] = DEFAULT_GAPS_M

    def as_dict(self) -> dict[str, Any]:
        """Return the settings as a plain, JSON-safe mapping."""
        return {
            "distinguishing_separation_threshold": float(
                self.distinguishing_separation_threshold
            ),
            "moderate_separation_threshold": float(self.moderate_separation_threshold),
            "min_cluster_size_for_interpretation": int(
                self.min_cluster_size_for_interpretation
            ),
            "top_k_features": int(self.top_k_features),
            "direction_epsilon": float(self.direction_epsilon),
            "stability_stable_ari_threshold": float(self.stability_stable_ari_threshold),
            "stability_partial_ari_threshold": float(self.stability_partial_ari_threshold),
            "stability_min_retention_fraction": float(
                self.stability_min_retention_fraction
            ),
            "stability_min_feasible_folds": int(self.stability_min_feasible_folds),
            "gaps_m": [int(g) for g in self.gaps_m],
        }


DEFAULT_CONFIG = ExplainabilityConfig()

#: Documented textual rule for the stability-aware confidence classification.
STABILITY_CONFIDENCE_RULE: str = (
    "Rule (no combined numeric confidence score is fabricated): "
    "(1) 'insufficient_evidence' when the Phase 8.5 stability summary is absent, "
    "no gap recorded a scorable feasible fold, or no gap reachable at all; "
    "(2) 'supported_across_folds' only when every configured gap has at least "
    "one feasible fold with zero infeasible folds anywhere, every configured gap "
    "reports a mean held-out ARI / NMI and a retained-training fraction, the "
    "minimum per-gap mean held-out ARI is >= stability_stable_ari_threshold, the "
    "minimum per-gap retained training fraction is >= "
    "stability_min_retention_fraction, AND the validation metadata, gap-comparison "
    "and pairwise training-agreement artifacts are all present; "
    "(3) 'partially_supported' when the minimum per-gap mean held-out ARI is >= "
    "stability_partial_ari_threshold but the 'supported' conditions are not all "
    "met; "
    "(4) 'limited_evidence' otherwise. Missing evidence never counts as zero or as "
    "success, and infeasible folds are always reported explicitly."
)

#: Minimum evidence required for each stability confidence category. Documented
#: so a reader can see exactly which components gate the strongest categories.
STABILITY_CONFIDENCE_EVIDENCE: str = (
    "Minimum evidence per confidence category (rule-based, never a fabricated "
    "numeric score). 'supported_across_folds' requires ALL of: the Phase 8.5 "
    "stability summary present; the validation-metadata artifact present; the "
    "gap-comparison artifact present; every configured gap available with at "
    "least stability_min_feasible_folds feasible folds and zero infeasible folds "
    "anywhere; a mean held-out ARI and NMI reported for every configured gap; a "
    "retained-training fraction reported for every configured gap; the minimum "
    "per-gap mean held-out ARI >= stability_stable_ari_threshold; and the minimum "
    "per-gap retained training fraction >= stability_min_retention_fraction; and "
    "pairwise training-agreement evidence present for every configured gap. "
    "'partially_supported' requires the stability summary present plus a minimum "
    "per-gap mean held-out ARI >= stability_partial_ari_threshold (the other "
    "'supported' conditions need not hold). 'limited_evidence' applies when the "
    "stability summary is present and at least one gap is scorable but the "
    "partial ARI threshold is not reached. 'insufficient_evidence' applies when "
    "the stability summary is absent or no gap recorded a scorable feasible fold. "
    "A missing component (retention, ARI, NMI, agreement, feasible-fold count, "
    "validation metadata or gap comparison) is never treated as zero, as a pass, "
    "or as success."
)


# ---------------------------------------------------------------------------
# Small numeric helpers
# ---------------------------------------------------------------------------
def _round(value: Any, digits: int = 6) -> float | None:
    """Return a rounded JSON-safe float (None / non-finite -> ``None``)."""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    return round(f, digits)


def _software_versions() -> dict[str, str]:
    versions: dict[str, str] = {
        "python": platform.python_version(),
        "platform": platform.platform(),
    }
    for name in ("pandas", "numpy", "scikit-learn"):
        try:
            module = __import__(name.replace("-", "_"))
            versions[name] = getattr(module, "__version__", "unknown")
        except Exception:  # pragma: no cover - defensive
            versions[name] = "unavailable"
    return versions


def _generated_at() -> str:
    return datetime.now(timezone.utc).isoformat()


#: Below this magnitude a pooled within-group standard deviation is treated as
#: numerically indistinguishable from zero. Standardizing a mean difference by a
#: zero (or near-zero) spread is not mathematically defensible, so the effect size
#: and separation score are reported as undefined instead of maximally separated.
_POOLED_STD_EPSILON: float = 1e-12


def _pooled_std(
    n_a: int, std_a: float | None, n_b: int, std_b: float | None
) -> float | None:
    """Pooled within-group standard deviation, or ``None`` when undefined."""
    if n_a < 2 or n_b < 2 or std_a is None or std_b is None:
        return None
    denominator = n_a + n_b - 2
    if denominator <= 0:
        return None
    variance = ((n_a - 1) * float(std_a) ** 2 + (n_b - 1) * float(std_b) ** 2) / denominator
    if variance < 0 or not math.isfinite(variance):
        return None
    return math.sqrt(variance)


def _cohens_d(mean_a: float | None, mean_b: float | None, pooled: float | None) -> float | None:
    """Standardized mean difference (Cohen's d); ``None`` when undefined.

    Cohen's d is **undefined** (``None``) whenever either mean is missing or the
    pooled standard deviation is missing, non-positive or numerically
    indistinguishable from zero: dividing by a zero/near-zero spread is not a
    defensible standardization.
    """
    if mean_a is None or mean_b is None or pooled is None:
        return None
    pooled_value = float(pooled)
    if pooled_value <= _POOLED_STD_EPSILON or not math.isfinite(pooled_value):
        return None
    return (float(mean_a) - float(mean_b)) / pooled_value


def _normalized_separation_score(
    mean_a: float | None, mean_b: float | None, pooled: float | None
) -> float | None:
    """Bounded, unit-free separation score in [0, 1], or ``None`` if undefined.

    ``score = |mean_a - mean_b| / (|mean_a - mean_b| + pooled_std)``. It is
    ``0.0`` when the group means coincide on a defensibly positive pooled spread,
    and approaches ``1.0`` when the means are far apart relative to that spread.

    The score is **undefined** (``None``) — never coerced to ``1.0`` — whenever a
    defensible pooled spread cannot be formed:

    - either mean is missing (e.g. an empty group), or
    - the pooled standard deviation is missing (fewer than two observations in a
      group, or a non-finite variance), or
    - the pooled standard deviation is zero or numerically indistinguishable from
      zero (constant groups), regardless of whether the two constant values
      happen to differ.

    A constant-but-different pair therefore receives an *undefined* standardized
    distinction rather than an artificially maximal one.
    """
    if mean_a is None or mean_b is None or pooled is None:
        return None
    pooled_value = float(pooled)
    if not math.isfinite(pooled_value) or pooled_value <= _POOLED_STD_EPSILON:
        return None
    diff = abs(float(mean_a) - float(mean_b))
    denominator = diff + pooled_value
    if denominator <= 0.0:
        return 0.0
    return diff / denominator


def _direction(value: float | None, epsilon: float) -> str:
    """Return ``higher`` / ``lower`` / ``similar`` for a signed difference."""
    if value is None:
        return "similar"
    if float(value) > float(epsilon):
        return "higher"
    if float(value) < -float(epsilon):
        return "lower"
    return "similar"


# ---------------------------------------------------------------------------
# Guards
# ---------------------------------------------------------------------------
def assert_explainable_features(feature_names: Sequence[str], profile: str) -> None:
    """Reject any feature that is forbidden or outside the requested profile.

    Enforced *before* any statistics are computed. Catches the composite target
    (``walkability_score``), its classifications, identifiers/coordinates,
    provenance columns, equity flags, the metric coordinate columns and the
    spatial block/fold design columns.
    """
    if profile not in PROFILE_FEATURES:
        raise ExplainabilityError(
            f"Unknown profile '{profile}'; expected one of {list(PROFILE_FEATURES)}."
        )
    forbidden = sorted(set(feature_names) & EXPLAINABILITY_FORBIDDEN_FEATURES)
    if forbidden:
        raise InvalidExplainabilityFeatureError(
            f"Profile '{profile}' contains forbidden/non-explanatory column(s): "
            f"{forbidden}. The composite target, identifiers, coordinates, equity "
            "flags and spatial design columns may never be explanatory features."
        )
    allowed = set(PROFILE_FEATURES[profile])
    unknown = sorted(set(feature_names) - allowed)
    if unknown:
        raise InvalidExplainabilityFeatureError(
            f"Profile '{profile}' contains feature(s) that do not belong to it: "
            f"{unknown}. Expected a subset of {list(PROFILE_FEATURES[profile])}."
        )
    # Defensive second check against the Phase 8.1 forbidden set.
    assert_no_forbidden_columns(list(feature_names), profile)


def assert_neutral_label(text: str) -> None:
    """Raise if an auto-generated interpretation label encodes a value judgement."""
    lowered = str(text).lower()
    offending = [token for token in BANNED_INTERPRETATION_TOKENS if token in lowered]
    if offending:
        raise NonNeutralLabelError(
            f"Interpretation label {text!r} contains banned value-judgement token(s) "
            f"{offending}; Phase 8.6 uses neutral, feature-derived wording only."
        )


def assert_origin_alignment(
    raw: pd.DataFrame, labels: Mapping[str, int], table_name: str
) -> dict[str, Any]:
    """Verify cluster membership aligns one-to-one to the feature rows by id.

    Alignment is always performed on ``origin_id`` — never on row position. The
    feature table must have unique, non-null ``origin_id`` values and every
    clustered origin id must exist in the feature table. Origins present in the
    feature table but absent from the clustering are *reported* (they were not
    clustered) rather than being silently dropped.
    """
    validate_required_columns(raw, [ORIGIN_ID], table_name)
    assert_unique_origin_ids(raw, table_name)
    raw_ids = {str(v) for v in raw[ORIGIN_ID].tolist()}
    label_ids = {str(k) for k in labels}
    unmatched = sorted(label_ids - raw_ids)
    if unmatched:
        raise OriginAlignmentError(
            f"{len(unmatched)} clustered origin id(s) are absent from the feature "
            f"table '{table_name}'; refusing to align by row position. Examples: "
            f"{unmatched[:5]}."
        )
    unclustered = sorted(raw_ids - label_ids)
    return {
        "n_feature_rows": int(len(raw)),
        "n_unique_feature_origins": int(len(raw_ids)),
        "n_labelled_origins": int(len(label_ids)),
        "n_unclustered_origins": int(len(unclustered)),
        "unclustered_origin_ids_sample": unclustered[:20],
        "alignment_key": ORIGIN_ID,
        "aligned_by_row_position": False,
    }


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------
def resolve_phase8_6_output_dir(root: Path | None = None) -> Path:
    """Return the dedicated Phase 8.6 output directory (no I/O)."""
    from geospatial.config.loader import get_project_root

    return (root or get_project_root()) / "data" / "processed" / "ml" / OUTPUT_SUBDIR


def _profile_stem(area_id: str, profile: str) -> str:
    return f"{area_id}_{PROFILE_LABELS[profile]}"


def resolve_stability_dir(area_id: str, profile: str, root: Path | None = None) -> Path:
    """Return the Phase 8.5 (area, profile) directory holding stability artifacts."""
    return resolve_phase8_5_output_dir(root) / area_id / PROFILE_LABELS[profile]


def resolve_stability_summary_path(
    area_id: str, profile: str, root: Path | None = None
) -> Path:
    """Return the Phase 8.5 ``*_stability_summary.json`` path for (area, profile)."""
    stem = _profile_stem(area_id, profile)
    return resolve_stability_dir(area_id, profile, root) / f"{stem}_stability_summary.json"


def resolve_stability_metadata_path(
    area_id: str, profile: str, root: Path | None = None
) -> Path:
    """Return the Phase 8.5 ``*_validation_metadata.json`` path for (area, profile)."""
    stem = _profile_stem(area_id, profile)
    return resolve_stability_dir(area_id, profile, root) / f"{stem}_validation_metadata.json"


def resolve_gap_comparison_path(
    area_id: str, profile: str, root: Path | None = None
) -> Path:
    """Return the Phase 8.5 ``*_gap_comparison.csv`` path for (area, profile)."""
    stem = _profile_stem(area_id, profile)
    return resolve_stability_dir(area_id, profile, root) / f"{stem}_gap_comparison.csv"


def resolve_reference_clusters_path(
    area_id: str, profile: str, root: Path | None = None
) -> Path:
    """Return the Phase 8.4 ``*_clusters.csv`` path for (area, profile)."""
    stem = _profile_stem(area_id, profile)
    return resolve_reference_clustering_dir(area_id, profile, root) / f"{stem}_clusters.csv"


# ---------------------------------------------------------------------------
# Strict Phase 8.6-specific validation of the Phase 8.4 cluster inputs
# ---------------------------------------------------------------------------
def validate_and_load_reference_clustering(
    area_id: str,
    profile: str,
    root: Path | None = None,
) -> tuple[ReferenceClustering, dict[str, Any]]:
    """Load the Phase 8.4 baseline clustering with strict, Phase 8.6-specific checks.

    The shared Phase 8.5 loader builds the origin -> cluster mapping from the raw
    ``*_clusters.csv`` with a plain dictionary comprehension, which silently
    collapses duplicate ``origin_id`` rows and accepts null ids. Phase 8.6 refuses
    to accept corrupted cluster membership, so this Phase 8.6-specific layer
    inspects the raw artifact *before* converting it into a mapping and validates:

    - the ``origin_id`` / ``cluster_label`` columns exist;
    - no null / empty ``origin_id`` value (identified, never dropped);
    - no duplicate ``origin_id`` value, including duplicates whose recorded
      cluster labels conflict (identified, never collapsed);
    - every ``cluster_label`` is present and an integer (the noise label allowed);
    - the recorded recommended cluster count matches the observed number of
      non-noise cluster labels;
    - the recorded ``feature_names`` are a subset of the Phase 8.1 per-profile
      allowlist and agree between the Phase 8.4 selection and preprocessing
      artifacts, and the recorded profile matches the requested profile.

    Any failure raises :class:`ClusterInputValidationError` (or
    :class:`MissingExplainabilityArtifactError` when an artifact is absent) naming
    the exact artifact and the failed check. No record is silently dropped or
    collapsed. Returns ``(reference, validation_report)``.
    """
    assert_allowed_area(area_id)
    if profile not in PROFILE_FEATURES:
        raise ClusterInputValidationError(
            f"Unknown profile '{profile}'; expected one of {list(PROFILE_FEATURES)}."
        )

    stem = _profile_stem(area_id, profile)
    profile_dir = resolve_reference_clustering_dir(area_id, profile, root)
    clusters_path = profile_dir / f"{stem}_clusters.csv"
    selection_path = profile_dir / f"{stem}_selection.json"
    preprocessing_path = profile_dir / f"{stem}_preprocessing.json"
    for path in (clusters_path, selection_path, preprocessing_path):
        if not path.exists():
            raise MissingExplainabilityArtifactError(
                f"Missing read-only Phase 8.4 artifact for {area_id}/{profile}: {path}"
            )

    clusters = pd.read_csv(clusters_path, dtype={ORIGIN_ID: str})
    missing_columns = sorted({ORIGIN_ID, "cluster_label"} - set(clusters.columns))
    if missing_columns:
        raise ClusterInputValidationError(
            f"Artifact '{clusters_path}' is missing required column(s) "
            f"{missing_columns}; expected '{ORIGIN_ID}' and 'cluster_label'."
        )

    id_text = clusters[ORIGIN_ID].astype("string")
    null_mask = id_text.isna() | (id_text.str.strip() == "")
    n_null = int(null_mask.sum())
    if n_null:
        raise ClusterInputValidationError(
            f"Artifact '{clusters_path}' contains {n_null} null/empty "
            f"'{ORIGIN_ID}' value(s); Phase 8.6 refuses to accept corrupted cluster "
            "membership and never drops such rows silently."
        )

    normalized_ids = id_text.str.strip()
    duplicate_mask = normalized_ids.duplicated(keep=False)
    if bool(duplicate_mask.any()):
        duplicate_ids = sorted(set(normalized_ids[duplicate_mask].tolist()))
        conflicting = [
            oid
            for oid in duplicate_ids
            if clusters.loc[normalized_ids == oid, "cluster_label"].nunique() > 1
        ]
        conflict_note = (
            f"; {len(conflicting)} of them record conflicting cluster labels"
            if conflicting
            else ""
        )
        raise ClusterInputValidationError(
            f"Artifact '{clusters_path}' contains {len(duplicate_ids)} duplicate "
            f"'{ORIGIN_ID}' value(s){conflict_note}; refusing to collapse them into a "
            f"single origin -> cluster mapping. Examples: {duplicate_ids[:5]}."
        )

    label_series = clusters["cluster_label"]
    n_missing_labels = int(label_series.isna().sum())
    if n_missing_labels:
        raise ClusterInputValidationError(
            f"Artifact '{clusters_path}' contains {n_missing_labels} missing "
            "'cluster_label' value(s); every clustered origin must record a label."
        )
    raw_labels = label_series.tolist()
    try:
        label_ints = [int(value) for value in raw_labels]
    except (TypeError, ValueError) as exc:
        raise ClusterInputValidationError(
            f"Artifact '{clusters_path}' contains a non-integer 'cluster_label' "
            f"value: {exc}."
        ) from exc
    if any(float(value) != float(int(value)) for value in raw_labels):
        raise ClusterInputValidationError(
            f"Artifact '{clusters_path}' contains a non-integer (fractional) "
            "'cluster_label' value; cluster labels must be integers."
        )

    labels = {
        str(oid): int(label)
        for oid, label in zip(normalized_ids.tolist(), label_ints)
    }

    selection = json.loads(selection_path.read_text(encoding="utf-8"))
    preprocessing = json.loads(preprocessing_path.read_text(encoding="utf-8"))

    recorded_features = tuple(
        selection.get("feature_names") or preprocessing.get("feature_names") or ()
    )
    if not recorded_features:
        raise ClusterInputValidationError(
            f"Phase 8.4 artifacts for {area_id}/{profile} record no feature names "
            f"('{selection_path.name}' / '{preprocessing_path.name}' respectively)."
        )
    allowlist = set(PROFILE_FEATURES[profile])
    unknown = sorted(set(recorded_features) - allowlist)
    if unknown:
        raise ClusterInputValidationError(
            f"Artifact '{selection_path.name}' records feature(s) {unknown} that are "
            f"not part of the Phase 8.1 allowlist for profile '{profile}' "
            f"{sorted(allowlist)}."
        )
    recorded_profile = preprocessing.get("profile")
    if recorded_profile is not None and str(recorded_profile) != str(profile):
        raise ClusterInputValidationError(
            f"Artifact '{preprocessing_path.name}' records profile "
            f"'{recorded_profile}' but Phase 8.6 requested '{profile}'."
        )
    preprocessing_features = tuple(preprocessing.get("feature_names") or ())
    if preprocessing_features and set(preprocessing_features) != set(recorded_features):
        raise ClusterInputValidationError(
            f"Artifact '{preprocessing_path.name}' feature names do not match the "
            f"feature names recorded in '{selection_path.name}'."
        )

    recommendation = selection.get("recommended_configuration")
    algorithm = recommendation.get("algorithm") if recommendation else None
    recorded_counts = []
    if recommendation:
        for key in ("n_clusters_param", "n_clusters"):
            if recommendation.get(key) is not None:
                recorded_counts.append((key, int(recommendation[key])))
    feasible = bool(recommendation is not None and recommendation.get("valid", True))

    observed_non_noise = sorted({v for v in labels.values() if v != NOISE_LABEL})
    for key, recorded in recorded_counts:
        if recorded != len(observed_non_noise):
            raise ClusterInputValidationError(
                f"Artifact '{selection_path.name}' records recommended '{key}' = "
                f"{recorded}, but the clusters file records "
                f"{len(observed_non_noise)} non-noise cluster label(s) "
                f"{observed_non_noise}."
            )

    reference = ReferenceClustering(
        area_id=area_id,
        profile=profile,
        profile_label=PROFILE_LABELS[profile],
        algorithm=algorithm,
        n_clusters=recorded_counts[0][1] if recorded_counts else None,
        feature_names=recorded_features,
        scaler_name=str(preprocessing.get("scaler", "standard")),
        labels=labels,
        n_origins=int(len(labels)),
        feasible=feasible,
        source_paths={
            "clusters": str(clusters_path),
            "selection": str(selection_path),
            "preprocessing": str(preprocessing_path),
        },
    )
    validation_report = {
        "clusters_path": str(clusters_path),
        "selection_path": str(selection_path),
        "preprocessing_path": str(preprocessing_path),
        "n_rows": int(len(clusters)),
        "n_unique_origins": int(len(labels)),
        "n_null_origin_ids": 0,
        "n_duplicate_origin_ids": 0,
        "observed_non_noise_cluster_labels": observed_non_noise,
        "recorded_cluster_counts": {key: value for key, value in recorded_counts},
        "validated_feature_names": list(recorded_features),
        "validated_profile": profile,
        "checks": [
            "no_null_origin_ids",
            "no_duplicate_origin_ids",
            "cluster_labels_present_and_integer",
            "recorded_cluster_count_matches_observed",
            "feature_names_within_phase8_1_allowlist",
            "preprocessing_profile_matches_request",
        ],
    }
    return reference, validation_report


# ---------------------------------------------------------------------------
# Phase 8.5 stability evidence loading (supporting, never required silently)
# ---------------------------------------------------------------------------
def load_stability_evidence(
    area_id: str,
    profile: str,
    root: Path | None = None,
    config: ExplainabilityConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Load the Phase 8.5 stability artifacts for one (area, profile).

    Missing artifacts are **reported**, not raised and not hidden: the returned
    mapping records which files were absent so the stability-aware interpretation
    can downgrade to ``insufficient_evidence`` honestly.
    """
    assert_allowed_area(area_id)
    if profile not in PROFILE_FEATURES:
        raise ExplainabilityError(
            f"Unknown profile '{profile}'; expected one of {list(PROFILE_FEATURES)}."
        )

    summary_path = resolve_stability_summary_path(area_id, profile, root)
    metadata_path = resolve_stability_metadata_path(area_id, profile, root)
    gap_path = resolve_gap_comparison_path(area_id, profile, root)

    missing: list[str] = []
    evidence: dict[str, Any] = {
        "study_area_id": area_id,
        "profile": profile,
        "profile_label": PROFILE_LABELS[profile],
        "stability_summary_path": str(summary_path),
        "stability_summary_present": False,
        "validation_metadata_path": str(metadata_path),
        "validation_metadata_present": False,
        "gap_comparison_path": str(gap_path),
        "gap_comparison_present": False,
        "reference": None,
        "gap_summaries": {},
        "pairwise_training_agreement": {},
        "limitations": [],
        "coverage": None,
        "caveats": {
            "area": VALIDATION_CAVEATS.get(area_id, []),
            "global": VALIDATION_CAVEATS["global"],
        },
        "gap_interpretation": GAP_INTERPRETATION_NOTE,
        "missing_artifacts": missing,
    }

    if summary_path.exists():
        payload = json.loads(summary_path.read_text(encoding="utf-8"))
        evidence["stability_summary_present"] = True
        evidence["reference"] = payload.get("reference")
        evidence["gap_summaries"] = payload.get("gap_summaries", {}) or {}
        evidence["pairwise_training_agreement"] = (
            payload.get("pairwise_training_agreement", {}) or {}
        )
        evidence["limitations"] = list(payload.get("limitations", []) or [])
        if payload.get("caveats"):
            evidence["caveats"] = payload["caveats"]
    else:
        missing.append(str(summary_path))

    if metadata_path.exists():
        meta = json.loads(metadata_path.read_text(encoding="utf-8"))
        evidence["validation_metadata_present"] = True
        evidence["coverage"] = meta.get("coverage")
    else:
        missing.append(str(metadata_path))

    if gap_path.exists():
        evidence["gap_comparison_present"] = True
    else:
        missing.append(str(gap_path))

    return evidence


# ---------------------------------------------------------------------------
# §4.1 Cluster feature profiles (raw values, cluster-level and area-wide)
# ---------------------------------------------------------------------------
def build_area_wide_profile(
    raw: pd.DataFrame,
    labels: Mapping[str, int],
    feature_names: tuple[str, ...],
    *,
    eligible_count: int,
) -> pd.DataFrame:
    """Area-wide (whole-cohort) descriptive statistics — the comparison baseline.

    One row per feature. Values are the **original, unscaled** feature values.
    Missing values are excluded from statistics and reported as ``missing_count``.
    This row describes *all* clustered origins in the area cohort; it is not a
    cluster and carries no cluster interpretation.
    """
    frame = raw.copy()
    frame["_label"] = frame[ORIGIN_ID].astype(str).map(labels)
    frame = frame.dropna(subset=["_label"])
    denominator = int(eligible_count) if eligible_count else int(len(frame))

    rows: list[dict[str, Any]] = []
    for feature in feature_names:
        stats = compute_feature_statistics(frame[feature])
        rows.append(
            {
                "scope": AREA_WIDE_SCOPE,
                "feature": feature,
                "n_origins": int(len(frame)),
                "pct_of_eligible": _round(100.0 * len(frame) / denominator)
                if denominator
                else None,
                "mean": _round(stats.get("mean")),
                "median": _round(stats.get("median")),
                "std": _round(stats.get("std")),
                "iqr": _round(stats.get("iqr")),
                "min": _round(stats.get("min")),
                "max": _round(stats.get("max")),
                "missing_count": int(stats.get("missing_count", 0)),
            }
        )
    return pd.DataFrame(rows)


def build_cluster_feature_profile(
    raw: pd.DataFrame,
    labels: Mapping[str, int],
    feature_names: tuple[str, ...],
    *,
    eligible_count: int,
) -> pd.DataFrame:
    """Cluster-level feature profiles (raw values), one row per (cluster, feature).

    Reuses the Phase 8.5 :func:`build_cluster_profiles` so the Phase 8.6 profile
    is byte-for-byte the same descriptive convention (count, share of the eligible
    cohort, mean, median, std, IQR, min, max, missing count). A ``scope`` column is
    added to make the cluster-level table self-describing.
    """
    frame = build_cluster_profiles(
        raw, labels, feature_names, eligible_count=eligible_count
    )
    if frame.empty:
        frame = frame.assign(scope=pd.Series(dtype="object"))
    else:
        frame.insert(0, "scope", CLUSTER_SCOPE)
    return frame


# ---------------------------------------------------------------------------
# §4.2 Cluster distinguishing features
# ---------------------------------------------------------------------------
def build_distinction_metrics(
    raw: pd.DataFrame,
    labels: Mapping[str, int],
    feature_names: tuple[str, ...],
    *,
    config: ExplainabilityConfig = DEFAULT_CONFIG,
) -> pd.DataFrame:
    """Compute per (cluster, feature) descriptive distinction metrics.

    For every non-noise and noise group the feature is compared against the
    **complement** (all other clustered origins in the same area cohort). The
    documented math is in :data:`DISTINCTION_METHOD_NOTE`:

    - ``mean_difference`` / ``median_difference`` — raw-scale difference vs the
      complement.
    - ``mean_difference_vs_area`` — shift from the area-wide mean (context only;
      the cluster is part of the area-wide mean, so this is not an independent
      group contrast).
    - ``standardized_mean_difference`` — Cohen's d vs the complement using the
      pooled within-group standard deviation.
    - ``normalized_separation_score`` — bounded [0, 1] unit-free separation.

    Edge cases are handled explicitly rather than fabricated. The raw descriptive
    differences (``mean_difference`` / ``median_difference`` /
    ``mean_difference_vs_area``) are always preserved for transparency; the
    *standardized* quantities (``standardized_mean_difference`` Cohen's d and
    ``normalized_separation_score``) are reported **undefined** (``None``) with a
    machine-readable ``undefined_reason`` whenever a defensible pooled spread
    cannot be formed — a group with fewer than two observations, or a pooled
    standard deviation that is zero or numerically indistinguishable from zero
    (including the constant-but-different case). An undefined standardized
    difference is never coerced to ``0.0`` or ``1.0`` and never enters feature
    ranking as if it were a valid score. Missing feature values are excluded and
    counted. Noise groups are computed but flagged with ``is_noise``.
    """
    frame = raw[[ORIGIN_ID, *feature_names]].copy()
    frame["_label"] = frame[ORIGIN_ID].astype(str).map(labels)
    labelled = frame.loc[~frame["_label"].isna()].copy()
    labelled["_label"] = labelled["_label"].astype(int)

    # Iterate over *unique* cluster labels only. Building the list from every
    # origin label would emit each cluster's rows once per member origin, which
    # duplicated every (cluster_label, feature) record.
    group_labels = sorted({int(v) for v in labels.values()})
    rows: list[dict[str, Any]] = []
    for feature in feature_names:
        area_stats = compute_feature_statistics(labelled[feature])
        area_mean = area_stats.get("mean")
        area_median = area_stats.get("median")
        area_std = area_stats.get("std")
        for label in group_labels:
            cluster_series = labelled.loc[labelled["_label"] == label, feature]
            complement_series = labelled.loc[labelled["_label"] != label, feature]
            c_stats = compute_feature_statistics(cluster_series)
            k_stats = compute_feature_statistics(complement_series)

            n_c = int(c_stats.get("sample_count", 0))
            n_k = int(k_stats.get("sample_count", 0))
            mean_c = c_stats.get("mean")
            mean_k = k_stats.get("mean")
            pooled = _pooled_std(
                n_c, c_stats.get("std"), n_k, k_stats.get("std")
            )
            cohens_d = _cohens_d(mean_c, mean_k, pooled)
            separation = _normalized_separation_score(mean_c, mean_k, pooled)

            mean_difference = (
                _round(float(mean_c) - float(mean_k))
                if mean_c is not None and mean_k is not None
                else None
            )
            median_difference = (
                _round(float(c_stats.get("median")) - float(k_stats.get("median")))
                if c_stats.get("median") is not None and k_stats.get("median") is not None
                else None
            )
            mean_difference_vs_area = (
                _round(float(mean_c) - float(area_mean))
                if mean_c is not None and area_mean is not None
                else None
            )

            undefined_reason = None
            if separation is None:
                if n_c < 2 or n_k < 2:
                    undefined_reason = (
                        "a group has fewer than two non-missing observations; the "
                        "standardized effect size and separation score are undefined"
                    )
                elif pooled is None:
                    undefined_reason = (
                        "pooled standard deviation is undefined (non-finite or "
                        "insufficient within-group variance); the standardized "
                        "effect size and separation score are undefined"
                    )
                elif float(pooled) <= _POOLED_STD_EPSILON:
                    undefined_reason = (
                        "pooled standard deviation is zero (or numerically "
                        "indistinguishable from zero); the standardized effect size "
                        "and separation score are undefined and no maximal "
                        "separation is asserted, even if the raw means differ"
                    )
                else:
                    undefined_reason = "separation score is undefined"

            rows.append(
                {
                    "cluster_label": int(label),
                    "is_noise": int(label) == NOISE_LABEL,
                    "feature": feature,
                    "cluster_n": n_c,
                    "cluster_missing_count": int(c_stats.get("missing_count", 0)),
                    "cluster_mean": _round(mean_c),
                    "cluster_median": _round(c_stats.get("median")),
                    "cluster_std": _round(c_stats.get("std")),
                    "complement_n": n_k,
                    "complement_mean": _round(mean_k),
                    "complement_median": _round(k_stats.get("median")),
                    "complement_std": _round(k_stats.get("std")),
                    "area_mean": _round(area_mean),
                    "area_median": _round(area_median),
                    "area_std": _round(area_std),
                    "mean_difference": mean_difference,
                    "median_difference": median_difference,
                    "mean_difference_vs_area": mean_difference_vs_area,
                    "pooled_std": _round(pooled),
                    "standardized_mean_difference": _round(cohens_d),
                    "normalized_separation_score": _round(separation),
                    "within_area_std": _round(area_std),
                    "effect_size_method": "cohens_d_vs_complement",
                    "separation_method": "abs_mean_diff_over_abs_mean_diff_plus_pooled_std",
                    "undefined_reason": undefined_reason,
                    "direction": _direction(mean_difference_vs_area, config.direction_epsilon),
                }
            )
    return pd.DataFrame(rows)


def rank_distinguishing_features(
    metrics: pd.DataFrame,
    *,
    config: ExplainabilityConfig = DEFAULT_CONFIG,
) -> pd.DataFrame:
    """Rank features within each **non-noise** cluster by separation strength.

    Ranking uses only the unit-free ``normalized_separation_score`` (so features
    with different units are never compared on their raw scale); ties fall back to
    |Cohen's d| then to the feature name, making the order deterministic. Noise
    groups are excluded from ranking (a noise group is not an interpretable
    cluster) and are not emitted here.
    """
    if metrics.empty:
        return metrics.assign(rank=pd.Series(dtype="int64"), rank_tied=False)
    frame = metrics.loc[~metrics["is_noise"]].copy()
    if frame.empty:
        return frame.assign(rank=pd.Series(dtype="int64"), rank_tied=False)

    frame["_sep"] = frame["normalized_separation_score"].astype("float64")
    frame["_abs_d"] = frame["standardized_mean_difference"].abs().astype("float64")
    frame["_sep_sort"] = frame["_sep"].fillna(-1.0)
    frame["_abs_d_sort"] = frame["_abs_d"].fillna(-1.0)
    frame = frame.sort_values(
        ["cluster_label", "_sep_sort", "_abs_d_sort", "feature"],
        ascending=[True, False, False, True],
        kind="mergesort",
    ).reset_index(drop=True)

    ranks: list[int] = []
    tied: list[bool] = []
    for cluster_label, group in frame.groupby("cluster_label", sort=False):
        scores = group["normalized_separation_score"].tolist()
        rank = 0
        previous: float | None = None
        for idx, score in enumerate(scores):
            if score is None or pd.isna(score):
                # Undefined separation (None or pandas NaN) cannot be ranked;
                # keep stable order.
                ranks.append(idx + 1)
                tied.append(True)
                continue
            value = float(score)
            if previous is None or abs(value - previous) > 1e-12:
                rank = idx + 1
            ranks.append(rank)
            tied.append(rank != idx + 1)
            previous = value
    frame["rank"] = ranks
    frame["rank_tied"] = tied
    # A feature with an undefined separation score must never be treated as a
    # valid top-k distinction, even if it happens to sort first when every
    # feature in the cluster is undefined.
    frame["separation_defined"] = frame["normalized_separation_score"].notna()
    frame["is_top_k"] = (frame["rank"] <= int(config.top_k_features)) & frame[
        "separation_defined"
    ]
    return frame.drop(columns=["_sep", "_abs_d", "_sep_sort", "_abs_d_sort"])


def _magnitude_band(
    separation: float | None, config: ExplainabilityConfig
) -> str:
    """Classify a feature's separation into distinguishing / moderate / similar.

    An **undefined** separation is reported as ``uncertain`` — never as a computed
    ``area_similar`` similarity. ``None`` is the Python marker and ``NaN`` is
    pandas' internal missing-value marker once a mixed column is coerced to
    ``float64``; both mean the separation could not be defined, so both must map
    to ``uncertain``.
    """
    if separation is None or pd.isna(separation):
        return "uncertain"
    value = float(separation)
    if value >= config.distinguishing_separation_threshold:
        return "distinguishing"
    if value >= config.moderate_separation_threshold:
        return "moderate"
    return "area_similar"


# ---------------------------------------------------------------------------
# §4.3 Cluster interpretation summaries
# ---------------------------------------------------------------------------
def _feature_entry(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "feature": row["feature"],
        "direction": row["direction"],
        "normalized_separation_score": _round(row.get("normalized_separation_score")),
        "standardized_mean_difference": _round(
            row.get("standardized_mean_difference")
        ),
        "mean_difference": _round(row.get("mean_difference")),
        "mean_difference_vs_area": _round(row.get("mean_difference_vs_area")),
        "cluster_mean": _round(row.get("cluster_mean")),
        "complement_mean": _round(row.get("complement_mean")),
    }


def _compose_neutral_label(
    distinguishing: list[dict[str, Any]],
    moderate: list[dict[str, Any]],
    reliability: str,
    config: ExplainabilityConfig,
) -> str:
    """Build a neutral, feature-derived profile label (no value judgements).

    The ``Distinguishing profile`` prefix is used **only** when the cluster's
    reliability is ``reliable_descriptive`` — i.e. at least one feature actually
    meets the configured distinguishing threshold **and** the cluster passed the
    reliability checks upstream (a sufficient number of origins). When only
    moderate-separation features are present the neutral ``Moderate profile
    differences`` prefix is used instead, so a moderate cluster is never
    described as distinguishing. A ``data_limited`` cluster (too few origins to
    trust a separation, even a large raw one) uses the neutral ``Data-limited
    profile`` prefix and never the distinguishing wording. When nothing reliable
    exists the neutral ``No clear distinguishing feature profile`` wording is
    returned.
    """
    if reliability == "reliable_descriptive" and distinguishing:
        chosen = distinguishing[: max(1, int(config.top_k_features))]
        prefix = "Distinguishing profile: "
    elif moderate:
        chosen = moderate[: max(1, int(config.top_k_features))]
        prefix = "Moderate profile differences: "
    elif distinguishing:
        # A feature clears the distinguishing threshold, but the cluster's
        # reliability is insufficient (data-limited): report it neutrally rather
        # than as a "Distinguishing profile".
        chosen = distinguishing[: max(1, int(config.top_k_features))]
        prefix = "Data-limited profile: "
    else:
        return "No clear distinguishing feature profile"
    parts = [f"{entry['direction']} {entry['feature']}" for entry in chosen]
    label = prefix + ", ".join(parts)
    assert_neutral_label(label)
    return label


def build_cluster_interpretation_summaries(
    metrics: pd.DataFrame,
    *,
    cluster_sizes: pd.DataFrame | None = None,
    config: ExplainabilityConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Summarise each cluster from the actual computed distinction statistics.

    Per cluster the summary reports the distinguishing (strongest separation),
    moderate, high / low (direction of the strongest separations), area-similar and
    uncertain features, together with a neutral feature-derived profile label and a
    descriptive reliability flag derived purely from the feature statistics.

    Thresholds come from :class:`ExplainabilityConfig` and are reported alongside
    the observed separation-score distribution so the reader can judge them. When
    no feature reaches the distinguishing threshold the summary explicitly says so
    ("no clear interpretation") instead of forcing a label.
    """
    result: dict[str, Any] = {
        "clusters": [],
        "thresholds": {
            "distinguishing_separation_threshold": float(
                config.distinguishing_separation_threshold
            ),
            "moderate_separation_threshold": float(
                config.moderate_separation_threshold
            ),
            "min_cluster_size_for_interpretation": int(
                config.min_cluster_size_for_interpretation
            ),
            "direction_epsilon": float(config.direction_epsilon),
        },
        "notes": [
            "Interpretations are descriptive and derived only from the computed "
            "feature statistics; they are not causal claims.",
            "Labels are neutral and feature-derived; no income, socio-economic, "
            "safety or equity category is asserted.",
            "Raw mean differences are not comparable across features with "
            "different units; only the unit-free separation score is ranked.",
        ],
    }
    if metrics.empty:
        result["notes"].append("No distinction metrics were available.")
        return result

    sizes_by_label: dict[int, int] = {}
    if cluster_sizes is not None and not cluster_sizes.empty:
        for _, row in cluster_sizes.iterrows():
            sizes_by_label[int(row["cluster_label"])] = int(row["n_origins"])

    separation_values = [
        float(v)
        for v in metrics["normalized_separation_score"].tolist()
        if v is not None and not (isinstance(v, float) and math.isnan(v))
    ]
    if separation_values:
        result["observed_separation_score_distribution"] = {
            "count": len(separation_values),
            "min": _round(min(separation_values)),
            "median": _round(float(np.median(separation_values))),
            "max": _round(max(separation_values)),
        }

    for label in sorted(int(v) for v in metrics["cluster_label"].unique()):
        group = metrics.loc[metrics["cluster_label"] == label]
        is_noise = bool(group["is_noise"].iloc[0])
        n_origins = sizes_by_label.get(label, int(group["cluster_n"].max()))

        entries = group.to_dict("records")
        bands = {
            row["feature"]: _magnitude_band(row.get("normalized_separation_score"), config)
            for row in entries
        }

        distinguishing = [
            _feature_entry(row)
            for row in entries
            if bands[row["feature"]] == "distinguishing" and row.get("direction") != "similar"
        ]
        distinguishing.sort(
            key=lambda e: (-(e["normalized_separation_score"] or 0.0), e["feature"])
        )
        moderate = [
            _feature_entry(row)
            for row in entries
            if bands[row["feature"]] == "moderate" and row.get("direction") != "similar"
        ]
        moderate.sort(
            key=lambda e: (-(e["normalized_separation_score"] or 0.0), e["feature"])
        )
        high = [e for e in distinguishing if e["direction"] == "higher"]
        low = [e for e in distinguishing if e["direction"] == "lower"]
        area_similar = [
            {"feature": row["feature"]} for row in entries if bands[row["feature"]] == "area_similar"
        ]
        uncertain = [
            {"feature": row["feature"], "reason": row.get("undefined_reason")}
            for row in entries
            if bands[row["feature"]] == "uncertain"
        ]

        if is_noise:
            reliability = "noise_group"
            label_text = "Noise group (not an interpretable cluster)"
        else:
            if n_origins < int(config.min_cluster_size_for_interpretation):
                reliability = "data_limited"
            elif distinguishing:
                reliability = "reliable_descriptive"
            elif moderate:
                reliability = "weak"
            else:
                reliability = "no_separation"
            label_text = _compose_neutral_label(
                distinguishing, moderate, reliability, config
            )
        assert_neutral_label(label_text)

        notes: list[str] = []
        if reliability == "data_limited":
            notes.append(
                f"Cluster has {n_origins} origin(s), below the "
                f"{config.min_cluster_size_for_interpretation}-origin guideline; "
                "descriptive statistics are unstable and the interpretation is "
                "data-limited."
            )
        if reliability == "no_separation":
            notes.append(
                "No feature reached the moderate separation threshold; this cluster "
                "is not descriptively distinguishable from the area-wide "
                "distribution on the explainable features."
            )
        if reliability == "weak":
            notes.append(
                "No feature met the distinguishing separation threshold; only "
                "moderate profile differences were observed, so the label reports "
                "moderate — not distinguishing — differences."
            )
        if uncertain:
            notes.append(
                f"{len(uncertain)} feature(s) could not be scored (missing values or "
                "degenerate variance); they are reported as uncertain, not imputed."
            )
        if is_noise:
            notes.append(
                "This label is the clustering noise label; it is reported for "
                "completeness and is excluded from ranking and interpretation."
            )

        result["clusters"].append(
            {
                "cluster_label": int(label),
                "is_noise": is_noise,
                "n_origins": int(n_origins),
                "distinguishing_features": distinguishing[: int(config.top_k_features)],
                "moderate_features": moderate[: int(config.top_k_features)],
                "high_features": high[: int(config.top_k_features)],
                "low_features": low[: int(config.top_k_features)],
                "area_similar_features": area_similar,
                "uncertain_features": uncertain,
                "neutral_profile_label": label_text,
                "feature_reliability": reliability,
                "notes": notes,
            }
        )
    return result


# ---------------------------------------------------------------------------
# §4.4 Dimension vs indicator comparison (per area, no cluster-id matching)
# ---------------------------------------------------------------------------
def _implicated_families(entries: list[Mapping[str, Any]]) -> list[str]:
    families = {FEATURE_DIMENSION_FAMILY.get(str(e["feature"]), "unknown") for e in entries}
    return sorted(families)


def compare_profiles_within_area(
    area_id: str,
    results: Mapping[str, "ProfileExplainabilityResult"],
    *,
    config: ExplainabilityConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Compare the dimension-level and indicator-level explainability within one area.

    The two profiles are kept **independent**. Cluster identifiers are arbitrary
    and no cluster-id matching is performed; the comparison therefore works only
    at the level of (a) per-profile cluster counts and sizes, (b) the qualitative
    dimension *family* of the features that distinguish each profile's clusters,
    using the documented indicator -> dimension mapping. Areas and profiles are
    never merged.
    """
    assert_allowed_area(area_id)
    comparison: dict[str, Any] = {
        "study_area_id": area_id,
        "cluster_ids_comparable": False,
        "profile_comparison_note": PROFILE_COMPARISON_NOTE,
        "profiles": {},
        "family_overlap": None,
        "qualitative_notes": [],
    }

    for profile in (PROFILE_DIMENSION, PROFILE_INDICATOR):
        result = results.get(profile)
        if result is None:
            comparison["profiles"][PROFILE_LABELS[profile]] = {
                "available": False,
                "reason": f"no Phase 8.6 result for profile '{profile}'",
            }
            continue
        clusters = result.interpretation_summaries.get("clusters", [])
        per_cluster = []
        all_entries: list[Mapping[str, Any]] = []
        for cluster in clusters:
            entries = list(cluster.get("distinguishing_features", [])) + list(
                cluster.get("moderate_features", [])
            )
            all_entries.extend(entries)
            per_cluster.append(
                {
                    "cluster_label": cluster["cluster_label"],
                    "is_noise": cluster["is_noise"],
                    "n_origins": cluster["n_origins"],
                    "neutral_profile_label": cluster["neutral_profile_label"],
                    "feature_reliability": cluster["feature_reliability"],
                    "distinguishing_features": [
                        e["feature"] for e in cluster.get("distinguishing_features", [])
                    ],
                    "implicated_families": _implicated_families(entries),
                }
            )
        comparison["profiles"][PROFILE_LABELS[profile]] = {
            "available": True,
            "profile": profile,
            "n_clusters": int(result.reference.n_clusters or 0),
            "feature_count": len(result.reference.feature_names),
            "clusters": per_cluster,
            "implicated_families": _implicated_families(all_entries),
        }

    dim_block = comparison["profiles"].get(PROFILE_LABELS[PROFILE_DIMENSION], {})
    ind_block = comparison["profiles"].get(PROFILE_LABELS[PROFILE_INDICATOR], {})
    if dim_block.get("available") and ind_block.get("available"):
        dim_families = set(dim_block.get("implicated_families", []))
        ind_families = set(ind_block.get("implicated_families", []))
        shared = sorted(dim_families & ind_families)
        comparison["family_overlap"] = {
            "dimension_level_families": sorted(dim_families),
            "indicator_level_families": sorted(ind_families),
            "shared_families": shared,
            "only_dimension_level": sorted(dim_families - ind_families),
            "only_indicator_level": sorted(ind_families - dim_families),
            "method": "documented indicator->parent-dimension family mapping",
        }
        comparison["qualitative_notes"].append(
            "Cluster counts need not match between profiles and cluster ids are "
            "not matched; the points of contact are the shared dimension families."
        )
        if shared:
            comparison["qualitative_notes"].append(
                "Both profiles describe separation primarily in the shared "
                f"famil(ies): {', '.join(shared)}."
            )
        else:
            comparison["qualitative_notes"].append(
                "The two profiles do not implicate a common dimension family in "
                "their distinguishing features; the groupings capture different "
                "aspects of the feature space."
            )
    elif dim_block.get("available") or ind_block.get("available"):
        comparison["qualitative_notes"].append(
            "Only one profile was available; no cross-profile comparison was made."
        )
    return comparison


# ---------------------------------------------------------------------------
# §4.5 Phase 8.5 stability-aware interpretation
# ---------------------------------------------------------------------------
def _gap_record(gap_m: int, summary: Mapping[str, Any] | None) -> dict[str, Any]:
    """Normalise one Phase 8.5 gap summary into a Phase 8.6 stability record."""
    if not summary:
        return {
            "gap_m": int(gap_m),
            "available": False,
            "n_folds_total": 0,
            "n_folds_feasible": 0,
            "n_folds_infeasible": 0,
            "infeasible_reasons": [],
            "mean_val_ari": None,
            "min_val_ari": None,
            "max_val_ari": None,
            "mean_val_nmi": None,
            "mean_consistency": None,
            "min_retention_fraction": None,
            "total_excluded_training": None,
            "n_validation_origins": 0,
            "n_unassigned_validation_origins": 0,
            "assignment_method": None,
            "assignment_supported": None,
        }
    return {
        "gap_m": int(gap_m),
        "available": True,
        "n_folds_total": int(summary.get("n_folds_total", 0)),
        "n_folds_feasible": int(summary.get("n_folds_feasible", 0)),
        "n_folds_infeasible": int(summary.get("n_folds_infeasible", 0)),
        "infeasible_reasons": list(summary.get("infeasible_reasons", []) or []),
        "mean_val_ari": _round(summary.get("mean_val_ari")),
        "min_val_ari": _round(summary.get("min_val_ari")),
        "max_val_ari": _round(summary.get("max_val_ari")),
        "mean_val_nmi": _round(summary.get("mean_val_nmi")),
        "mean_consistency": _round(summary.get("mean_consistency")),
        "min_retention_fraction": _round(summary.get("min_retention_fraction")),
        "total_excluded_training": (
            int(summary["total_excluded_training"])
            if summary.get("total_excluded_training") is not None
            else None
        ),
        "n_validation_origins": int(summary.get("n_validation_origins", 0)),
        "n_unassigned_validation_origins": int(
            summary.get("n_unassigned_validation_origins", 0)
        ),
        "assignment_method": summary.get("assignment_method"),
        "assignment_supported": summary.get("assignment_supported"),
    }


def _classify_stability(
    evidence: Mapping[str, Any], config: ExplainabilityConfig
) -> tuple[str, list[str], dict[str, Any]]:
    """Apply the documented, rule-based stability confidence classification.

    Returns ``(confidence, reasons, evidence_summary)``. This is a rule, not a
    fabricated combined score; every component that drives it is returned so the
    reasoning is transparent.
    """
    reasons: list[str] = []
    gap_summaries = evidence.get("gap_summaries") or {}
    records = {
        int(gap): _gap_record(int(gap), gap_summaries.get(str(gap)))
        for gap in config.gaps_m
    }
    present = [rec for rec in records.values() if rec["available"]]

    metadata_present = bool(evidence.get("validation_metadata_present"))
    gap_comparison_present = bool(evidence.get("gap_comparison_present"))
    agreement = evidence.get("pairwise_training_agreement") or {}
    agreement_gaps_present = [int(g) for g in config.gaps_m if str(int(g)) in agreement]
    agreement_complete = len(agreement_gaps_present) == len(config.gaps_m)

    evidence_summary = {
        "stability_summary_present": bool(evidence.get("stability_summary_present")),
        "validation_metadata_present": metadata_present,
        "gap_comparison_present": gap_comparison_present,
        "pairwise_training_agreement_gaps_present": agreement_gaps_present,
        "gaps_requested": [int(g) for g in config.gaps_m],
        "gaps_available": sorted(int(rec["gap_m"]) for rec in present),
        "gaps_recorded_none": sorted(
            int(rec["gap_m"]) for rec in records.values() if not rec["available"]
        ),
        "total_infeasible_folds": int(sum(rec["n_folds_infeasible"] for rec in present)),
        "infeasible_fold_reasons": [
            reason for rec in present for reason in rec["infeasible_reasons"]
        ],
        "per_gap": {str(rec["gap_m"]): rec for rec in records.values()},
    }

    if not evidence.get("stability_summary_present"):
        reasons.append(
            "Phase 8.5 stability summary is absent for this (area, profile); "
            "stability cannot be assessed."
        )
        return "insufficient_evidence", reasons, evidence_summary

    feasible_gaps = [
        rec
        for rec in present
        if rec["n_folds_feasible"] >= int(config.stability_min_feasible_folds)
        and rec["mean_val_ari"] is not None
    ]
    if not feasible_gaps:
        reasons.append(
            "No gap recorded a scorable feasible fold; stability cannot be "
            "assessed."
        )
        return "insufficient_evidence", reasons, evidence_summary

    aris = [float(rec["mean_val_ari"]) for rec in feasible_gaps]
    min_ari = min(aris)
    total_infeasible = evidence_summary["total_infeasible_folds"]
    all_gaps_feasible = len(feasible_gaps) == len(config.gaps_m)

    # Retention is only usable when every scorable gap reports it; a missing
    # retention value is never treated as satisfying the guideline and never as
    # zero.
    retention_values = [rec["min_retention_fraction"] for rec in feasible_gaps]
    retention_complete = all(value is not None for value in retention_values)
    min_retention = (
        min(float(value) for value in retention_values if value is not None)
        if retention_complete
        else None
    )
    # NMI is a core held-out agreement metric; a missing NMI is never a pass.
    nmi_complete = all(rec["mean_val_nmi"] is not None for rec in feasible_gaps)

    # -- explicit reporting of every missing / infeasible component -----------
    if total_infeasible:
        reasons.append(
            f"{total_infeasible} fold(s) were infeasible and are reported "
            "explicitly (never discarded silently)."
        )
    if not all_gaps_feasible:
        reasons.append(
            "Not every configured gap produced a feasible fold configuration."
        )
    if not retention_complete:
        reasons.append(
            "Retained-training-fraction evidence is missing for at least one "
            "scorable gap; a missing retention value is never treated as a pass."
        )
    if not nmi_complete:
        reasons.append(
            "Mean held-out NMI evidence is missing for at least one scorable gap; "
            "a missing metric is never treated as a passing value."
        )
    if not metadata_present:
        reasons.append(
            "The Phase 8.5 validation metadata artifact is absent; the strongest "
            "confidence category requires it."
        )
    if not gap_comparison_present:
        reasons.append(
            "The Phase 8.5 gap-comparison artifact is absent; the strongest "
            "confidence category requires it."
        )
    if not agreement_complete:
        reasons.append(
            "Pairwise training-agreement evidence is missing for at least one "
            "configured gap; a missing agreement record is never treated as "
            "agreement."
        )
    if (
        retention_complete
        and min_retention is not None
        and min_retention < config.stability_min_retention_fraction
    ):
        reasons.append(
            f"Minimum per-gap retained training fraction {min_retention:.4f} is below "
            f"the {config.stability_min_retention_fraction} guideline; some folds "
            "train on a reduced partition."
        )

    # -- the strongest category requires *every* component to be present ------
    supported_failures: list[str] = []
    if not all_gaps_feasible:
        supported_failures.append("not every configured gap is feasible")
    if total_infeasible:
        supported_failures.append("at least one fold was infeasible")
    if min_ari < config.stability_stable_ari_threshold:
        supported_failures.append(
            "the minimum per-gap mean held-out ARI is below the stable threshold"
        )
    if not retention_complete:
        supported_failures.append("retention evidence is incomplete")
    elif min_retention is not None and min_retention < config.stability_min_retention_fraction:
        supported_failures.append(
            "the minimum per-gap retained training fraction is below the guideline"
        )
    if not nmi_complete:
        supported_failures.append("held-out NMI evidence is incomplete")
    if not metadata_present:
        supported_failures.append("the validation metadata artifact is absent")
    if not gap_comparison_present:
        supported_failures.append("the gap-comparison artifact is absent")
    if not agreement_complete:
        supported_failures.append("pairwise training-agreement evidence is incomplete")

    if not supported_failures:
        return "supported_across_folds", reasons, evidence_summary

    if min_ari >= config.stability_partial_ari_threshold:
        reasons.append(
            f"Minimum per-gap mean held-out ARI {min_ari:.4f} reaches the partial "
            f"threshold {config.stability_partial_ari_threshold}, but "
            "'supported_across_folds' is not claimed because "
            + "; ".join(supported_failures)
            + "."
        )
        return "partially_supported", reasons, evidence_summary
    reasons.append(
        f"Minimum per-gap mean held-out ARI {min_ari:.4f} is below the partial "
        f"threshold {config.stability_partial_ari_threshold}."
    )
    return "limited_evidence", reasons, evidence_summary


def _combine_qualification(feature_reliability: str, confidence: str) -> str:
    """Combine a cluster's feature reliability with the profile stability rule."""
    if feature_reliability in ("data_limited", "noise_group"):
        return feature_reliability
    if confidence in ("insufficient_evidence", "limited_evidence"):
        return "weak"
    if feature_reliability == "no_separation":
        return "weak"
    if (
        feature_reliability == "reliable_descriptive"
        and confidence == "supported_across_folds"
    ):
        return "reliable"
    return "moderate"


def build_stability_aware_interpretation(
    evidence: Mapping[str, Any],
    interpretation_summaries: Mapping[str, Any],
    *,
    config: ExplainabilityConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Qualify each cluster interpretation with the Phase 8.5 stability evidence.

    Integrates Gap 0 / Gap 500 feasibility, held-out ARI / NMI, the best-permutation
    agreement, retention and infeasible-fold reasons. A single documented rule
    (:data:`STABILITY_CONFIDENCE_RULE`) produces a categorical confidence; **no
    combined numeric confidence score is fabricated**. Infeasible folds are always
    carried through. Because Phase 8.5 reports whole-partition stability, per-cluster
    stability is not derivable and this limitation is stated explicitly.
    """
    confidence, reasons, evidence_summary = _classify_stability(evidence, config)

    clusters = interpretation_summaries.get("clusters", []) if interpretation_summaries else []
    qualified: list[dict[str, Any]] = []
    for cluster in clusters:
        feature_reliability = str(cluster.get("feature_reliability", "unknown"))
        combined = _combine_qualification(feature_reliability, confidence)
        qualified.append(
            {
                "cluster_label": cluster.get("cluster_label"),
                "is_noise": cluster.get("is_noise"),
                "n_origins": cluster.get("n_origins"),
                "neutral_profile_label": cluster.get("neutral_profile_label"),
                "feature_reliability": feature_reliability,
                "combined_qualification": combined,
            }
        )

    return {
        "study_area_id": evidence.get("study_area_id"),
        "profile": evidence.get("profile"),
        "profile_label": evidence.get("profile_label"),
        "stability_evidence_present": bool(evidence.get("stability_summary_present")),
        "missing_artifacts": list(evidence.get("missing_artifacts", [])),
        "confidence": confidence,
        "confidence_rule": STABILITY_CONFIDENCE_RULE,
        "confidence_evidence_requirements": STABILITY_CONFIDENCE_EVIDENCE,
        "confidence_reasons": reasons,
        "evidence_summary": evidence_summary,
        "pairwise_training_agreement": dict(
            evidence.get("pairwise_training_agreement", {}) or {}
        ),
        "per_cluster_stability_available": False,
        "per_cluster_stability_note": (
            "Phase 8.5 reports stability for the whole partition (per gap), not per "
            "cluster; per-cluster stability is therefore not derivable and every "
            "cluster inherits the profile-level stability qualification."
        ),
        "cluster_qualifications": qualified,
        "limitations": list(evidence.get("limitations", []) or []),
        "caveats": dict(evidence.get("caveats", {}) or {}),
        "gap_interpretation": evidence.get("gap_interpretation", GAP_INTERPRETATION_NOTE),
    }


# ---------------------------------------------------------------------------
# §4.6 Geographic interpretation (supporting context only)
# ---------------------------------------------------------------------------
def build_geographic_context(
    coords_metric: pd.DataFrame,
    labels: Mapping[str, int],
    *,
    config: ExplainabilityConfig = DEFAULT_CONFIG,
) -> pd.DataFrame:
    """Descriptive per-cluster geographic context in EPSG:32636 (never a feature).

    Thin wrapper over the Phase 8.5 geographic summary. The frame is explicitly
    tagged as context; coordinates are never merged into the distinction metrics
    and are never explanatory features.
    """
    frame = build_geographic_summary(coords_metric, labels)
    if frame.empty:
        return frame.assign(scope=pd.Series(dtype="object"), context_note=pd.Series(dtype="object"))
    frame.insert(0, "scope", "spatial_context")
    frame["context_note"] = GEOGRAPHIC_CONTEXT_NOTE
    return frame


# ---------------------------------------------------------------------------
# Result container
# ---------------------------------------------------------------------------
@dataclass
class ProfileExplainabilityResult:
    """Everything Phase 8.6 computes for one (study area, feature profile)."""

    area_id: str
    profile: str
    profile_label: str
    reference: ReferenceClustering
    cohort: dict[str, Any]
    alignment: dict[str, Any]
    cluster_feature_profiles: pd.DataFrame
    area_wide_profile: pd.DataFrame
    distinction_metrics: pd.DataFrame
    distinction_ranking: pd.DataFrame
    interpretation_summaries: dict[str, Any]
    stability_aware: dict[str, Any]
    geographic_context: pd.DataFrame
    limitations: list[str]
    metadata: dict[str, Any]


# ---------------------------------------------------------------------------
# Orchestration for one (area, profile)
# ---------------------------------------------------------------------------
def explain_area_profile(
    area_id: str,
    profile: str,
    root: Path | None = None,
    *,
    config: ExplainabilityConfig = DEFAULT_CONFIG,
) -> ProfileExplainabilityResult:
    """Run the full Phase 8.6 explainability for one (area, profile).

    The Phase 8.4 baseline clustering is read as the **primary** cluster-membership
    source, the Phase 8.1 feature matrix supplies the raw feature values and the
    Phase 8.5 stability artifacts supply the **supporting** stability evidence. No
    source artifact is modified and no model is fit or re-trained.
    """
    assert_allowed_area(area_id)
    if profile not in PROFILE_FEATURES:
        raise ExplainabilityError(
            f"Unknown profile '{profile}'; expected one of {list(PROFILE_FEATURES)}."
        )

    limitations: list[str] = []

    # Phase 8.6-specific strict validation of the raw Phase 8.4 cluster artifact
    # (null / duplicate / conflicting origin ids and cluster-count / feature
    # mismatches are rejected here rather than silently collapsed downstream).
    reference, cluster_input_validation = validate_and_load_reference_clustering(
        area_id, profile, root
    )
    assert_explainable_features(reference.feature_names, profile)
    if not reference.feasible:
        limitations.append(
            "Phase 8.4 recorded no feasible recommended configuration for this "
            "(area, profile); the profiles describe the recorded assignment only."
        )

    raw = load_profile_features(area_id, profile, root)
    table = f"{area_id}_{profile}_features"
    alignment = assert_origin_alignment(raw, reference.labels, table)
    if alignment["n_unclustered_origins"]:
        limitations.append(
            f"{alignment['n_unclustered_origins']} feature-matrix origin(s) were not "
            "present in the reference clustering and are excluded from the cluster "
            "profiles (they remain in the area-wide baseline only if clustered)."
        )

    metric, accounting = load_origin_cohort_metric(area_id, profile, root)
    eligible_count = int(accounting.get("included_in_profile", reference.n_origins))

    cluster_feature_profiles = build_cluster_feature_profile(
        raw, reference.labels, reference.feature_names, eligible_count=eligible_count
    )
    area_wide_profile = build_area_wide_profile(
        raw, reference.labels, reference.feature_names, eligible_count=eligible_count
    )
    distinction_metrics = build_distinction_metrics(
        raw, reference.labels, reference.feature_names, config=config
    )
    distinction_ranking = rank_distinguishing_features(distinction_metrics, config=config)
    cluster_sizes = build_cluster_sizes(reference.labels, eligible_count=eligible_count)
    interpretation_summaries = build_cluster_interpretation_summaries(
        distinction_metrics, cluster_sizes=cluster_sizes, config=config
    )

    evidence = load_stability_evidence(area_id, profile, root, config)
    if evidence["missing_artifacts"]:
        limitations.append(
            "Missing Phase 8.5 stability artifact(s) were reported: "
            + "; ".join(evidence["missing_artifacts"])
        )
    stability_aware = build_stability_aware_interpretation(
        evidence, interpretation_summaries, config=config
    )

    geographic_context = build_geographic_context(metric, reference.labels, config=config)

    coverage = {
        "study_area_id": area_id,
        "profile": profile,
        "profile_label": PROFILE_LABELS[profile],
        "cohort": {
            "total_origins": int(accounting.get("total_origins", 0)),
            "eligible_origins": int(accounting.get("eligible_origins", 0)),
            "included_in_profile": int(accounting.get("included_in_profile", 0)),
            "excluded_origins": int(accounting.get("excluded_origins", 0)),
            "excluded_not_eligible": int(accounting.get("excluded_not_eligible", 0)),
        },
        "documented_eligible_origins": int(DOCUMENTED_ELIGIBLE_ORIGINS.get(area_id, 0)),
        "reference_origins": int(reference.n_origins),
        "metric_crs": METRIC_CRS,
        "moran_i_reference_walkability_score": MORAN_I_REFERENCE.get(area_id),
        "moran_i_note": (
            "Recorded Moran's I describes the composite walkability_score only, is "
            "not recomputed, and is not a feature-level autocorrelation range."
        ),
    }

    metadata = {
        "phase": "8.6",
        "phase_title": "Clustering explainability for the exploratory Phase 8.4 clusters",
        "study_area_id": area_id,
        "profile": profile,
        "profile_label": PROFILE_LABELS[profile],
        "reference": reference.as_dict(),
        "coverage": coverage,
        "alignment": alignment,
        "cluster_input_validation": cluster_input_validation,
        "inputs": {
            "phase8_4": dict(reference.source_paths),
            "phase8_1_features": str(
                resolve_area_feature_paths(area_id, root)[
                    "dimension_features"
                    if profile == PROFILE_DIMENSION
                    else "indicator_features"
                ]
            ),
            "phase8_1_metadata": str(resolve_area_feature_paths(area_id, root)["feature_metadata"]),
            "phase8_5_stability_summary": evidence["stability_summary_path"],
            "phase8_5_validation_metadata": evidence["validation_metadata_path"],
            "phase8_5_gap_comparison": evidence["gap_comparison_path"],
        },
        "distinction_method": DISTINCTION_METHOD_NOTE,
        "profile_comparison_note": PROFILE_COMPARISON_NOTE,
        "geographic_context_note": GEOGRAPHIC_CONTEXT_NOTE,
        "limits_and_safeguards": list(EXPLAINABILITY_SAFEGUARDS),
        "caveats": {
            "area": VALIDATION_CAVEATS.get(area_id, []),
            "global": VALIDATION_CAVEATS["global"],
        },
        "config": config.as_dict(),
        "reproducibility": {
            "generated_at_utc": _generated_at(),
            "software_versions": _software_versions(),
            "inputs": "read-only Phase 8.4 clustering, Phase 8.1 feature matrices and "
            "Phase 8.5 stability artifacts",
            "inputs_modified": False,
            "models_trained": False,
        },
    }

    return ProfileExplainabilityResult(
        area_id=area_id,
        profile=profile,
        profile_label=PROFILE_LABELS[profile],
        reference=reference,
        cohort=coverage["cohort"],
        alignment=alignment,
        cluster_feature_profiles=cluster_feature_profiles,
        area_wide_profile=area_wide_profile,
        distinction_metrics=distinction_metrics,
        distinction_ranking=distinction_ranking,
        interpretation_summaries=interpretation_summaries,
        stability_aware=stability_aware,
        geographic_context=geographic_context,
        limitations=limitations,
        metadata=metadata,
    )


# ---------------------------------------------------------------------------
# Output writing
# ---------------------------------------------------------------------------
def write_profile_explainability_outputs(
    result: ProfileExplainabilityResult, out_dir: Path
) -> dict[str, Path]:
    """Write one (area, profile) explainability result; never touches source data."""
    assert_allowed_area(result.area_id)
    stem = _profile_stem(result.area_id, result.profile)
    profile_dir = out_dir / result.area_id / result.profile_label
    profile_dir.mkdir(parents=True, exist_ok=True)

    paths = {
        "cluster_feature_profiles": profile_dir / f"{stem}_cluster_feature_profiles.csv",
        "area_wide_feature_profile": profile_dir / f"{stem}_area_wide_feature_profile.csv",
        "feature_distinction_metrics": profile_dir / f"{stem}_feature_distinction_metrics.csv",
        "feature_distinction_ranking": profile_dir / f"{stem}_feature_distinction_ranking.csv",
        "cluster_interpretation_summaries": profile_dir
        / f"{stem}_cluster_interpretation_summaries.json",
        "stability_aware_interpretation": profile_dir
        / f"{stem}_stability_aware_interpretation.json",
        "geographic_context": profile_dir / f"{stem}_geographic_context.csv",
        "explainability_metadata": profile_dir / f"{stem}_explainability_metadata.json",
    }

    result.cluster_feature_profiles.to_csv(paths["cluster_feature_profiles"], index=False)
    result.area_wide_profile.to_csv(paths["area_wide_feature_profile"], index=False)
    result.distinction_metrics.to_csv(paths["feature_distinction_metrics"], index=False)
    result.distinction_ranking.to_csv(paths["feature_distinction_ranking"], index=False)
    result.geographic_context.to_csv(paths["geographic_context"], index=False)

    interpretation_payload = {
        "phase": "8.6",
        "study_area_id": result.area_id,
        "profile": result.profile,
        "profile_label": result.profile_label,
        "reference": result.reference.as_dict(),
        "interpretation": result.interpretation_summaries,
        "safeguards": list(EXPLAINABILITY_SAFEGUARDS),
    }
    paths["cluster_interpretation_summaries"].write_text(
        json.dumps(interpretation_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    stability_payload = {
        "phase": "8.6",
        "study_area_id": result.area_id,
        "profile": result.profile,
        "profile_label": result.profile_label,
        "stability_aware_interpretation": result.stability_aware,
        "safeguards": list(EXPLAINABILITY_SAFEGUARDS),
    }
    paths["stability_aware_interpretation"].write_text(
        json.dumps(stability_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    paths["explainability_metadata"].write_text(
        json.dumps(result.metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return paths


def write_area_dimension_vs_indicator_comparison(
    comparison: Mapping[str, Any], out_dir: Path
) -> Path:
    """Write the per-area dimension-vs-indicator comparison JSON."""
    area_id = str(comparison["study_area_id"])
    area_dir = out_dir / area_id
    area_dir.mkdir(parents=True, exist_ok=True)
    path = area_dir / f"{area_id}_dimension_vs_indicator_comparison.json"
    path.write_text(
        json.dumps(dict(comparison), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return path


def build_area_explainability_entry(
    results: Mapping[str, ProfileExplainabilityResult],
    *,
    config: ExplainabilityConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Build the compact cross-area summary entry for one study area (both profiles)."""
    area_id = next(iter(results.values())).area_id if results else ""
    entry: dict[str, Any] = {
        "study_area_id": area_id,
        "profiles": {},
    }
    for profile, result in results.items():
        clusters = result.interpretation_summaries.get("clusters", [])
        entry["profiles"][result.profile_label] = {
            "profile": profile,
            "reference": result.reference.as_dict(),
            "cohort": result.cohort,
            "n_clusters": int(result.reference.n_clusters or 0),
            "cluster_summaries": [
                {
                    "cluster_label": c["cluster_label"],
                    "is_noise": c["is_noise"],
                    "n_origins": c["n_origins"],
                    "neutral_profile_label": c["neutral_profile_label"],
                    "feature_reliability": c["feature_reliability"],
                    "top_distinguishing_features": [
                        {
                            "feature": e["feature"],
                            "direction": e["direction"],
                            "normalized_separation_score": e[
                                "normalized_separation_score"
                            ],
                        }
                        for e in c["distinguishing_features"]
                    ],
                }
                for c in clusters
            ],
            "stability_confidence": result.stability_aware.get("confidence"),
            "limitations": list(result.limitations),
        }
    return entry


def _flat_cluster_row(
    result: ProfileExplainabilityResult, cluster: Mapping[str, Any]
) -> dict[str, Any]:
    top = cluster.get("distinguishing_features") or []
    top_feature = top[0]["feature"] if top else None
    top_score = top[0]["normalized_separation_score"] if top else None
    return {
        "study_area_id": result.area_id,
        "profile": result.profile,
        "profile_label": result.profile_label,
        "cluster_label": cluster.get("cluster_label"),
        "is_noise": cluster.get("is_noise"),
        "n_origins": cluster.get("n_origins"),
        "neutral_profile_label": cluster.get("neutral_profile_label"),
        "feature_reliability": cluster.get("feature_reliability"),
        "combined_qualification": _qualification_for(result, cluster.get("cluster_label")),
        "stability_confidence": result.stability_aware.get("confidence"),
        "top_distinguishing_feature": top_feature,
        "top_separation_score": top_score,
        "n_distinguishing_features": len(top),
    }


def _qualification_for(
    result: ProfileExplainabilityResult, cluster_label: Any
) -> str | None:
    for entry in result.stability_aware.get("cluster_qualifications", []):
        if entry.get("cluster_label") == cluster_label and entry.get("is_noise") == (
            cluster_label == NOISE_LABEL
        ):
            return entry.get("combined_qualification")
    for entry in result.stability_aware.get("cluster_qualifications", []):
        if entry.get("cluster_label") == cluster_label:
            return entry.get("combined_qualification")
    return None


def write_cross_area_explainability_summary(
    area_entries: list[dict[str, Any]],
    flat_rows: list[dict[str, Any]],
    out_dir: Path,
    *,
    config: ExplainabilityConfig = DEFAULT_CONFIG,
) -> dict[str, Path]:
    """Write the cross-area explainability summary JSON and the flat cluster CSV."""
    out_dir.mkdir(parents=True, exist_ok=True)
    flat_path = out_dir / "phase8_6_cluster_summary.csv"
    pd.DataFrame(flat_rows).to_csv(flat_path, index=False)

    summary_path = out_dir / "phase8_6_cross_area_explainability_summary.json"
    payload = {
        "phase": "8.6",
        "phase_title": "Clustering explainability for the exploratory Phase 8.4 clusters",
        "profile_separation": (
            "Dimension-level and indicator-level explainability are independent and "
            "are never merged; study areas are never combined into one population."
        ),
        "read_only_inputs": (
            "All Phase 8.4 clustering outputs, Phase 8.1 feature matrices and Phase "
            "8.5 stability artifacts are read only. No Phase 2–8.5 artifact is "
            "modified."
        ),
        "target_exclusion": (
            "walkability_score is never a feature, a target, an explanatory variable "
            "or an importance source."
        ),
        "geographic_crs": METRIC_CRS,
        "geographic_context_note": GEOGRAPHIC_CONTEXT_NOTE,
        "profile_comparison_note": PROFILE_COMPARISON_NOTE,
        "distinction_method": DISTINCTION_METHOD_NOTE,
        "stability_confidence_rule": STABILITY_CONFIDENCE_RULE,
        "safeguards": list(EXPLAINABILITY_SAFEGUARDS),
        "caveats": VALIDATION_CAVEATS,
        "config": config.as_dict(),
        "reproducibility": {
            "generated_at_utc": _generated_at(),
            "software_versions": _software_versions(),
            "inputs_modified": False,
            "models_trained": False,
        },
        "areas": list(area_entries),
    }
    summary_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return {"cross_area_summary": summary_path, "cluster_summary_csv": flat_path}


def write_explainability_summary(
    area_entries: list[dict[str, Any]],
    results: list[ProfileExplainabilityResult],
    out_dir: Path,
    *,
    config: ExplainabilityConfig = DEFAULT_CONFIG,
) -> Path:
    """Write the machine-readable consolidated Phase 8.6 summary JSON."""
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "phase": "8.6",
        "phase_title": "Clustering explainability for the exploratory Phase 8.4 clusters",
        "generated_at_utc": _generated_at(),
        "software_versions": _software_versions(),
        "config": config.as_dict(),
        "profiles": {
            "dimension_level": list(PROFILE_FEATURES[PROFILE_DIMENSION]),
            "indicator_level": list(PROFILE_FEATURES[PROFILE_INDICATOR]),
        },
        "active_study_areas": list(ALLOWED_STUDY_AREAS),
        "scope": {
            "is_supervised": False,
            "is_causal": False,
            "narrative": (
                "Phase 8.6 is an unsupervised, descriptive explainability layer. It "
                "describes what distinguishes the exploratory Phase 8.4 clusters and "
                "how far the Phase 8.5 spatial-fold evidence supports those "
                "descriptions. It makes no causal claim and computes no supervised "
                "feature importance."
            ),
        },
        "distinction_method": DISTINCTION_METHOD_NOTE,
        "profile_comparison_note": PROFILE_COMPARISON_NOTE,
        "geographic_context_note": GEOGRAPHIC_CONTEXT_NOTE,
        "stability_confidence_rule": STABILITY_CONFIDENCE_RULE,
        "safeguards": list(EXPLAINABILITY_SAFEGUARDS),
        "caveats": VALIDATION_CAVEATS,
        "areas": list(area_entries),
        "per_profile": {
            f"{r.area_id}/{r.profile_label}": {
                "study_area_id": r.area_id,
                "profile": r.profile,
                "profile_label": r.profile_label,
                "n_clusters": int(r.reference.n_clusters or 0),
                "stability_confidence": r.stability_aware.get("confidence"),
                "limitations": list(r.limitations),
                "interpretation": r.interpretation_summaries,
            }
            for r in results
        },
        "reproducibility": {
            "generated_at_utc": _generated_at(),
            "software_versions": _software_versions(),
            "inputs_modified": False,
            "models_trained": False,
        },
    }
    summary_path = out_dir / "phase8_6_explainability_summary.json"
    summary_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary_path


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def run_phase8_6(
    areas: tuple[str, ...] = ALLOWED_STUDY_AREAS,
    root: Path | None = None,
    config: ExplainabilityConfig = DEFAULT_CONFIG,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Run the Phase 8.6 explainability pipeline for the given study areas.

    For each area and each Phase 8.1 profile (dimension / indicator) the Phase 8.4
    baseline clusters are profiled and interpreted, the Phase 8.5 stability
    evidence is integrated, the two profiles are compared within the area without
    matching cluster ids, and per-area + cross-area + consolidated outputs are
    written. Study areas and profiles are never merged.
    """
    from geospatial.config.loader import get_project_root

    project_root = root or get_project_root()
    for area in areas:
        assert_allowed_area(area)

    out_dir = output_dir or resolve_phase8_6_output_dir(project_root)
    out_dir.mkdir(parents=True, exist_ok=True)

    all_results: list[ProfileExplainabilityResult] = []
    area_entries: list[dict[str, Any]] = []
    flat_rows: list[dict[str, Any]] = []
    comparison_paths: list[Path] = []

    for area in areas:
        area_results: dict[str, ProfileExplainabilityResult] = {}
        for profile in (PROFILE_DIMENSION, PROFILE_INDICATOR):
            result = explain_area_profile(area, profile, project_root, config=config)
            write_profile_explainability_outputs(result, out_dir)
            all_results.append(result)
            area_results[profile] = result

            cluster_sizes = build_cluster_sizes(
                result.reference.labels,
                eligible_count=int(result.cohort.get("included_in_profile", 0)) or None,
            )
            for cluster in result.interpretation_summaries.get("clusters", []):
                flat_rows.append(_flat_cluster_row(result, cluster))

        comparison = compare_profiles_within_area(area, area_results, config=config)
        comparison_paths.append(
            write_area_dimension_vs_indicator_comparison(comparison, out_dir)
        )
        area_entries.append(
            build_area_explainability_entry(area_results, config=config)
        )

    written = write_cross_area_explainability_summary(
        area_entries, flat_rows, out_dir, config=config
    )
    summary_path = write_explainability_summary(
        area_entries, all_results, out_dir, config=config
    )

    return {
        "phase": "8.6",
        "output_dir": out_dir,
        "summary_path": summary_path,
        "cross_area_summary_path": written["cross_area_summary"],
        "cluster_summary_csv_path": written["cluster_summary_csv"],
        "comparison_paths": comparison_paths,
        "results": all_results,
        "area_entries": area_entries,
        "config": config.as_dict(),
    }


__all__ = [
    # constants
    "OUTPUT_SUBDIR",
    "DEFAULT_GAPS_M",
    "EXPLAINABILITY_FORBIDDEN_FEATURES",
    "BANNED_INTERPRETATION_TOKENS",
    "DIMENSION_OF_INDICATOR",
    "FEATURE_DIMENSION_FAMILY",
    "DISTINCTION_METHOD_NOTE",
    "PROFILE_COMPARISON_NOTE",
    "GEOGRAPHIC_CONTEXT_NOTE",
    "EXPLAINABILITY_SAFEGUARDS",
    "STABILITY_CONFIDENCE_RULE",
    "STABILITY_CONFIDENCE_EVIDENCE",
    "AREA_WIDE_SCOPE",
    "CLUSTER_SCOPE",
    # errors
    "ExplainabilityError",
    "MissingExplainabilityArtifactError",
    "ClusterInputValidationError",
    "OriginAlignmentError",
    "InvalidExplainabilityFeatureError",
    "NonNeutralLabelError",
    # config
    "ExplainabilityConfig",
    "DEFAULT_CONFIG",
    # guards
    "assert_explainable_features",
    "assert_neutral_label",
    "assert_origin_alignment",
    # paths
    "resolve_phase8_6_output_dir",
    "resolve_stability_dir",
    "resolve_stability_summary_path",
    "resolve_stability_metadata_path",
    "resolve_gap_comparison_path",
    "resolve_reference_clusters_path",
    # loading / strict validation
    "validate_and_load_reference_clustering",
    "load_stability_evidence",
    # §4.1
    "build_area_wide_profile",
    "build_cluster_feature_profile",
    # §4.2
    "build_distinction_metrics",
    "rank_distinguishing_features",
    # §4.3
    "build_cluster_interpretation_summaries",
    # §4.4
    "compare_profiles_within_area",
    # §4.5
    "build_stability_aware_interpretation",
    # §4.6
    "build_geographic_context",
    # container
    "ProfileExplainabilityResult",
    # orchestration
    "explain_area_profile",
    "run_phase8_6",
    # writers
    "write_profile_explainability_outputs",
    "write_area_dimension_vs_indicator_comparison",
    "build_area_explainability_entry",
    "write_cross_area_explainability_summary",
    "write_explainability_summary",
]
