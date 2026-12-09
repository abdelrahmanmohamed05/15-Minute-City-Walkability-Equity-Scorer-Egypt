"""Phase 8.4 — reproducible, scientifically cautious **exploratory** clustering.

This module consumes the read-only Phase 8.1 feature matrices (and the Phase
8.2 / Phase 8.3.1 audit findings) and produces *exploratory* origin groupings.
It is deliberately conservative and never claims validated classification.

Design guardrails (Phase 8.4):

- **Read-only inputs.** The Phase 8.1 matrices and every Phase 2–8.3 artifact
  remain untouched. Scaling is fit in memory and never written back.
- **Two independent profiles.** Dimension-level (the four analytical dimensions)
  and indicator-level (the eleven indicators) are clustered in completely
  separate workflows and are never merged.
- **Study areas are never combined.** Each area is clustered on its own; origin
  ids are preserved with an exact row-to-origin correspondence.
- **No target, no coordinates.** ``walkability_score`` and every other forbidden
  column can never enter a feature profile (:data:`FORBIDDEN_FEATURE_COLUMNS`
  from Phase 8.1); geographic coordinates are never clustering features.
- **No silent imputation / no silent removal.** Origins with a missing or
  non-finite feature value are explicitly *excluded and documented*, never
  imputed and never dropped without a recorded reason.
- **No irreversible feature selection.** The original 11-feature / 4-feature
  baselines are always preserved; dependency-aware sensitivity variants are
  strictly optional, kept in separate outputs and document every exclusion.
- **Internal metrics are not proof.** Silhouette / Calinski-Harabasz /
  Davies-Bouldin describe geometric compactness and separation of a *given*
  partition only. They do not demonstrate geographic independence, statistical
  significance or scientific validity. Spatial stability belongs to Phase 8.5.
"""

from __future__ import annotations

import json
import math
import platform
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from geospatial.clustering.feature_matrix import (
    ALLOWED_STUDY_AREAS,
    DIMENSION_FEATURES,
    INDICATOR_FEATURES,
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
    load_profile_features,
)

# ---------------------------------------------------------------------------
# Scaling strategy
# ---------------------------------------------------------------------------
#: Primary documented scaling strategy: z-score standardisation.
SCALER_STANDARD: str = "standard"
#: Alternative documented scaling strategy: median/IQR robust scaling.
SCALER_ROBUST: str = "robust"

SUPPORTED_SCALERS: tuple[str, ...] = (SCALER_STANDARD, SCALER_ROBUST)

SCALER_DESCRIPTIONS: dict[str, str] = {
    SCALER_STANDARD: (
        "StandardScaler: subtract the per-feature mean and divide by the "
        "per-feature standard deviation (z-score). Documented default."
    ),
    SCALER_ROBUST: (
        "RobustScaler: subtract the per-feature median and divide by the "
        "per-feature inter-quartile range. Documented sensitivity alternative; "
        "does not remove any origin or feature."
    ),
}

# ---------------------------------------------------------------------------
# Algorithms
# ---------------------------------------------------------------------------
ALGORITHM_KMEANS: str = "kmeans"
ALGORITHM_AGGLOMERATIVE: str = "agglomerative"
ALGORITHM_DBSCAN: str = "dbscan"

#: Algorithms evaluated by default. DBSCAN is *supported but opt-in* because its
#: ``eps`` / ``min_samples`` parameters cannot be chosen for these small,
#: spatially-correlated, already-scaled datasets without introducing arbitrary
#: assumptions; it is never selected automatically.
DEFAULT_ALGORITHMS: tuple[str, ...] = (ALGORITHM_KMEANS, ALGORITHM_AGGLOMERATIVE)
SUPPORTED_ALGORITHMS: tuple[str, ...] = (
    ALGORITHM_KMEANS,
    ALGORITHM_AGGLOMERATIVE,
    ALGORITHM_DBSCAN,
)

#: Label used by DBSCAN for unassigned ("noise") samples.
NOISE_LABEL: int = -1

#: Documented candidate cluster counts. Bounded by the smallest profile cohort
#: and by the minimum-cluster-size constraint at run time.
DEFAULT_K_VALUES: tuple[int, ...] = (2, 3, 4, 5, 6)

#: Reproducible default seed (applies to K-Means initialisation).
DEFAULT_RANDOM_SEED: int = 42


# ---------------------------------------------------------------------------
# Dependency awareness (Phase 8.2 / 8.3.1 findings — documented, not recomputed)
# ---------------------------------------------------------------------------
#: Documented feature dependencies carried over from the Phase 8.2 correlation
#: analysis and the Phase 8.3.1 feature-dependency audit. They are recorded so
#: redundant features are never presented as independent information. **No
#: feature is dropped on the basis of these findings in this phase.**
KNOWN_FEATURE_DEPENDENCIES: tuple[dict[str, Any], ...] = (
    {
        "group": "A",
        "features": ("intersection_density_per_sqkm", "local_intersections_3plus"),
        "relationship": (
            "exact constant-scale transformation: density = intersections / "
            "(fixed pi * 0.5^2 buffer area) => r ~ 1.0"
        ),
        "phase_evidence": "8.2 correlation + 8.3.1 dependency audit",
        "action": "retained in the baseline; recorded, never dropped here",
    },
    {
        "group": "B",
        "features": ("local_network_density_km_per_sqkm", "local_physical_length_km"),
        "relationship": (
            "exact constant-scale transformation: density = length / (fixed "
            "buffer area) => r ~ 1.0"
        ),
        "phase_evidence": "8.2 correlation + 8.3.1 dependency audit",
        "action": "retained in the baseline; recorded, never dropped here",
    },
    {
        "group": "C",
        "features": ("three_way_plus_pct", "non_dead_end_pct"),
        "relationship": (
            "strongly related street-topology shares derived from the same local "
            "graph (intersections / real nodes)"
        ),
        "phase_evidence": "8.2 correlation + 8.3.1 dependency audit",
        "action": "retained in the baseline; recorded, never dropped here",
    },
    {
        "group": "D",
        "features": ("acc_band_15m_score", "active_categories_15m"),
        "relationship": (
            "share underlying accessibility / service-diversity information; the "
            "15m accessibility bands are nested (5m <= 10m <= 15m)"
        ),
        "phase_evidence": "8.3.1 dependency audit",
        "action": "retained in the baseline; recorded, never dropped here",
    },
)

#: The original Phase 8.1 baseline variant name (always preserved).
BASELINE_VARIANT: str = "baseline"

#: Optional, clearly separated dependency-aware sensitivity variants. Each
#: documents every feature it excludes. They are **disabled by default**; if a
#: variant is run its outputs live in a dedicated ``variants/<name>/`` directory
#: and never overwrite the baseline. No exclusion here is irreversible.
DEPENDENCY_SENSITIVITY_VARIANTS: dict[str, dict[str, Any]] = {
    BASELINE_VARIANT: {
        "profile": PROFILE_INDICATOR,
        "excluded_features": (),
        "rationale": (
            "Original Phase 8.1 11-feature indicator baseline. Authoritative for "
            "this phase; all dependency findings are recorded but no feature is "
            "removed."
        ),
    },
    "no_area_constant_scale_duplicates": {
        "profile": PROFILE_INDICATOR,
        "excluded_features": (
            "intersection_density_per_sqkm",
            "local_network_density_km_per_sqkm",
        ),
        "rationale": (
            "Removes the two per-area density features that are exact "
            "constant-scale transformations of their length/intersection "
            "counters (groups A and B). Sensitivity only: the redundant pair is "
            "retained in the baseline."
        ),
    },
    "no_topology_redundancy": {
        "profile": PROFILE_INDICATOR,
        "excluded_features": ("three_way_plus_pct",),
        "rationale": (
            "Removes one of the two strongly related street-topology shares "
            "(group C). Sensitivity only: both are retained in the baseline."
        ),
    },
    "no_accessibility_overlap": {
        "profile": PROFILE_INDICATOR,
        "excluded_features": ("acc_band_15m_score",),
        "rationale": (
            "Removes one of the two overlapping accessibility features (group D). "
            "Sensitivity only: the nested accessibility bands are retained in the "
            "baseline."
        ),
    },
}

# ---------------------------------------------------------------------------
# Exploratory caveats (must accompany every Phase 8.4 output)
# ---------------------------------------------------------------------------
EXPLORATORY_CAVEATS: dict[str, str] = {
    "global": (
        "These are EXPLORATORY clustering results, not validated final "
        "classifications. Clustering does not eliminate spatial autocorrelation; "
        "spatial stability and validation belong to Phase 8.5."
    ),
    "heliopolis": (
        "Heliopolis has only 140 eligible origins; treat its clusters as "
        "exploratory and do not assume they generalise to larger areas."
    ),
    "nasr_city": (
        "Nasr City isochrone coverage is limited to 250 of 1,045 eligible "
        "origins; accessibility completeness must not be overstated."
    ),
    "obour_city": (
        "Obour City covers only 19 mapped POIs across 3 of 5 categories and the "
        "active boundary is EG1413 only; low observed accessibility cannot be "
        "interpreted as proof of real-world service absence."
    ),
}

#: Documented recommendation-selection rule (never "highest metric wins").
SELECTION_RULE: str = (
    "Candidates are first filtered to feasible partitions: a computable "
    "silhouette, at least `min_cluster_size` samples in every non-noise cluster, "
    "between 2 and `max_interpretable_clusters` clusters, and a noise fraction at "
    "or below `noise_heavy_fraction`. Among feasible candidates the recommended "
    "configuration is the most parsimonious one (fewest clusters) whose silhouette "
    "is within `selection_silhouette_tolerance` of the best observed silhouette; "
    "remaining ties break on higher Calinski-Harabasz, then lower Davies-Bouldin, "
    "then fewer clusters. This is a transparent parsimony convention only: no "
    "candidate is authoritative and the full metric table is always written so a "
    "human can override the recommendation."
)

#: Output directory basename under ``data/processed/ml``.
OUTPUT_SUBDIR: str = "phase8_4"

#: Source-limitation context mirroring the Phase 8.1 ``SOURCE_LIMITATION_CONTEXT``.
CAVEAT_STUDY_AREAS: tuple[str, ...] = ALLOWED_STUDY_AREAS


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class ClusteringError(ValueError):
    """Base class for Phase 8.4 clustering failures."""


class UnknownProfileError(ClusteringError):
    """Raised when an unknown feature profile is requested."""


class UnknownAlgorithmError(ClusteringError):
    """Raised when an unsupported clustering algorithm is requested."""


class UnknownVariantError(ClusteringError):
    """Raised when an unknown feature-dependency variant is requested."""


class PreprocessingError(ClusteringError):
    """Raised when the input matrix cannot be preprocessed safely."""


class InsufficientSamplesError(ClusteringError):
    """Raised when too few origins remain to attempt clustering."""


class InvalidClusterConfigurationError(ClusteringError):
    """Raised when a clustering configuration is structurally impossible."""


class MissingFeatureError(ClusteringError):
    """Raised when a requested feature column is absent from the matrix."""


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ClusteringConfig:
    """Documented, reproducible Phase 8.4 parameters.

    Every field is explicit so a run can be reproduced from its recorded config.
    """

    random_seed: int = DEFAULT_RANDOM_SEED
    k_values: tuple[int, ...] = DEFAULT_K_VALUES
    algorithms: tuple[str, ...] = DEFAULT_ALGORITHMS
    scaler: str = SCALER_STANDARD
    agglomerative_linkage: str = "ward"
    kmeans_n_init: int = 10

    #: Feasibility constraints.
    min_cluster_size: int = 2
    max_interpretable_clusters: int = 5
    min_samples_for_clustering: int = 10
    noise_heavy_fraction: float = 0.3

    #: Recommendation rule.
    selection_silhouette_tolerance: float = 0.02

    #: Optional dependency-aware sensitivity variants (empty => baseline only).
    sensitivity_variants: tuple[str, ...] = ()

    #: DBSCAN parameters (consulted only when ``dbscan`` is in ``algorithms``).
    dbscan_k: int = 4
    dbscan_min_samples: int = 4
    dbscan_eps_percentile: float = 90.0

    def as_dict(self) -> dict[str, Any]:
        """Return the configuration as a JSON-safe mapping."""
        return {
            "random_seed": int(self.random_seed),
            "k_values": [int(k) for k in self.k_values],
            "algorithms": list(self.algorithms),
            "scaler": self.scaler,
            "agglomerative_linkage": self.agglomerative_linkage,
            "kmeans_n_init": int(self.kmeans_n_init),
            "min_cluster_size": int(self.min_cluster_size),
            "max_interpretable_clusters": int(self.max_interpretable_clusters),
            "min_samples_for_clustering": int(self.min_samples_for_clustering),
            "noise_heavy_fraction": float(self.noise_heavy_fraction),
            "selection_silhouette_tolerance": float(self.selection_silhouette_tolerance),
            "sensitivity_variants": list(self.sensitivity_variants),
            "dbscan_k": int(self.dbscan_k),
            "dbscan_min_samples": int(self.dbscan_min_samples),
            "dbscan_eps_percentile": float(self.dbscan_eps_percentile),
        }


DEFAULT_CONFIG = ClusteringConfig()


# ---------------------------------------------------------------------------
# Result containers
# ---------------------------------------------------------------------------
@dataclass
class PreprocessingResult:
    """In-memory, documented preprocessing of one profile matrix."""

    profile: str
    variant: str
    feature_names: tuple[str, ...]
    scaler_name: str
    scaled: pd.DataFrame
    retained_raw: pd.DataFrame
    n_input: int
    n_retained: int
    n_excluded: int
    excluded_rows: list[dict[str, Any]] = field(default_factory=list)
    scaler_stats: dict[str, dict[str, float | None]] = field(default_factory=dict)

    def metadata(self) -> dict[str, Any]:
        """Return the JSON-safe preprocessing metadata payload."""
        return {
            "profile": self.profile,
            "profile_label": PROFILE_LABELS[self.profile],
            "variant": self.variant,
            "feature_names": list(self.feature_names),
            "feature_count": len(self.feature_names),
            "scaler": self.scaler_name,
            "scaler_description": SCALER_DESCRIPTIONS[self.scaler_name],
            "scaling_fitted_on": "the retained origins of this area/profile only",
            "n_input_rows": int(self.n_input),
            "n_retained_rows": int(self.n_retained),
            "n_excluded_rows": int(self.n_excluded),
            "excluded_rows": list(self.excluded_rows),
            "imputation": "none (missing / non-finite rows are excluded and documented, never filled)",
            "scaler_statistics": dict(self.scaler_stats),
            "origin_ids_preserved": True,
        }


@dataclass
class ProfileClusteringResult:
    """Exploratory clustering result for one (study area, profile, variant)."""

    area_id: str
    profile: str
    profile_label: str
    variant: str
    feature_names: tuple[str, ...]
    preprocessing: PreprocessingResult
    candidates: list[dict[str, Any]]
    selection: dict[str, Any]
    recommended: dict[str, Any] | None
    assignment: pd.DataFrame
    cluster_size_summary: pd.DataFrame
    feature_cluster_map: pd.DataFrame
    reproducibility: dict[str, Any]

    def summary_payload(self, config: ClusteringConfig) -> dict[str, Any]:
        """Return the machine-readable JSON summary for this result."""
        return {
            "phase": "8.4",
            "study_area_id": self.area_id,
            "profile": self.profile,
            "profile_label": self.profile_label,
            "variant": self.variant,
            "baseline_preserved": self.variant == BASELINE_VARIANT,
            "feature_names": list(self.feature_names),
            "n_features": len(self.feature_names),
            "n_input_origins": int(self.preprocessing.n_input),
            "n_clustered_origins": int(np.count_nonzero(self.assignment["cluster_label"] != NOISE_LABEL)),
            "n_excluded_origins": int(self.preprocessing.n_excluded),
            "candidate_count": len(self.candidates),
            "feasible_candidate_count": int(
                sum(1 for c in self.candidates if c.get("feasible"))
            ),
            "recommended_configuration": self.recommended,
            "selection_rule": SELECTION_RULE,
            "selection": self.selection,
            "known_feature_dependencies": list(KNOWN_FEATURE_DEPENDENCIES),
            "exploratory_caveats": _caveats_for_area(self.area_id),
            "config": config.as_dict(),
            "reproducibility": self.reproducibility,
            "interpretation": (
                "EXPLORATORY only. Internal metrics describe geometric compactness "
                "of a given partition and are NOT evidence of geographic "
                "independence or scientific validity. Clustering does not remove "
                "spatial autocorrelation (Phase 8.5)."
            ),
        }


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _caveats_for_area(area_id: str) -> dict[str, str]:
    """Return the exploratory caveats that apply to ``area_id``."""
    return {
        "global": EXPLORATORY_CAVEATS["global"],
        "area": EXPLORATORY_CAVEATS.get(area_id, ""),
    }


def _round_or_none(value: Any, digits: int = 6) -> float | None:
    """Return a rounded JSON-safe float, mapping non-finite values to ``None``."""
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
    """Return key software versions for the reproducibility record."""
    versions = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "pandas": pd.__version__,
        "numpy": np.__version__,
    }
    try:  # optional: record scikit-learn when importable
        import sklearn

        versions["scikit-learn"] = sklearn.__version__
    except Exception:  # pragma: no cover - sklearn is a hard dependency of this module
        versions["scikit-learn"] = "unavailable"
    return versions


def build_reproducibility_metadata(config: ClusteringConfig) -> dict[str, Any]:
    """Assemble the reproducibility record embedded in every output payload."""
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "random_seed": int(config.random_seed),
        "software_versions": _software_versions(),
        "inputs": (
            "read-only Phase 8.1 feature matrices "
            "(data/processed/ml/{area}_{profile}_features.csv)"
        ),
        "inputs_modified": False,
    }


# ---------------------------------------------------------------------------
# Profile / feature selection
# ---------------------------------------------------------------------------
def assert_known_profile(profile: str) -> None:
    """Raise ``UnknownProfileError`` unless ``profile`` is a Phase 8.1 profile."""
    if profile not in PROFILE_FEATURES:
        raise UnknownProfileError(
            f"Unknown profile '{profile}'; expected one of {list(PROFILE_FEATURES)}."
        )


def assert_known_algorithm(algorithm: str) -> None:
    """Raise ``UnknownAlgorithmError`` unless ``algorithm`` is supported."""
    if algorithm not in SUPPORTED_ALGORITHMS:
        raise UnknownAlgorithmError(
            f"Unsupported algorithm '{algorithm}'; expected one of "
            f"{list(SUPPORTED_ALGORITHMS)}."
        )


def variant_feature_list(profile: str, variant: str = BASELINE_VARIANT) -> tuple[str, ...]:
    """Return the feature tuple for one profile / dependency variant.

    The Phase 8.1 baseline is always the full profile feature list; a sensitivity
    variant removes exactly the features it documents and nothing else.
    """
    assert_known_profile(profile)
    if variant not in DEPENDENCY_SENSITIVITY_VARIANTS:
        raise UnknownVariantError(
            f"Unknown dependency variant '{variant}'; expected one of "
            f"{list(DEPENDENCY_SENSITIVITY_VARIANTS)}."
        )
    spec = DEPENDENCY_SENSITIVITY_VARIANTS[variant]
    base = PROFILE_FEATURES[profile]
    if variant == BASELINE_VARIANT:
        return tuple(base)
    if spec["profile"] != profile:
        raise UnknownVariantError(
            f"Variant '{variant}' is defined for profile '{spec['profile']}', "
            f"not '{profile}'."
        )
    excluded = set(spec["excluded_features"])
    unknown = excluded - set(base)
    if unknown:
        raise UnknownVariantError(
            f"Variant '{variant}' excludes feature(s) absent from profile "
            f"'{profile}': {sorted(unknown)}."
        )
    remaining = tuple(f for f in base if f not in excluded)
    if len(remaining) < 2:
        raise UnknownVariantError(
            f"Variant '{variant}' would leave fewer than two features for profile "
            f"'{profile}'."
        )
    return remaining


def select_profile_features(df: pd.DataFrame, profile: str) -> pd.DataFrame:
    """Return ``origin_id`` + profile feature columns (no mutation)."""
    assert_known_profile(profile)
    features = PROFILE_FEATURES[profile]
    validate_required_columns(df, [ORIGIN_ID, *features], f"{profile}_features")
    return df[[ORIGIN_ID, *features]].copy()


# ---------------------------------------------------------------------------
# Scaling availability + scaler construction
# ---------------------------------------------------------------------------
def check_scaler_availability() -> dict[str, bool]:
    """Return which documented scalers are importable in this environment.

    Scaling strategy is only compared when the transformer is already available;
    no dependency is installed by this module.
    """
    availability: dict[str, bool] = {}
    try:
        from sklearn.preprocessing import StandardScaler  # noqa: F401

        availability[SCALER_STANDARD] = True
    except Exception:  # pragma: no cover
        availability[SCALER_STANDARD] = False
    try:
        from sklearn.preprocessing import RobustScaler  # noqa: F401

        availability[SCALER_ROBUST] = True
    except Exception:  # pragma: no cover
        availability[SCALER_ROBUST] = False
    return availability


def available_scalers() -> tuple[str, ...]:
    """Return the documented scalers actually available in this environment."""
    availability = check_scaler_availability()
    return tuple(name for name in SUPPORTED_SCALERS if availability.get(name))


def _make_scaler(name: str) -> Any:
    """Instantiate a documented scaler, raising if it is unavailable."""
    if name == SCALER_STANDARD:
        from sklearn.preprocessing import StandardScaler

        return StandardScaler()
    if name == SCALER_ROBUST:
        from sklearn.preprocessing import RobustScaler

        return RobustScaler()
    raise PreprocessingError(
        f"Unknown scaler '{name}'; expected one of {list(SUPPORTED_SCALERS)}."
    )


# ---------------------------------------------------------------------------
# Preprocessing
# ---------------------------------------------------------------------------
def detect_unprocessable_rows(
    df: pd.DataFrame, features: tuple[str, ...], profile: str
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Return ``(keep_mask, excluded_records)`` for one profile matrix.

    A row is excluded when any selected feature is missing (NaN) or non-finite
    (+/-inf). Exclusions are always enumerated with an explicit reason; nothing is
    imputed.
    """
    values = df[list(features)].to_numpy(dtype="float64", copy=False)
    missing_mask = np.isnan(values)
    infinite_mask = np.isinf(values)
    bad_rows = missing_mask.any(axis=1) | infinite_mask.any(axis=1)
    keep_mask = ~bad_rows

    records: list[dict[str, Any]] = []
    bad_idx = np.nonzero(bad_rows)[0]
    for i in bad_idx:
        missing_cols = [features[j] for j in np.nonzero(missing_mask[i])[0]]
        infinite_cols = [features[j] for j in np.nonzero(infinite_mask[i])[0]]
        reasons: list[str] = []
        if missing_cols:
            reasons.append(f"missing value(s) in {missing_cols}")
        if infinite_cols:
            reasons.append(f"non-finite (infinite) value(s) in {infinite_cols}")
        records.append(
            {
                "origin_id": str(df.iloc[i][ORIGIN_ID]),
                "profile": profile,
                "reason": "; ".join(reasons),
                "action": "excluded from clustering (documented, not imputed)",
            }
        )
    return keep_mask, records


def preprocess_profile(
    df: pd.DataFrame,
    profile: str,
    config: ClusteringConfig = DEFAULT_CONFIG,
    *,
    variant: str = BASELINE_VARIANT,
) -> PreprocessingResult:
    """Validate, gate and scale one profile matrix; never mutate the input.

    Steps: select the profile features (baseline or documented variant), validate
    columns / uniqueness / forbidden columns / numeric dtypes, enumerate
    unprocessable rows (missing or non-finite), fit the documented scaler on the
    *retained* origins only, and return the scaled matrix with origin ids intact.
    """
    assert_known_profile(profile)
    features = variant_feature_list(profile, variant)
    table = f"{profile}_features"

    validate_required_columns(df, [ORIGIN_ID, *features], table)
    assert_unique_origin_ids(df, table)
    assert_no_forbidden_columns(list(features), profile)

    non_numeric = [c for c in features if not pd.api.types.is_numeric_dtype(df[c])]
    if non_numeric:
        raise PreprocessingError(
            f"Table '{table}' contains non-numeric feature column(s): {non_numeric}."
        )

    keep_mask, excluded = detect_unprocessable_rows(df, features, profile)
    retained = df.loc[keep_mask, [ORIGIN_ID, *features]].reset_index(drop=True)
    if len(retained) == 0:
        raise InsufficientSamplesError(
            f"{table}: no processable origins remain after excluding "
            f"{len(excluded)} row(s) with missing / non-finite feature values."
        )

    scaler = _make_scaler(config.scaler)
    raw_values = retained[list(features)].to_numpy(dtype="float64", copy=True)
    scaled_values = scaler.fit_transform(raw_values)
    scaled = pd.DataFrame(scaled_values, columns=list(features))
    scaled.insert(0, ORIGIN_ID, retained[ORIGIN_ID].to_numpy())

    scaler_stats = _scaler_statistics(scaler, features, config.scaler)

    return PreprocessingResult(
        profile=profile,
        variant=variant,
        feature_names=features,
        scaler_name=config.scaler,
        scaled=scaled,
        retained_raw=retained,
        n_input=int(len(df)),
        n_retained=int(len(retained)),
        n_excluded=int(len(excluded)),
        excluded_rows=excluded,
        scaler_stats=scaler_stats,
    )


def _scaler_statistics(
    scaler: Any, features: tuple[str, ...], scaler_name: str
) -> dict[str, dict[str, float | None]]:
    """Return per-feature fitted centre/scale statistics for the record."""
    stats: dict[str, dict[str, float | None]] = {}
    if scaler_name == SCALER_STANDARD:
        centres = getattr(scaler, "mean_", [None] * len(features))
        scales = getattr(scaler, "scale_", [None] * len(features))
        centre_key, scale_key = "mean", "std"
    else:
        centres = getattr(scaler, "center_", [None] * len(features))
        scales = getattr(scaler, "scale_", [None] * len(features))
        centre_key, scale_key = "median", "iqr"
    for i, f in enumerate(features):
        stats[f] = {
            centre_key: _round_or_none(centres[i]) if i < len(centres) else None,
            scale_key: _round_or_none(scales[i]) if i < len(scales) else None,
        }
    return stats


# ---------------------------------------------------------------------------
# Algorithm fitting
# ---------------------------------------------------------------------------
def estimate_dbscan_eps(X: np.ndarray, k: int, percentile: float) -> float:
    """Data-driven DBSCAN ``eps`` from the k-nearest-neighbour distance elbow.

    Documented heuristic only. DBSCAN is opt-in precisely because no single
    ``eps`` is authoritative for these datasets.
    """
    from sklearn.neighbors import NearestNeighbors

    k = max(2, int(k))
    if X.shape[0] <= k:
        raise InsufficientSamplesError(
            f"DBSCAN eps estimation needs more than {k} samples; got {X.shape[0]}."
        )
    nn = NearestNeighbors(n_neighbors=k).fit(X)
    distances, _ = nn.kneighbors(X)
    kth = distances[:, -1]
    return float(np.percentile(kth, float(percentile)))


def fit_candidate_labels(
    algorithm: str,
    X: np.ndarray,
    config: ClusteringConfig,
    *,
    n_clusters: int | None = None,
) -> np.ndarray:
    """Fit one clustering configuration and return integer labels.

    Raises :class:`InvalidClusterConfigurationError` for structurally impossible
    requests (e.g. ``k >= n_samples``) rather than silently degrading.
    """
    assert_known_algorithm(algorithm)
    X = np.asarray(X, dtype="float64")
    n = int(X.shape[0])

    if algorithm == ALGORITHM_KMEANS:
        from sklearn.cluster import KMeans

        if n_clusters is None:
            raise InvalidClusterConfigurationError("K-Means requires a cluster count.")
        if n_clusters < 2 or n_clusters >= n:
            raise InvalidClusterConfigurationError(
                f"K-Means k={n_clusters} is invalid for n={n} samples "
                "(requires 2 <= k < n)."
            )
        model = KMeans(
            n_clusters=int(n_clusters),
            random_state=int(config.random_seed),
            n_init=int(config.kmeans_n_init),
        )
        return np.asarray(model.fit_predict(X), dtype=int)

    if algorithm == ALGORITHM_AGGLOMERATIVE:
        from sklearn.cluster import AgglomerativeClustering

        if n_clusters is None:
            raise InvalidClusterConfigurationError(
                "Agglomerative clustering requires a cluster count."
            )
        if n_clusters < 2 or n_clusters >= n:
            raise InvalidClusterConfigurationError(
                f"Agglomerative k={n_clusters} is invalid for n={n} samples "
                "(requires 2 <= k < n)."
            )
        model = AgglomerativeClustering(
            n_clusters=int(n_clusters), linkage=config.agglomerative_linkage
        )
        return np.asarray(model.fit_predict(X), dtype=int)

    if algorithm == ALGORITHM_DBSCAN:
        from sklearn.cluster import DBSCAN

        eps = estimate_dbscan_eps(X, config.dbscan_k, config.dbscan_eps_percentile)
        model = DBSCAN(eps=eps, min_samples=int(config.dbscan_min_samples))
        return np.asarray(model.fit_predict(X), dtype=int)

    raise UnknownAlgorithmError(f"Unsupported algorithm '{algorithm}'.")


# ---------------------------------------------------------------------------
# Internal evaluation
# ---------------------------------------------------------------------------
def evaluate_labels(labels: np.ndarray, X: np.ndarray) -> dict[str, Any]:
    """Compute internal metrics for one partition, degrading safely.

    Returns cluster count, size distribution, minimum cluster size, noise count
    and the internal metrics where they are mathematically defined. Invalid
    configurations (one cluster, all-singletons, empty clusters, insufficient
    samples) are reported with an explicit ``invalid_reason`` rather than raising.
    """
    labels = np.asarray(labels, dtype=int)
    X = np.asarray(X, dtype="float64")
    n = int(labels.size)

    noise_mask = labels == NOISE_LABEL
    n_noise = int(noise_mask.sum())
    kept_labels = labels[~noise_mask]
    n_kept = int(kept_labels.size)

    unique = np.unique(kept_labels)
    n_clusters = int(unique.size)
    sizes = {int(c): int(np.count_nonzero(kept_labels == c)) for c in unique}
    min_size = int(min(sizes.values())) if sizes else 0
    max_size = int(max(sizes.values())) if sizes else 0

    record: dict[str, Any] = {
        "n_samples": n,
        "n_clustered": n_kept,
        "n_noise": n_noise,
        "noise_fraction": _round_or_none(n_noise / n) if n else None,
        "n_clusters": n_clusters,
        "cluster_sizes": {str(k): v for k, v in sorted(sizes.items())},
        "min_cluster_size": min_size,
        "max_cluster_size": max_size,
        "silhouette": None,
        "calinski_harabasz": None,
        "davies_bouldin": None,
        "metric_notes": [],
        "valid": True,
        "invalid_reason": None,
    }

    if n == 0:
        record["valid"] = False
        record["invalid_reason"] = "no samples to cluster"
        return record
    if n_clusters < 2:
        record["valid"] = False
        record["invalid_reason"] = "fewer than two non-noise clusters"
        return record
    if n_kept < 2 or n_clusters >= n_kept:
        record["valid"] = False
        record["invalid_reason"] = "degenerate partition (every sample is its own cluster)"
        return record

    X_kept = X[~noise_mask]
    record.update(_internal_metrics(X_kept, kept_labels, n_clusters))
    return record


def _internal_metrics(
    X_kept: np.ndarray, kept_labels: np.ndarray, n_clusters: int
) -> dict[str, Any]:
    """Compute silhouette / Calinski-Harabasz / Davies-Bouldin defensively."""
    from sklearn import metrics as sk_metrics

    out: dict[str, Any] = {
        "silhouette": None,
        "calinski_harabasz": None,
        "davies_bouldin": None,
        "metric_notes": [],
    }
    try:
        out["silhouette"] = _round_or_none(sk_metrics.silhouette_score(X_kept, kept_labels))
    except Exception as exc:  # pragma: no cover - defensive
        out["metric_notes"].append(f"silhouette unavailable: {exc}")
    try:
        out["calinski_harabasz"] = _round_or_none(
            sk_metrics.calinski_harabasz_score(X_kept, kept_labels)
        )
    except Exception as exc:  # pragma: no cover - defensive
        out["metric_notes"].append(f"calinski_harabasz unavailable: {exc}")
    if n_clusters >= 2:
        try:
            out["davies_bouldin"] = _round_or_none(
                sk_metrics.davies_bouldin_score(X_kept, kept_labels)
            )
        except Exception as exc:  # pragma: no cover - defensive
            out["metric_notes"].append(f"davies_bouldin unavailable: {exc}")
    return out


# ---------------------------------------------------------------------------
# Candidate evaluation
# ---------------------------------------------------------------------------
def candidate_is_feasible(record: Mapping[str, Any], config: ClusteringConfig) -> bool:
    """Return True when a candidate satisfies every documented feasibility gate."""
    if not record.get("valid"):
        return False
    n_clusters = int(record.get("n_clusters", 0))
    if n_clusters < 2 or n_clusters > int(config.max_interpretable_clusters):
        return False
    if int(record.get("min_cluster_size", 0)) < int(config.min_cluster_size):
        return False
    noise_fraction = record.get("noise_fraction")
    if noise_fraction is not None and noise_fraction > float(config.noise_heavy_fraction):
        return False
    if record.get("silhouette") is None:
        return False
    return True


def evaluate_candidate_configs(
    X: np.ndarray, config: ClusteringConfig = DEFAULT_CONFIG
) -> list[dict[str, Any]]:
    """Evaluate every candidate algorithm / cluster-count configuration.

    Structurally invalid requests and degenerate partitions are recorded with an
    explicit reason and ``valid=False`` rather than raising, so one bad candidate
    never aborts the run.
    """
    X = np.asarray(X, dtype="float64")
    n = int(X.shape[0])
    records: list[dict[str, Any]] = []

    for algorithm in config.algorithms:
        assert_known_algorithm(algorithm)
        if algorithm == ALGORITHM_DBSCAN:
            records.append(_evaluate_one(algorithm, None, X, config))
            continue
        for k in config.k_values:
            records.append(_evaluate_one(algorithm, int(k), X, config))
    return records


def _evaluate_one(
    algorithm: str,
    n_clusters: int | None,
    X: np.ndarray,
    config: ClusteringConfig,
) -> dict[str, Any]:
    """Fit + evaluate a single configuration, capturing failures as records."""
    base: dict[str, Any] = {
        "algorithm": algorithm,
        "n_clusters_param": n_clusters,
        "n_clusters": None,
        "n_samples": int(X.shape[0]),
        "n_noise": None,
        "noise_fraction": None,
        "min_cluster_size": None,
        "max_cluster_size": None,
        "cluster_sizes": {},
        "silhouette": None,
        "calinski_harabasz": None,
        "davies_bouldin": None,
        "metric_notes": [],
        "valid": False,
        "invalid_reason": None,
        "feasible": False,
        "random_seed": int(config.random_seed),
    }
    try:
        labels = fit_candidate_labels(algorithm, X, config, n_clusters=n_clusters)
    except (InvalidClusterConfigurationError, InsufficientSamplesError) as exc:
        base["invalid_reason"] = str(exc)
        return base
    except Exception as exc:  # pragma: no cover - defensive
        base["invalid_reason"] = f"fitting failed: {exc}"
        return base

    metrics = evaluate_labels(labels, X)
    base.update(
        {
            "n_clusters": metrics["n_clusters"],
            "n_noise": metrics["n_noise"],
            "noise_fraction": metrics["noise_fraction"],
            "min_cluster_size": metrics["min_cluster_size"],
            "max_cluster_size": metrics["max_cluster_size"],
            "cluster_sizes": metrics["cluster_sizes"],
            "silhouette": metrics["silhouette"],
            "calinski_harabasz": metrics["calinski_harabasz"],
            "davies_bouldin": metrics["davies_bouldin"],
            "metric_notes": metrics["metric_notes"],
            "valid": metrics["valid"],
            "invalid_reason": metrics["invalid_reason"],
        }
    )
    base["feasible"] = candidate_is_feasible(base, config)
    base["_labels"] = labels  # internal only; stripped before serialisation
    return base


# ---------------------------------------------------------------------------
# Recommendation
# ---------------------------------------------------------------------------
def select_configuration(
    candidates: list[dict[str, Any]], config: ClusteringConfig = DEFAULT_CONFIG
) -> dict[str, Any]:
    """Choose a *recommended* configuration using the documented parsimony rule.

    Never selects solely on the highest internal metric: candidates are first
    filtered to feasible partitions, then the most parsimonious cluster count
    within ``selection_silhouette_tolerance`` of the best silhouette is preferred.
    The full ranking is returned for transparency.
    """
    feasible = [c for c in candidates if c.get("feasible")]
    if not feasible:
        return {
            "recommended": None,
            "feasible_count": 0,
            "ranking": [],
            "rule": SELECTION_RULE,
            "rationale": (
                "No feasible configuration satisfied the documented constraints "
                "(cluster count, minimum cluster size, noise fraction, "
                "computable silhouette). No recommendation is made."
            ),
        }

    best_silhouette = max(float(c["silhouette"]) for c in feasible)
    tolerance = float(config.selection_silhouette_tolerance)
    within = [
        c for c in feasible if float(c["silhouette"]) >= best_silhouette - tolerance
    ]

    def _rank_key(c: Mapping[str, Any]) -> tuple:
        return (
            int(c["n_clusters"]),  # parsimony first
            -float(c["silhouette"]),  # then best silhouette
            -float(c["calinski_harabasz"]) if c.get("calinski_harabasz") is not None else 0.0,
            float(c["davies_bouldin"]) if c.get("davies_bouldin") is not None else math.inf,
        )

    ranking = sorted(within, key=_rank_key)
    chosen = ranking[0]
    rationale = (
        f"{len(feasible)} feasible candidate(s); best silhouette={best_silhouette:.6f}; "
        f"{len(within)} within tolerance +/-{tolerance:.6f}. Recommended the most "
        f"parsimonious of these (n_clusters={chosen['n_clusters']}, "
        f"algorithm={chosen['algorithm']}). This is a transparent convention, not "
        "evidence of validity."
    )
    return {
        "recommended": _public_candidate(chosen),
        "feasible_count": len(feasible),
        "best_silhouette": _round_or_none(best_silhouette),
        "within_tolerance_count": len(within),
        "ranking": [_public_candidate(c) for c in ranking],
        "rule": SELECTION_RULE,
        "rationale": rationale,
    }


def _public_candidate(record: Mapping[str, Any]) -> dict[str, Any]:
    """Return a serialisable copy of a candidate record (no in-memory labels)."""
    return {k: v for k, v in record.items() if not str(k).startswith("_")}


# ---------------------------------------------------------------------------
# Output builders
# ---------------------------------------------------------------------------
def build_assignment_frame(origin_ids: np.ndarray, labels: np.ndarray) -> pd.DataFrame:
    """Return ``origin_id`` + ``cluster_label`` with exact row-to-origin order."""
    origin_ids = np.asarray(origin_ids)
    labels = np.asarray(labels, dtype=int)
    if origin_ids.shape[0] != labels.shape[0]:
        raise ClusteringError(
            "Origin-id and label arrays have different lengths; row-to-origin "
            "correspondence cannot be guaranteed."
        )
    return pd.DataFrame(
        {
            ORIGIN_ID: origin_ids.astype(str),
            "cluster_label": labels,
            "is_noise": labels == NOISE_LABEL,
        }
    )


def build_cluster_size_summary(assignment: pd.DataFrame) -> pd.DataFrame:
    """Return cluster-size counts (noise included as its own row).

    Each origin in ``assignment`` is counted exactly once: ``n_origins`` is the
    number of *rows* in the cluster (``len(group)``), not the underlying array
    element count. ``fraction`` divides that row count by the total number of
    rows in ``assignment`` (``len(assignment)``), so the fractions of all rows —
    regular clusters and the noise row — sum to exactly 1.0 (up to the reported
    rounding). Noise (``cluster_label == NOISE_LABEL``) is reported as its own
    row and never merged into a regular cluster.
    """
    total = len(assignment)
    grouped = assignment.groupby("cluster_label", sort=True)
    rows = [
        {
            "cluster_label": int(label),
            "is_noise": int(label) == NOISE_LABEL,
            "n_origins": int(len(group)),
            "fraction": _round_or_none(len(group) / total),
        }
        for label, group in grouped
    ]
    return pd.DataFrame(rows)


def build_feature_cluster_map(
    retained_raw: pd.DataFrame,
    scaled: pd.DataFrame,
    labels: np.ndarray,
    features: tuple[str, ...],
    profile: str,
) -> pd.DataFrame:
    """Map every clustering input feature to each cluster's mean/spread.

    Reports both raw and scaled per-cluster statistics so the (scaled) clustering
    inputs can be traced back to interpretable values. Rows preserve the exact
    row alignment between the retained raw matrix and the scaled matrix.
    """
    labels = np.asarray(labels, dtype=int)
    n = int(labels.size)
    raw = retained_raw[list(features)].to_numpy(dtype="float64")
    scaled_values = scaled[list(features)].to_numpy(dtype="float64")
    if raw.shape[0] != n or scaled_values.shape[0] != n:
        raise ClusteringError(
            "Feature-cluster mapping requires aligned raw, scaled and label arrays."
        )

    rows: list[dict[str, Any]] = []
    for cluster in sorted(set(int(x) for x in labels)):
        mask = labels == cluster
        n_cluster = int(mask.sum())
        for j, feature in enumerate(features):
            raw_col = raw[mask, j]
            scaled_col = scaled_values[mask, j]
            rows.append(
                {
                    "profile": profile,
                    "feature": feature,
                    "cluster_label": cluster,
                    "is_noise": cluster == NOISE_LABEL,
                    "n_origins": n_cluster,
                    "mean_raw": _round_or_none(np.mean(raw_col)) if n_cluster else None,
                    "std_raw": _round_or_none(np.std(raw_col, ddof=1))
                    if n_cluster > 1
                    else None,
                    "mean_scaled": _round_or_none(np.mean(scaled_col)) if n_cluster else None,
                    "std_scaled": _round_or_none(np.std(scaled_col, ddof=1))
                    if n_cluster > 1
                    else None,
                }
            )
    return pd.DataFrame(rows)


def _candidate_metrics_frame(candidates: list[dict[str, Any]]) -> pd.DataFrame:
    """Flatten the candidate records into a metrics CSV frame."""
    rows: list[dict[str, Any]] = []
    for c in candidates:
        rows.append(
            {
                "algorithm": c.get("algorithm"),
                "n_clusters_param": c.get("n_clusters_param"),
                "n_clusters": c.get("n_clusters"),
                "n_samples": c.get("n_samples"),
                "n_noise": c.get("n_noise"),
                "noise_fraction": c.get("noise_fraction"),
                "min_cluster_size": c.get("min_cluster_size"),
                "max_cluster_size": c.get("max_cluster_size"),
                "silhouette": c.get("silhouette"),
                "calinski_harabasz": c.get("calinski_harabasz"),
                "davies_bouldin": c.get("davies_bouldin"),
                "valid": c.get("valid"),
                "feasible": c.get("feasible"),
                "invalid_reason": c.get("invalid_reason"),
                "metric_notes": "; ".join(c.get("metric_notes", [])),
                "random_seed": c.get("random_seed"),
            }
        )
    return pd.DataFrame(rows)


def _feature_cluster_input_map(features: tuple[str, ...], profile: str) -> pd.DataFrame:
    """Return the explicit feature-to-cluster input mapping (feature inventory)."""
    return pd.DataFrame(
        {
            "profile": profile,
            "feature": list(features),
            "is_clustering_input": True,
            "is_baseline_feature": [f in PROFILE_FEATURES[profile] for f in features],
        }
    )


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def run_profile_clustering(
    area_id: str,
    profile: str,
    df: pd.DataFrame,
    config: ClusteringConfig = DEFAULT_CONFIG,
    *,
    variant: str = BASELINE_VARIANT,
) -> ProfileClusteringResult:
    """Run exploratory clustering for one (study area, profile, variant).

    Loads nothing from disk; operates on the passed Phase 8.1 matrix only. The
    caller is responsible for having loaded the *correct* area/profile matrix.
    """
    assert_allowed_area(area_id)
    assert_known_profile(profile)

    preprocessing = preprocess_profile(df, profile, config, variant=variant)
    n_retained = preprocessing.n_retained
    if n_retained < int(config.min_samples_for_clustering):
        raise InsufficientSamplesError(
            f"{area_id}/{profile}: only {n_retained} processable origin(s); "
            f"minimum is {config.min_samples_for_clustering}."
        )

    X = preprocessing.scaled[list(preprocessing.feature_names)].to_numpy(dtype="float64")
    candidates = evaluate_candidate_configs(X, config)
    selection = select_configuration(candidates, config)
    recommended = selection["recommended"]

    if recommended is None:
        assignment = build_assignment_frame(
            preprocessing.scaled[ORIGIN_ID].to_numpy(),
            np.full(n_retained, NOISE_LABEL, dtype=int),
        )
        feature_cluster_map = build_feature_cluster_map(
            preprocessing.retained_raw,
            preprocessing.scaled,
            assignment["cluster_label"].to_numpy(),
            preprocessing.feature_names,
            profile,
        )
    else:
        labels = fit_candidate_labels(
            recommended["algorithm"],
            X,
            config,
            n_clusters=recommended["n_clusters_param"],
        )
        assignment = build_assignment_frame(
            preprocessing.scaled[ORIGIN_ID].to_numpy(), labels
        )
        feature_cluster_map = build_feature_cluster_map(
            preprocessing.retained_raw,
            preprocessing.scaled,
            labels,
            preprocessing.feature_names,
            profile,
        )

    size_summary = build_cluster_size_summary(assignment)

    return ProfileClusteringResult(
        area_id=area_id,
        profile=profile,
        profile_label=PROFILE_LABELS[profile],
        variant=variant,
        feature_names=preprocessing.feature_names,
        preprocessing=preprocessing,
        candidates=candidates,
        selection=selection,
        recommended=recommended,
        assignment=assignment,
        cluster_size_summary=size_summary,
        feature_cluster_map=feature_cluster_map,
        reproducibility=build_reproducibility_metadata(config),
    )


# ---------------------------------------------------------------------------
# Output writing
# ---------------------------------------------------------------------------
def resolve_clustering_output_dir(root: Path | None = None) -> Path:
    """Return the dedicated Phase 8.4 output directory (no I/O)."""
    from geospatial.config.loader import get_project_root

    return (root or get_project_root()) / "data" / "processed" / "ml" / OUTPUT_SUBDIR


def write_profile_outputs(
    result: ProfileClusteringResult,
    config: ClusteringConfig,
    out_dir: Path,
) -> dict[str, Path]:
    """Write one (area, profile, variant) result; never touches source data.

    Baseline outputs are written to ``<out_dir>/<area>/<profile_label>/``; any
    sensitivity variant is written to ``.../variants/<variant>/`` so it can never
    overwrite the preserved baseline.
    """
    assert_allowed_area(result.area_id)
    base = out_dir / result.area_id / result.profile_label
    if result.variant == BASELINE_VARIANT:
        profile_dir = base
        stem = f"{result.area_id}_{result.profile_label}"
    else:
        profile_dir = base / "variants" / result.variant
        stem = f"{result.area_id}_{result.profile_label}_{result.variant}"
    profile_dir.mkdir(parents=True, exist_ok=True)

    paths = {
        "clusters": profile_dir / f"{stem}_clusters.csv",
        "candidate_metrics": profile_dir / f"{stem}_candidate_metrics.csv",
        "cluster_size_summary": profile_dir / f"{stem}_cluster_size_summary.csv",
        "feature_cluster_map": profile_dir / f"{stem}_feature_cluster_map.csv",
        "feature_input_map": profile_dir / f"{stem}_feature_input_map.csv",
        "preprocessing": profile_dir / f"{stem}_preprocessing.json",
        "selection": profile_dir / f"{stem}_selection.json",
        "summary": profile_dir / f"{stem}_summary.json",
    }

    result.assignment.to_csv(paths["clusters"], index=False)
    _candidate_metrics_frame(result.candidates).to_csv(
        paths["candidate_metrics"], index=False
    )
    result.cluster_size_summary.to_csv(paths["cluster_size_summary"], index=False)
    result.feature_cluster_map.to_csv(paths["feature_cluster_map"], index=False)
    _feature_cluster_input_map(result.feature_names, result.profile).to_csv(
        paths["feature_input_map"], index=False
    )
    paths["preprocessing"].write_text(
        json.dumps(result.preprocessing.metadata(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    paths["selection"].write_text(
        json.dumps(
            {
                "phase": "8.4",
                "study_area_id": result.area_id,
                "profile": result.profile,
                "profile_label": result.profile_label,
                "variant": result.variant,
                "feature_names": list(result.feature_names),
                "selection": result.selection,
                "recommended_configuration": result.recommended,
                "candidate_metrics": [_public_candidate(c) for c in result.candidates],
                "random_seed": int(config.random_seed),
                "reproducibility": result.reproducibility,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    paths["summary"].write_text(
        json.dumps(result.summary_payload(config), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return paths


def write_cross_area_summary(
    area_summaries: list[dict[str, Any]],
    config: ClusteringConfig,
    out_dir: Path,
) -> Path:
    """Write the cross-area machine-readable Phase 8.4 summary (descriptive only)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "phase": "8.4",
        "phase_title": "Exploratory unsupervised clustering (dimension & indicator profiles)",
        "profile_separation": (
            "Dimension-level and indicator-level profiles are clustered "
            "independently; study areas are never combined."
        ),
        "scaling": {
            "default": config.scaler,
            "documented_alternatives": list(SUPPORTED_SCALERS),
            "description": SCALER_DESCRIPTIONS,
        },
        "algorithms": {
            "default": list(DEFAULT_ALGORITHMS),
            "supported": list(SUPPORTED_ALGORITHMS),
            "note": (
                "DBSCAN is supported but opt-in: its eps/min_samples cannot be "
                "set for these datasets without arbitrary assumptions."
            ),
        },
        "candidate_k_values": [int(k) for k in config.k_values],
        "selection_rule": SELECTION_RULE,
        "known_feature_dependencies": list(KNOWN_FEATURE_DEPENDENCIES),
        "dependency_sensitivity_variants": {
            name: {
                "profile": spec["profile"],
                "excluded_features": list(spec["excluded_features"]),
                "rationale": spec["rationale"],
            }
            for name, spec in DEPENDENCY_SENSITIVITY_VARIANTS.items()
        },
        "exploratory_caveats": dict(EXPLORATORY_CAVEATS),
        "spatial_note": (
            "Clustering does not eliminate spatial autocorrelation. Spatial "
            "stability and validation belong to Phase 8.5."
        ),
        "config": config.as_dict(),
        "reproducibility": build_reproducibility_metadata(config),
        "areas": list(area_summaries),
    }
    path = out_dir / "phase8_4_summary.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def load_profile_cohort_ids(
    area_id: str, profile: str, root: Path | None = None
) -> set[str]:
    """Return the Phase 8.1 profile cohort ids from the feature metadata.

    Informational only: used to cross-check that a loaded profile matrix contains
    exactly the origins the Phase 8.1 gate marked as included in that profile.
    """
    assert_allowed_area(area_id)
    assert_known_profile(profile)
    from geospatial.clustering.feature_quality import resolve_area_feature_paths

    paths = resolve_area_feature_paths(area_id, root)
    metadata = pd.read_csv(paths["feature_metadata"])
    column = (
        "included_in_dimension_matrix"
        if profile == PROFILE_DIMENSION
        else "included_in_indicator_matrix"
    )
    if column not in metadata.columns:
        raise PreprocessingError(
            f"{area_id}: feature metadata is missing cohort column '{column}'."
        )
    included = metadata[column].astype("string").str.strip().str.lower().isin(
        {"true", "1", "yes", "y", "t"}
    )
    return set(metadata.loc[included, ORIGIN_ID].astype(str))


def _cohort_check(area_id: str, profile: str, origin_ids: set[str], root: Path | None) -> dict[str, Any]:
    """Cross-check a profile matrix against the Phase 8.1 metadata cohort (safe)."""
    try:
        cohort = load_profile_cohort_ids(area_id, profile, root)
    except (FileNotFoundError, PreprocessingError):
        return {"available": False, "reason": "feature metadata not available"}
    extra = sorted(origin_ids - cohort)
    missing = sorted(cohort - origin_ids)
    return {
        "available": True,
        "matrix_origins": len(origin_ids),
        "metadata_cohort_origins": len(cohort),
        "matched": origin_ids == cohort,
        "unexpected_origins": len(extra),
        "unexpected_origin_sample": extra[:10],
        "missing_from_matrix": len(missing),
        "missing_origin_sample": missing[:10],
    }


def run_phase8_4(
    areas: tuple[str, ...] = ALLOWED_STUDY_AREAS,
    root: Path | None = None,
    config: ClusteringConfig = DEFAULT_CONFIG,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Run the Phase 8.4 exploratory clustering pipeline for the given areas.

    For each area and each Phase 8.1 profile (dimension / indicator) the baseline
    clustering is computed and written, plus any enabled sensitivity variants in
    their own separated directory. Returns a mapping with the output directory,
    the per-area/profile results and the cross-area summary payload.
    """
    from geospatial.config.loader import get_project_root

    project_root = root or get_project_root()
    for area in areas:
        assert_allowed_area(area)

    out_dir = output_dir or resolve_clustering_output_dir(project_root)
    out_dir.mkdir(parents=True, exist_ok=True)

    results: list[ProfileClusteringResult] = []
    area_summaries: list[dict[str, Any]] = []

    for area in areas:
        area_entry: dict[str, Any] = {
            "study_area_id": area,
            "profiles": {},
            "exploratory_caveats": _caveats_for_area(area),
        }
        for profile in (PROFILE_DIMENSION, PROFILE_INDICATOR):
            df = load_profile_features(area, profile, project_root)
            cohort = _cohort_check(area, profile, set(df[ORIGIN_ID].astype(str)), project_root)

            variants = [BASELINE_VARIANT]
            for name in config.sensitivity_variants:
                spec = DEPENDENCY_SENSITIVITY_VARIANTS.get(name)
                if spec is None or spec["profile"] != profile:
                    # A variant is only meaningful for its own profile; it is never
                    # applied to the other profile.
                    continue
                variants.append(name)
            profile_entries: list[dict[str, Any]] = []
            for variant in variants:
                result = run_profile_clustering(area, profile, df, config, variant=variant)
                write_profile_outputs(result, config, out_dir)
                results.append(result)
                profile_entries.append(
                    {
                        "variant": variant,
                        "feature_names": list(result.feature_names),
                        "n_clustered_origins": int(
                            np.count_nonzero(result.assignment["cluster_label"] != NOISE_LABEL)
                        ),
                        "n_excluded_origins": int(result.preprocessing.n_excluded),
                        "recommended_configuration": result.recommended,
                        "feasible_candidate_count": int(
                            sum(1 for c in result.candidates if c.get("feasible"))
                        ),
                    }
                )
            area_entry["profiles"][PROFILE_LABELS[profile]] = {
                "profile": profile,
                "cohort_check": cohort,
                "variants": profile_entries,
            }
        area_summaries.append(area_entry)

    summary_path = write_cross_area_summary(area_summaries, config, out_dir)
    return {
        "phase": "8.4",
        "output_dir": out_dir,
        "summary_path": summary_path,
        "results": results,
        "area_summaries": area_summaries,
        "config": config.as_dict(),
    }


__all__ = [
    # profiles
    "PROFILE_DIMENSION",
    "PROFILE_INDICATOR",
    "PROFILE_FEATURES",
    "PROFILE_LABELS",
    # scaling
    "SCALER_STANDARD",
    "SCALER_ROBUST",
    "SUPPORTED_SCALERS",
    "SCALER_DESCRIPTIONS",
    "check_scaler_availability",
    "available_scalers",
    # algorithms
    "ALGORITHM_KMEANS",
    "ALGORITHM_AGGLOMERATIVE",
    "ALGORITHM_DBSCAN",
    "DEFAULT_ALGORITHMS",
    "SUPPORTED_ALGORITHMS",
    "NOISE_LABEL",
    "DEFAULT_K_VALUES",
    "DEFAULT_RANDOM_SEED",
    # dependency awareness
    "KNOWN_FEATURE_DEPENDENCIES",
    "BASELINE_VARIANT",
    "DEPENDENCY_SENSITIVITY_VARIANTS",
    "variant_feature_list",
    # caveats / rules / output
    "EXPLORATORY_CAVEATS",
    "CAVEAT_STUDY_AREAS",
    "SELECTION_RULE",
    "OUTPUT_SUBDIR",
    # errors
    "ClusteringError",
    "UnknownProfileError",
    "UnknownAlgorithmError",
    "UnknownVariantError",
    "PreprocessingError",
    "InsufficientSamplesError",
    "InvalidClusterConfigurationError",
    "MissingFeatureError",
    # config
    "ClusteringConfig",
    "DEFAULT_CONFIG",
    # results
    "PreprocessingResult",
    "ProfileClusteringResult",
    # helpers
    "assert_known_profile",
    "assert_known_algorithm",
    "select_profile_features",
    "detect_unprocessable_rows",
    "preprocess_profile",
    "estimate_dbscan_eps",
    "fit_candidate_labels",
    "evaluate_labels",
    "candidate_is_feasible",
    "evaluate_candidate_configs",
    "select_configuration",
    "build_assignment_frame",
    "build_cluster_size_summary",
    "build_feature_cluster_map",
    "build_reproducibility_metadata",
    "load_profile_cohort_ids",
    # pipeline / writer
    "run_profile_clustering",
    "run_phase8_4",
    "resolve_clustering_output_dir",
    "write_profile_outputs",
    "write_cross_area_summary",
]
