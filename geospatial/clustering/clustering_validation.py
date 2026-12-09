"""Phase 8.5 — spatial-fold validation and descriptive profiling of the
exploratory Phase 8.4 clusters.

This module consumes the **read-only** Phase 8.4 clustering outputs together with
the **read-only** Phase 8.3.1 spatial fold design, and asks a deliberately
narrow question: *are the exploratory clusters stable under the project's own
whole-block spatial folds, and what do the discovered groups look like in the
original feature space?*

Design guardrails (Phase 8.5):

- **Read-only inputs.** Every Phase 2–8.4 artifact is read, never written. The
  output of this phase lives entirely under ``data/processed/ml/phase8_5/``.
- **No new target.** ``walkability_score`` is never a clustering feature, a
  validation target or a ground truth. The Phase 8.4 reference clustering is a
  *descriptive reference*, not independent truth.
- **Two independent profiles.** Dimension-level and indicator-level validation /
  profiling run as completely separate workflows and are never merged.
- **Study areas are never combined.** Each area is validated on its own
  population; ``obour_city_nuca`` is never loaded.
- **Spatial folds are reused verbatim.** Fold membership comes from the existing
  Phase 8.3.1 whole-block fold design (same block size, same fold count, same
  enforced spatial gap). Validation origins never influence scaler or model
  fitting; the scaler is fit on the **retained training origins only**.
- **No silent substitution.** Clustering algorithms without a native prediction
  rule are given a *documented* assignment procedure; unsupported methods are
  reported as unsupported rather than swapped for a different algorithm.
- **Report the failure.** An infeasible fold is recorded with an explicit reason,
  never hidden, and no stability score is fabricated from invalid label vectors.

Spatial gaps are a **sensitivity configuration only**. A 500 m origin-level
Euclidean separation is *not* an empirically estimated autocorrelation range and
does not prove independence of observations.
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
    ORIGIN_ID,
    assert_allowed_area,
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
    ORIGIN_GRID_SPACING_M,
    SEPARATION_REFERENCE_M,
    SPATIAL_GAP_CANDIDATES_M,
    SpatialValidationConfig,
    DEFAULT_SPATIAL_CONFIG,
    apply_spatial_gap,
    assign_spatial_blocks,
    assert_blocks_within_single_fold,
    assert_no_origin_in_multiple_folds,
    build_spatial_folds,
    cluster_geographic_extent,
    compare_labelings,
    load_origin_cohort_metric,
)
from geospatial.clustering.unsupervised_clustering import (
    ALGORITHM_AGGLOMERATIVE,
    ALGORITHM_DBSCAN,
    ALGORITHM_KMEANS,
    DEFAULT_CONFIG,
    NOISE_LABEL,
    SCALER_ROBUST,
    SCALER_STANDARD,
    SUPPORTED_ALGORITHMS,
    ClusteringConfig,
    build_reproducibility_metadata,
    fit_candidate_labels,
    resolve_clustering_output_dir,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
#: Phase 8.5 output subdirectory (never overlaps Phase 8.4).
OUTPUT_SUBDIR: str = "phase8_5"

#: Spatial-gap configurations validated by this phase. Only the two Phase 8.3.1
#: diagnostics directories that actually exist on disk are used.
DEFAULT_VALIDATION_GAPS_M: tuple[int, ...] = (0, 500)

#: Phase 8.3.1 diagnostics directory stem (``phase8_3_1_gap_{gap}``).
GAP_DIR_STEM: str = "phase8_3_1_gap"

#: Minimum number of shared origins required before any label-invariant score is
#: reported. Below this the comparison is undefined and is never fabricated.
MIN_ORIGINS_FOR_SCORE: int = 2

#: Minimum number of distinct clusters required in *both* label vectors before a
#: stability score is reported (a single-cluster vector carries no agreement
#: information and is explicitly excluded).
MIN_CLUSTERS_FOR_SCORE: int = 2

#: Documented assignment methods (name -> human description).
ASSIGNMENT_METHODS: dict[str, str] = {
    "kmeans_native_predict": (
        "K-Means has a native prediction rule: the model is fit on the retained "
        "training origins and each held-out validation origin is assigned with "
        "``model.predict`` (nearest centroid in scaled feature space). This is the "
        "same estimator and seed as Phase 8.4."
    ),
    "agglomerative_nearest_training_centroid": (
        "Agglomerative (ward) clustering has no native ``predict``. The documented, "
        "justified procedure assigns each held-out validation origin to the nearest "
        "training-cluster centroid in the *scaled* feature space, computed from the "
        "retained training origins only. Assigning to a pre-existing cluster is not "
        "the same as re-clustering and no different algorithm is substituted."
    ),
    "unsupported": (
        "The requested algorithm has neither a native prediction rule nor a "
        "well-defined deterministic assignment for these data; the method is "
        "reported as unsupported rather than silently replaced."
    ),
}

# ---------------------------------------------------------------------------
# Scientific caveats (preserved verbatim from the project's Phase 8 documentation)
# ---------------------------------------------------------------------------
VALIDATION_CAVEATS: dict[str, list[str]] = {
    "heliopolis": [
        "Heliopolis has 140 eligible origins.",
        "Only 7 spatial blocks and 2 folds exist at the selected configuration "
        "(block size 2000 m).",
        "At the Gap 500 sensitivity configuration the minimum retained training "
        "fraction was 0.64.",
        "These results may be too limited for strong generalization claims.",
    ],
    "nasr_city": [
        "Nasr City has 1,045 eligible origins.",
        "Isochrone coverage is limited to 250 of the 1,045 origins.",
        "Accessibility completeness must not be overstated.",
    ],
    "obour_city": [
        "Obour City has 217 eligible origins.",
        "Only 19 mapped POIs exist across 3 of the 5 service categories.",
        "The active boundary is EG1413 only, not the full NUCA extent.",
        "Low observed accessibility cannot be interpreted as proof of real-world "
        "service absence.",
    ],
    "global": [
        "Gap 500 is a sensitivity configuration, not an empirically estimated "
        "autocorrelation range.",
        "Spatial gaps do not prove independence of observations.",
        "Internal clustering metrics do not establish scientific validity.",
        "Cluster profiles are descriptive, not causal.",
        "The Walkability Score is not ground truth.",
        "A failed or infeasible fold must be reported, not hidden.",
    ],
}

#: Explicit human-readable statement used wherever a gap is described.
GAP_INTERPRETATION_NOTE: str = (
    "Gap 0 and Gap 500 are two sensitivity configurations of the same origin-level "
    "Euclidean separation test. Gap 500 is NOT an empirically estimated "
    "autocorrelation range and does NOT prove that observations are independent."
)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class ClusteringValidationError(ValueError):
    """Base class for Phase 8.5 validation/profiling failures."""


class MissingArtifactError(ClusteringValidationError):
    """Raised when a required read-only Phase 8.4 / 8.3.1 artifact is absent."""


class UnsupportedAssignmentError(ClusteringValidationError):
    """Raised when a held-out assignment is requested for an unsupported method."""


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ValidationConfig:
    """Documented, reproducible Phase 8.5 settings."""

    #: Spatial gaps to validate (Phase 8.3.1 diagnostics must exist for each).
    gaps_m: tuple[int, ...] = DEFAULT_VALIDATION_GAPS_M

    #: Reference (Phase 8.4) clustering config used only to mirror scaler/seed.
    clustering: ClusteringConfig = DEFAULT_CONFIG

    #: Spatial fold design config (block assignment / gap enforcement).
    spatial: SpatialValidationConfig = DEFAULT_SPATIAL_CONFIG

    def as_dict(self) -> dict[str, Any]:
        return {
            "gaps_m": [int(g) for g in self.gaps_m],
            "clustering": self.clustering.as_dict(),
            "spatial": self.spatial.as_dict(),
        }


DEFAULT_VALIDATION_CONFIG = ValidationConfig()


# ---------------------------------------------------------------------------
# Result containers
# ---------------------------------------------------------------------------
@dataclass
class ReferenceClustering:
    """The read-only Phase 8.4 baseline clustering used as a descriptive reference."""

    area_id: str
    profile: str
    profile_label: str
    algorithm: str | None
    n_clusters: int | None
    feature_names: tuple[str, ...]
    scaler_name: str
    labels: dict[str, int]
    n_origins: int
    feasible: bool
    source_paths: dict[str, str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "study_area_id": self.area_id,
            "profile": self.profile,
            "profile_label": self.profile_label,
            "algorithm": self.algorithm,
            "n_clusters": self.n_clusters,
            "feature_names": list(self.feature_names),
            "scaler": self.scaler_name,
            "n_reference_origins": int(self.n_origins),
            "feasible": bool(self.feasible),
            "role": "descriptive reference clustering (not independent ground truth)",
            "source_paths": dict(self.source_paths),
        }


@dataclass
class SpatialFoldPlan:
    """A reconstruction of the Phase 8.3.1 whole-block fold design for one gap."""

    area_id: str
    profile: str
    gap_m: int
    block_size_m: float
    n_folds: int
    n_blocks: int
    cohort_origins: int
    folds: dict[int, dict[str, Any]]
    origins_per_fold: dict[str, int]
    fold_diagnostics: dict[str, Any]
    gap_accounting: dict[str, Any]
    reconciliation: dict[str, Any]
    source_path: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "study_area_id": self.area_id,
            "profile": self.profile,
            "profile_label": PROFILE_LABELS[self.profile],
            "gap_m": int(self.gap_m),
            "block_size_m": float(self.block_size_m),
            "n_folds": int(self.n_folds),
            "n_blocks": int(self.n_blocks),
            "cohort_origins": int(self.cohort_origins),
            "origins_per_fold": dict(self.origins_per_fold),
            "reconciliation": dict(self.reconciliation),
            "source_path": self.source_path,
        }


@dataclass
class FoldValidation:
    """Per-fold spatial validation record (one gap, one fold)."""

    gap_m: int
    fold_id: int
    n_validation: int
    n_retained_training: int
    n_excluded_training: int
    retention_fraction: float
    n_training_unprocessable: int
    n_validation_unprocessable: int
    n_clusters_train: int
    n_clusters_val: int
    n_scored_validation: int
    n_unassigned_validation: int
    assignment_method: str
    assignment_supported: bool
    feasible: bool
    feasibility_reason: str
    val_vs_reference_ari: float | None = None
    val_vs_reference_nmi: float | None = None
    val_vs_reference_agreement: float | None = None
    train_vs_reference_ari: float | None = None
    train_vs_reference_nmi: float | None = None
    notes: list[str] = field(default_factory=list)
    #: Label maps kept in memory for pairwise fold comparison (never serialized).
    train_labels: dict[str, int] = field(default_factory=dict)
    val_labels: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "gap_m": int(self.gap_m),
            "fold_id": int(self.fold_id),
            "n_validation": int(self.n_validation),
            "n_retained_training": int(self.n_retained_training),
            "n_excluded_training": int(self.n_excluded_training),
            "retention_fraction": _round(self.retention_fraction),
            "n_training_unprocessable": int(self.n_training_unprocessable),
            "n_validation_unprocessable": int(self.n_validation_unprocessable),
            "n_clusters_train": int(self.n_clusters_train),
            "n_clusters_val": int(self.n_clusters_val),
            "n_scored_validation": int(self.n_scored_validation),
            "n_unassigned_validation": int(self.n_unassigned_validation),
            "assignment_method": self.assignment_method,
            "assignment_supported": bool(self.assignment_supported),
            "feasible": bool(self.feasible),
            "feasibility_reason": self.feasibility_reason,
            "val_vs_reference_ari": _round(self.val_vs_reference_ari),
            "val_vs_reference_nmi": _round(self.val_vs_reference_nmi),
            "val_vs_reference_agreement": _round(self.val_vs_reference_agreement),
            "train_vs_reference_ari": _round(self.train_vs_reference_ari),
            "train_vs_reference_nmi": _round(self.train_vs_reference_nmi),
            "notes": list(self.notes),
        }


@dataclass
class GapValidationSummary:
    """Aggregated per-gap stability summary for one (area, profile)."""

    gap_m: int
    n_folds_total: int
    n_folds_feasible: int
    n_folds_infeasible: int
    infeasible_reasons: list[str]
    mean_val_ari: float | None
    min_val_ari: float | None
    max_val_ari: float | None
    mean_val_nmi: float | None
    mean_consistency: float | None
    pooled_consistency: float | None
    min_retention_fraction: float | None
    mean_retention_fraction: float | None
    total_excluded_training: int
    n_validation_origins: int
    n_scored_validation_origins: int
    n_unassigned_validation_origins: int
    assignment_method: str
    assignment_supported: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "gap_m": int(self.gap_m),
            "n_folds_total": int(self.n_folds_total),
            "n_folds_feasible": int(self.n_folds_feasible),
            "n_folds_infeasible": int(self.n_folds_infeasible),
            "infeasible_reasons": list(self.infeasible_reasons),
            "mean_val_ari": _round(self.mean_val_ari),
            "min_val_ari": _round(self.min_val_ari),
            "max_val_ari": _round(self.max_val_ari),
            "mean_val_nmi": _round(self.mean_val_nmi),
            "mean_consistency": _round(self.mean_consistency),
            "pooled_consistency": _round(self.pooled_consistency),
            "min_retention_fraction": _round(self.min_retention_fraction),
            "mean_retention_fraction": _round(self.mean_retention_fraction),
            "total_excluded_training": int(self.total_excluded_training),
            "n_validation_origins": int(self.n_validation_origins),
            "n_scored_validation_origins": int(self.n_scored_validation_origins),
            "n_unassigned_validation_origins": int(self.n_unassigned_validation_origins),
            "assignment_method": self.assignment_method,
            "assignment_supported": bool(self.assignment_supported),
            "gap_interpretation": GAP_INTERPRETATION_NOTE,
        }


@dataclass
class ProfileValidationResult:
    """Everything Phase 8.5 computes for one (study area, feature profile)."""

    area_id: str
    profile: str
    profile_label: str
    reference: ReferenceClustering
    fold_plans: dict[int, SpatialFoldPlan | None]
    fold_validations: dict[int, list[FoldValidation]]
    gap_summaries: dict[int, GapValidationSummary | None]
    pairwise_training_agreement: dict[int, dict[str, Any]]
    coverage: dict[str, Any]
    cluster_profiles: pd.DataFrame
    cluster_sizes: pd.DataFrame
    geographic_summary: pd.DataFrame
    limitations: list[str]
    metadata: dict[str, Any]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _round(value: Any, digits: int = 6) -> float | None:
    """Return a rounded JSON-safe float, mapping None / non-finite to ``None``."""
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


def _nearest_distances(from_xy: np.ndarray, to_xy: np.ndarray) -> np.ndarray:
    """Euclidean distance (m) from each ``from_xy`` to the nearest ``to_xy``.

    Identical to the Phase 8.3.1 metric so that fold retention accounting
    reconciles exactly with the recorded diagnostics. Pure NumPy; no geopandas.
    """
    if from_xy.size == 0 or to_xy.size == 0:
        return np.full(len(from_xy), np.inf)
    diff = from_xy[:, None, :] - to_xy[None, :, :]
    return np.sqrt((diff ** 2).sum(-1)).min(axis=1)


def _inclusion_from_accounting(accounting: Mapping[str, Any]) -> dict[str, Any]:
    """Normalise Phase 8.3.1 cohort accounting into a stable mapping."""
    return {
        "total_origins": int(accounting.get("total_origins", 0)),
        "eligible_origins": int(accounting.get("eligible_origins", 0)),
        "included_in_profile": int(accounting.get("included_in_profile", 0)),
        "excluded_origins": int(accounting.get("excluded_origins", 0)),
        "excluded_not_eligible": int(accounting.get("excluded_not_eligible", 0)),
    }


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------
def resolve_phase8_5_output_dir(root: Path | None = None) -> Path:
    """Return the dedicated Phase 8.5 output directory (no I/O)."""
    from geospatial.config.loader import get_project_root

    return (root or get_project_root()) / "data" / "processed" / "ml" / OUTPUT_SUBDIR


def resolve_phase8_3_1_dir(gap_m: int, root: Path | None = None) -> Path:
    """Return the Phase 8.3.1 diagnostics directory for one enforced gap."""
    from geospatial.config.loader import get_project_root

    base = (root or get_project_root()) / "data" / "processed" / "ml"
    return base / f"{GAP_DIR_STEM}_{int(gap_m)}"


def resolve_diagnostics_path(area_id: str, gap_m: int, root: Path | None = None) -> Path:
    """Return the Phase 8.3.1 diagnostics JSON path for one area / gap."""
    return resolve_phase8_3_1_dir(gap_m, root) / f"{area_id}_spatial_validation_diagnostics.json"


def resolve_reference_clustering_dir(
    area_id: str, profile: str, root: Path | None = None, phase8_4_dir: Path | None = None
) -> Path:
    """Return the Phase 8.4 output directory for one (area, profile, baseline)."""
    base = phase8_4_dir or resolve_clustering_output_dir(root)
    return base / area_id / PROFILE_LABELS[profile]


def _profile_stem(area_id: str, profile: str) -> str:
    return f"{area_id}_{PROFILE_LABELS[profile]}"


# ---------------------------------------------------------------------------
# Read-only input loading
# ---------------------------------------------------------------------------
def load_reference_clustering(
    area_id: str,
    profile: str,
    root: Path | None = None,
    *,
    phase8_4_dir: Path | None = None,
) -> ReferenceClustering:
    """Load one (area, profile) Phase 8.4 baseline clustering as a reference.

    The Phase 8.4 artifacts are treated as read-only inputs. The recorded
    recommended configuration supplies the algorithm / cluster count used for the
    fold-level refits; the recorded scaler is mirrored when fitting on retained
    training origins only. No Phase 8.4 file is modified.
    """
    assert_allowed_area(area_id)
    if profile not in PROFILE_FEATURES:
        raise ClusteringValidationError(
            f"Unknown profile '{profile}'; expected one of {list(PROFILE_FEATURES)}."
        )
    stem = _profile_stem(area_id, profile)
    profile_dir = resolve_reference_clustering_dir(area_id, profile, root, phase8_4_dir)
    clusters_path = profile_dir / f"{stem}_clusters.csv"
    selection_path = profile_dir / f"{stem}_selection.json"
    preprocessing_path = profile_dir / f"{stem}_preprocessing.json"

    for path in (clusters_path, selection_path, preprocessing_path):
        if not path.exists():
            raise MissingArtifactError(
                f"Missing read-only Phase 8.4 artifact for {area_id}/{profile}: {path}"
            )

    clusters = pd.read_csv(clusters_path, dtype={ORIGIN_ID: str})
    if ORIGIN_ID not in clusters.columns or "cluster_label" not in clusters.columns:
        raise ClusteringValidationError(
            f"{clusters_path.name} must contain '{ORIGIN_ID}' and 'cluster_label'."
        )
    labels = {
        str(row[ORIGIN_ID]): int(row["cluster_label"])
        for _, row in clusters.iterrows()
    }

    selection = json.loads(selection_path.read_text(encoding="utf-8"))
    preprocessing = json.loads(preprocessing_path.read_text(encoding="utf-8"))
    recommendation = selection.get("recommended_configuration")
    feature_names = tuple(
        selection.get("feature_names") or preprocessing.get("feature_names") or ()
    )
    if not feature_names:
        raise ClusteringValidationError(
            f"Phase 8.4 artifacts for {area_id}/{profile} record no feature names; "
            "refusing to validate an empty feature profile."
        )

    feasible = bool(recommendation is not None and recommendation.get("valid", True))
    algorithm = recommendation.get("algorithm") if recommendation else None
    n_clusters = int(recommendation["n_clusters_param"]) if recommendation else None

    return ReferenceClustering(
        area_id=area_id,
        profile=profile,
        profile_label=PROFILE_LABELS[profile],
        algorithm=algorithm,
        n_clusters=n_clusters,
        feature_names=feature_names,
        scaler_name=str(preprocessing.get("scaler", SCALER_STANDARD)),
        labels=labels,
        n_origins=int(len(labels)),
        feasible=feasible,
        source_paths={
            "clusters": str(clusters_path),
            "selection": str(selection_path),
            "preprocessing": str(preprocessing_path),
        },
    )


def load_fold_recommendation(
    area_id: str, profile: str, gap_m: int, root: Path | None = None
) -> dict[str, Any]:
    """Read the Phase 8.3.1 recorded fold recommendation for one area/profile/gap.

    Fold membership is *not* stored as origin id lists in the diagnostics — only
    accounting counts are. The recommendation (block size + fold count) is read
    here and the assignment is reconstructed deterministically with the Phase
    8.3.1 functions, then reconciled against the recorded counts.
    """
    assert_allowed_area(area_id)
    path = resolve_diagnostics_path(area_id, gap_m, root)
    if not path.exists():
        raise MissingArtifactError(
            f"Missing Phase 8.3.1 diagnostics for {area_id} at gap {gap_m} m: {path}"
        )
    payload = json.loads(path.read_text(encoding="utf-8"))
    section = (payload.get("profiles") or {}).get(profile)
    if section is None:
        raise MissingArtifactError(
            f"{path.name} has no '{profile}' profile section "
            f"(profiles present: {sorted((payload.get('profiles') or {}).keys())})."
        )
    recommendation = section.get("recommendation") or {}
    recommended = recommendation.get("recommended")
    return {
        "study_area_id": area_id,
        "profile": profile,
        "gap_m": int(gap_m),
        "phase_revision": payload.get("phase_revision"),
        "cohort": section.get("cohort"),
        "feasible": recommended is not None,
        "block_size_m": float(recommended["block_size_m"]) if recommended else None,
        "n_folds": int(recommended["n_folds"]) if recommended else None,
        "origins_per_fold": (
            {str(k): int(v) for k, v in recommended["origins_per_fold"].items()}
            if recommended and recommended.get("origins_per_fold")
            else None
        ),
        "gap_excluded_training_origins": (
            recommended.get("gap_excluded_training_origins") if recommended else None
        ),
        "min_retained_training_fraction": (
            recommended.get("min_retained_training_fraction") if recommended else None
        ),
        "rationale": recommendation.get("rationale"),
        "source_path": str(path),
    }


# ---------------------------------------------------------------------------
# Spatial fold plan reconstruction
# ---------------------------------------------------------------------------
def _retain_training_partition(
    assigned: pd.DataFrame, fold_id: int, gap_m: float
) -> tuple[list[str], list[str]]:
    """Return (retained_training_ids, excluded_training_ids) for one held-out fold.

    Mirrors the Phase 8.3.1 ``apply_spatial_gap`` semantics exactly: whole-block
    fold membership is never changed; training origins within ``gap_m`` of any
    validation origin are excluded from that fold's training partition only.
    """
    frame = assigned.dropna(subset=[FOLD_ID_COLUMN])
    fold_values = frame[FOLD_ID_COLUMN].to_numpy()
    xy = frame[[METRIC_X_COLUMN, METRIC_Y_COLUMN]].to_numpy(dtype="float64")
    coords_ok = np.isfinite(xy).all(axis=1)
    val_mask = (fold_values == fold_id) & coords_ok
    train_idx = np.where((fold_values != fold_id) & coords_ok)[0]
    val_xy = xy[val_mask]
    train_xy = xy[train_idx]
    ids = frame[ORIGIN_ID].to_numpy()

    if train_idx.size == 0:
        return [], []
    nearest = _nearest_distances(train_xy, val_xy)
    keep = (nearest >= gap_m) if gap_m > 0 else np.ones(len(train_xy), dtype=bool)
    retained = [str(ids[i]) for i, k in zip(train_idx, keep) if k]
    excluded = [str(ids[i]) for i, k in zip(train_idx, keep) if not k]
    return retained, excluded


def build_spatial_fold_plan(
    area_id: str,
    profile: str,
    gap_m: int,
    recommendation: Mapping[str, Any],
    root: Path | None = None,
    *,
    config: SpatialValidationConfig = DEFAULT_SPATIAL_CONFIG,
) -> SpatialFoldPlan | None:
    """Reconstruct one area/profile/gap whole-block fold design.

    Returns ``None`` when Phase 8.3.1 recorded no feasible configuration for this
    area/profile/gap (a limitation to report, never to paper over).
    """
    if not recommendation.get("feasible") or recommendation.get("block_size_m") is None:
        return None

    block_size_m = float(recommendation["block_size_m"])
    n_folds = int(recommendation["n_folds"])

    metric, accounting = load_origin_cohort_metric(area_id, profile, root, config)
    blocks = assign_spatial_blocks(metric, block_size_m)
    assigned, fold_diag = build_spatial_folds(
        blocks, n_folds, block_size_m, block_col=BLOCK_ID_COLUMN, fold_col=FOLD_ID_COLUMN
    )
    assert_no_origin_in_multiple_folds(assigned)
    assert_blocks_within_single_fold(assigned)
    gap_accounting = apply_spatial_gap(assigned, float(gap_m))

    folds: dict[int, dict[str, Any]] = {}
    for fold_id, group in assigned.dropna(subset=[FOLD_ID_COLUMN]).groupby(
        FOLD_ID_COLUMN, sort=True
    ):
        fid = int(fold_id)
        validation_ids = [str(v) for v in group[ORIGIN_ID].tolist()]
        retained, excluded = _retain_training_partition(assigned, fid, float(gap_m))
        folds[fid] = {
            "validation_origin_ids": validation_ids,
            "retained_training_origin_ids": retained,
            "excluded_training_origin_ids": excluded,
            "n_validation": len(validation_ids),
            "n_retained_training": len(retained),
            "n_excluded_training": len(excluded),
            "retention_fraction": (
                len(retained) / (len(retained) + len(excluded))
                if (len(retained) + len(excluded))
                else 0.0
            ),
        }

    reconciliation = _reconcile_with_diagnostics(
        folds=folds,
        fold_diagnostics=fold_diag,
        gap_accounting=gap_accounting,
        recommendation=recommendation,
        cohort_size=int(accounting.get("included_in_profile", len(metric))),
    )

    return SpatialFoldPlan(
        area_id=area_id,
        profile=profile,
        gap_m=int(gap_m),
        block_size_m=block_size_m,
        n_folds=n_folds,
        n_blocks=int(fold_diag.get("n_blocks", 0)),
        cohort_origins=int(len(metric)),
        folds=folds,
        origins_per_fold={str(k): int(v) for k, v in fold_diag["origins_per_fold"].items()},
        fold_diagnostics=fold_diag,
        gap_accounting=gap_accounting,
        reconciliation=reconciliation,
        source_path=str(recommendation.get("source_path", "")),
    )


def _reconcile_with_diagnostics(
    *,
    folds: Mapping[int, Mapping[str, Any]],
    fold_diagnostics: Mapping[str, Any],
    gap_accounting: Mapping[str, Any],
    recommendation: Mapping[str, Any],
    cohort_size: int,
) -> dict[str, Any]:
    """Verify reconstructed fold counts reconcile with the Phase 8.3.1 records."""
    expected_per_fold = recommendation.get("origins_per_fold") or {}
    reconstructed_per_fold = {
        str(k): int(v["n_validation"]) for k, v in folds.items()
    }
    per_fold_match = {
        str(k): (
            str(k) in reconstructed_per_fold
            and int(reconstructed_per_fold[str(k)]) == int(v)
        )
        for k, v in expected_per_fold.items()
    }
    reconstructed_gap_excluded = int(
        sum(int(v["n_excluded_training"]) for v in folds.values())
    )
    expected_gap_excluded = recommendation.get("gap_excluded_training_origins")
    reconstructed_min_retention = (
        min((float(v["retention_fraction"]) for v in folds.values()), default=None)
        if folds
        else None
    )
    expected_min_retention = recommendation.get("min_retained_training_fraction")

    reported_gap_excluded = None
    if isinstance(gap_accounting, Mapping) and gap_accounting.get("folds") is not None:
        reported_gap_excluded = int(
            sum(int(f["excluded_training_origins"]) for f in gap_accounting["folds"])
        )

    return {
        "reconstructed_origins_per_fold": reconstructed_per_fold,
        "expected_origins_per_fold": {str(k): int(v) for k, v in expected_per_fold.items()},
        "per_fold_counts_match": bool(per_fold_match) and all(per_fold_match.values()),
        "per_fold_match_detail": per_fold_match,
        "total_validation_origins": int(
            sum(int(v["n_validation"]) for v in folds.values())
        ),
        "cohort_origins": int(cohort_size),
        "reconstructed_gap_excluded_training": reconstructed_gap_excluded,
        "reported_gap_excluded_training": reported_gap_excluded,
        "reported_gap_accounting_matches": (
            reported_gap_excluded == reconstructed_gap_excluded
            if reported_gap_excluded is not None
            else None
        ),
        "expected_gap_excluded_training": (
            int(expected_gap_excluded) if expected_gap_excluded is not None else None
        ),
        "gap_excluded_matches_diagnostics": (
            reconstructed_gap_excluded == int(expected_gap_excluded)
            if expected_gap_excluded is not None
            else None
        ),
        "reconstructed_min_retention_fraction": _round(reconstructed_min_retention),
        "expected_min_retention_fraction": (
            _round(float(expected_min_retention))
            if expected_min_retention is not None
            else None
        ),
        "min_retention_matches_diagnostics": (
            abs(float(reconstructed_min_retention) - float(expected_min_retention)) <= 1e-6
            if (reconstructed_min_retention is not None and expected_min_retention is not None)
            else None
        ),
        "fold_design_reused": "Phase 8.3.1 whole-block spatial folds (verbatim block size & fold count)",
    }


# ---------------------------------------------------------------------------
# Held-out assignment
# ---------------------------------------------------------------------------
@dataclass
class HeldOutAssignment:
    """Training and held-out labels from one fold-level refit."""

    labels_train: np.ndarray | None
    labels_val: np.ndarray | None
    method: str
    supported: bool
    notes: list[str] = field(default_factory=list)


def _build_scaler(scaler_name: str) -> Any:
    """Instantiate the documented scaler (mirrors Phase 8.4's construction)."""
    if scaler_name == SCALER_STANDARD:
        from sklearn.preprocessing import StandardScaler

        return StandardScaler()
    if scaler_name == SCALER_ROBUST:
        from sklearn.preprocessing import RobustScaler

        return RobustScaler()
    raise ClusteringValidationError(
        f"Unknown scaler '{scaler_name}'; expected '{SCALER_STANDARD}' or '{SCALER_ROBUST}'."
    )


def _cluster_centroids(features: np.ndarray, labels: np.ndarray) -> dict[int, np.ndarray]:
    """Return the mean feature vector of every (non-noise) training cluster."""
    centroids: dict[int, np.ndarray] = {}
    for label in np.unique(labels):
        if int(label) == NOISE_LABEL:
            continue
        centroids[int(label)] = features[labels == label].mean(axis=0)
    return centroids


def _assign_nearest_centroid(
    features: np.ndarray, centroids: Mapping[int, np.ndarray]
) -> np.ndarray:
    """Assign each row to the nearest training-cluster centroid (Euclidean)."""
    if not centroids:
        return np.full(len(features), NOISE_LABEL, dtype=int)
    keys = list(centroids.keys())
    mat = np.vstack([centroids[k] for k in keys])
    diff = features[:, None, :] - mat[None, :, :]
    dist = np.sqrt((diff ** 2).sum(-1))
    nearest = np.argmin(dist, axis=1)
    return np.asarray([keys[i] for i in nearest], dtype=int)


def assign_held_out_labels(
    algorithm: str,
    features_train: np.ndarray,
    features_val: np.ndarray,
    *,
    n_clusters: int | None,
    config: ClusteringConfig = DEFAULT_CONFIG,
) -> HeldOutAssignment:
    """Fit on the retained training origins and assign the held-out origins.

    The scaler must already have been fit on the training origins only; this
    function receives *scaled* feature matrices. No validation origin ever
    participates in fitting.
    """
    if algorithm == ALGORITHM_KMEANS:
        from sklearn.cluster import KMeans

        if n_clusters is None:
            raise ClusteringValidationError("K-Means requires a cluster count.")
        if n_clusters < 2 or n_clusters >= features_train.shape[0]:
            return HeldOutAssignment(
                labels_train=None,
                labels_val=None,
                method="kmeans_native_predict",
                supported=True,
                notes=[
                    f"k={n_clusters} is not valid for {features_train.shape[0]} training "
                    "origin(s); fold reported as infeasible."
                ],
            )
        model = KMeans(
            n_clusters=int(n_clusters),
            random_state=int(config.random_seed),
            n_init=int(config.kmeans_n_init),
        )
        labels_train = np.asarray(model.fit_predict(features_train), dtype=int)
        labels_val = np.asarray(model.predict(features_val), dtype=int)
        return HeldOutAssignment(
            labels_train=labels_train,
            labels_val=labels_val,
            method="kmeans_native_predict",
            supported=True,
            notes=[ASSIGNMENT_METHODS["kmeans_native_predict"]],
        )

    if algorithm == ALGORITHM_AGGLOMERATIVE:
        if n_clusters is None:
            raise ClusteringValidationError("Agglomerative clustering requires a cluster count.")
        if n_clusters < 2 or n_clusters >= features_train.shape[0]:
            return HeldOutAssignment(
                labels_train=None,
                labels_val=None,
                method="agglomerative_nearest_training_centroid",
                supported=True,
                notes=[
                    f"k={n_clusters} is not valid for {features_train.shape[0]} training "
                    "origin(s); fold reported as infeasible."
                ],
            )
        labels_train = fit_candidate_labels(
            algorithm, features_train, config, n_clusters=int(n_clusters)
        )
        centroids = _cluster_centroids(features_train, labels_train)
        labels_val = _assign_nearest_centroid(features_val, centroids)
        return HeldOutAssignment(
            labels_train=labels_train,
            labels_val=labels_val,
            method="agglomerative_nearest_training_centroid",
            supported=True,
            notes=[ASSIGNMENT_METHODS["agglomerative_nearest_training_centroid"]],
        )

    if algorithm == ALGORITHM_DBSCAN:
        return HeldOutAssignment(
            labels_train=None,
            labels_val=None,
            method="unsupported",
            supported=False,
            notes=[
                "DBSCAN is density-based and has no deterministic assignment rule "
                "for a new origin (an unseen origin has no defined core-point "
                "membership), so no stability score can be computed without "
                "substituting a different algorithm. It is explicitly reported as "
                "unsupported. " + ASSIGNMENT_METHODS["unsupported"]
            ],
        )

    # Any other algorithm has no documented deterministic assignment here.
    return HeldOutAssignment(
        labels_train=None,
        labels_val=None,
        method="unsupported",
        supported=False,
        notes=[
            f"Algorithm '{algorithm}' has no documented held-out assignment; "
            "reported as unsupported (no substitute algorithm is used)."
        ],
    )


# ---------------------------------------------------------------------------
# Label-invariant stability metrics
# ---------------------------------------------------------------------------
def label_invariant_agreement(
    labels_a: Mapping[str, int], labels_b: Mapping[str, int]
) -> dict[str, Any] | None:
    """Best-permutation agreement between two labellings on their shared origins.

    Cluster labels are arbitrary identifiers, so agreement is measured after
    optimally permuting one labelling onto the other (Hungarian assignment on the
    contingency matrix). Returns ``None`` when the comparison is undefined
    (fewer than two shared origins, or either labelling has a single cluster).
    """
    common = sorted(set(labels_a) & set(labels_b))
    if len(common) < MIN_ORIGINS_FOR_SCORE:
        return None
    a = [int(labels_a[o]) for o in common]
    b = [int(labels_b[o]) for o in common]
    uniq_a = sorted(set(a))
    uniq_b = sorted(set(b))
    if len(uniq_a) < MIN_CLUSTERS_FOR_SCORE or len(uniq_b) < MIN_CLUSTERS_FOR_SCORE:
        return None

    index_a = {v: i for i, v in enumerate(uniq_a)}
    index_b = {v: i for i, v in enumerate(uniq_b)}
    contingency = np.zeros((len(uniq_a), len(uniq_b)), dtype="float64")
    for x, y in zip(a, b):
        contingency[index_a[x], index_b[y]] += 1.0

    from scipy.optimize import linear_sum_assignment

    rows, cols = linear_sum_assignment(-contingency)
    matched = float(contingency[rows, cols].sum())
    return {
        "n_common_origins": int(len(common)),
        "n_clusters_a": int(len(uniq_a)),
        "n_clusters_b": int(len(uniq_b)),
        "matched_origins": int(matched),
        "agreement_fraction": matched / len(common),
    }


def _scorable(labels_a: Mapping[str, int], labels_b: Mapping[str, int]) -> tuple[bool, str]:
    """Return whether a label comparison may be scored, with a reason if not."""
    common = set(labels_a) & set(labels_b)
    if len(common) < MIN_ORIGINS_FOR_SCORE:
        return False, f"only {len(common)} shared origin(s); needs >= {MIN_ORIGINS_FOR_SCORE}"
    a_clusters = {int(labels_a[o]) for o in common}
    b_clusters = {int(labels_b[o]) for o in common}
    if len(a_clusters) < MIN_CLUSTERS_FOR_SCORE or len(b_clusters) < MIN_CLUSTERS_FOR_SCORE:
        return False, (
            f"single-cluster labelling ({len(a_clusters)} vs {len(b_clusters)}); "
            "no agreement information"
        )
    return True, ""


def compare_clusterings(
    labels_a: Mapping[str, int], labels_b: Mapping[str, int]
) -> dict[str, Any] | None:
    """Return label-invariant ARI / NMI / agreement, or ``None`` if undefined."""
    ok, _ = _scorable(labels_a, labels_b)
    if not ok:
        return None
    shared = sorted(set(labels_a) & set(labels_b))
    a = {o: int(labels_a[o]) for o in shared}
    b = {o: int(labels_b[o]) for o in shared}
    metrics = compare_labelings(a, b)
    agreement = label_invariant_agreement(a, b)
    metrics.update(
        {
            "agreement_fraction": (
                _round(agreement["agreement_fraction"]) if agreement else None
            ),
            "matched_origins": agreement["matched_origins"] if agreement else None,
        }
    )
    return metrics


# ---------------------------------------------------------------------------
# Fold-level validation
# ---------------------------------------------------------------------------
def _partition_features(
    raw: pd.DataFrame, features: tuple[str, ...], origin_ids: list[str]
) -> tuple[pd.DataFrame, list[str]]:
    """Return (processable rows, unprocessable origin ids) for one partition.

    Missing / non-finite feature values are excluded and documented; nothing is
    imputed. Mirrors the Phase 8.4 preprocessing policy.
    """
    subset = raw.loc[raw[ORIGIN_ID].astype(str).isin(set(origin_ids))].copy()
    values = subset[list(features)].to_numpy(dtype="float64", copy=False)
    bad = np.isnan(values).any(axis=1) | np.isinf(values).any(axis=1)
    if not bad.any():
        return subset, []
    unprocessable = [str(v) for v in subset.loc[bad, ORIGIN_ID].tolist()]
    return subset.loc[~bad].reset_index(drop=True), unprocessable


def validate_spatial_fold(
    plan: SpatialFoldPlan,
    fold_id: int,
    raw: pd.DataFrame,
    reference: ReferenceClustering,
    *,
    config: ClusteringConfig = DEFAULT_CONFIG,
) -> FoldValidation:
    """Validate one held-out spatial fold against the reference clustering.

    Preprocessing (scaler) is fit on the **retained training origins only** and
    then applied to both partitions. The held-out origins never influence the
    scaler fit or the model fit.
    """
    fold = plan.folds[fold_id]
    features = reference.feature_names
    val_ids = fold["validation_origin_ids"]
    train_ids = fold["retained_training_origin_ids"]

    train_raw, train_unprocessable = _partition_features(raw, features, train_ids)
    val_raw, val_unprocessable = _partition_features(raw, features, val_ids)

    base = dict(
        gap_m=plan.gap_m,
        fold_id=int(fold_id),
        n_validation=int(fold["n_validation"]),
        n_retained_training=int(fold["n_retained_training"]),
        n_excluded_training=int(fold["n_excluded_training"]),
        retention_fraction=float(fold["retention_fraction"]),
        n_training_unprocessable=len(train_unprocessable),
        n_validation_unprocessable=len(val_unprocessable),
    )

    if reference.algorithm and reference.algorithm not in SUPPORTED_ALGORITHMS:
        return FoldValidation(
            **base,
            n_clusters_train=0,
            n_clusters_val=0,
            n_scored_validation=0,
            n_unassigned_validation=len(val_ids),
            assignment_method="unsupported",
            assignment_supported=False,
            feasible=False,
            feasibility_reason=f"algorithm '{reference.algorithm}' unsupported",
            notes=[ASSIGNMENT_METHODS["unsupported"]],
        )

    if not train_raw.shape[0] or not val_raw.shape[0]:
        return FoldValidation(
            **base,
            n_clusters_train=0,
            n_clusters_val=0,
            n_scored_validation=0,
            n_unassigned_validation=len(val_ids),
            assignment_method="unsupported" if reference.algorithm is None else "n/a",
            assignment_supported=False,
            feasible=False,
            feasibility_reason=(
                "empty training or validation partition after excluding "
                "unprocessable rows"
            ),
            notes=[],
        )

    scaler = _build_scaler(reference.scaler_name)
    features_list = list(features)
    scaler.fit(train_raw[features_list].to_numpy(dtype="float64"))
    X_train = scaler.transform(train_raw[features_list].to_numpy(dtype="float64"))
    X_val = scaler.transform(val_raw[features_list].to_numpy(dtype="float64"))

    assignment = assign_held_out_labels(
        reference.algorithm or "unsupported",
        X_train,
        X_val,
        n_clusters=reference.n_clusters,
        config=config,
    )

    if not assignment.supported or assignment.labels_train is None or assignment.labels_val is None:
        return FoldValidation(
            **base,
            n_clusters_train=0,
            n_clusters_val=0,
            n_scored_validation=0,
            n_unassigned_validation=len(val_ids),
            assignment_method=assignment.method,
            assignment_supported=assignment.supported,
            feasible=False,
            feasibility_reason="; ".join(assignment.notes) or "no supported assignment",
            notes=list(assignment.notes),
        )

    train_ids_used = [str(v) for v in train_raw[ORIGIN_ID].tolist()]
    val_ids_used = [str(v) for v in val_raw[ORIGIN_ID].tolist()]
    train_labels_map = {
        o: int(l) for o, l in zip(train_ids_used, assignment.labels_train.tolist())
    }
    val_labels_map = {
        o: int(l) for o, l in zip(val_ids_used, assignment.labels_val.tolist())
    }

    n_clusters_train = int(len({int(v) for v in assignment.labels_train.tolist()}))
    n_clusters_val = int(len({int(v) for v in assignment.labels_val.tolist()}))

    reference_train = {
        o: reference.labels[o] for o in train_ids_used if o in reference.labels
    }
    reference_val = {
        o: reference.labels[o] for o in val_ids_used if o in reference.labels
    }

    val_metrics = compare_clusterings(val_labels_map, reference_val)
    train_metrics = compare_clusterings(train_labels_map, reference_train)

    val_ok, val_reason = _scorable(val_labels_map, reference_val)
    feasible = bool(val_ok and val_metrics is not None)
    reason = "" if feasible else (
        f"held-out comparison not scorable: {val_reason}"
        if not val_ok
        else "held-out comparison produced no metrics"
    )

    n_scored = int(val_metrics["n_common_origins"]) if val_metrics else 0
    # Every processable held-out origin receives an assignment; unassigned counts
    # the held-out origins excluded for missing / non-finite feature values.
    n_unassigned = int(fold["n_validation"] - len(val_labels_map))

    return FoldValidation(
        **base,
        n_clusters_train=n_clusters_train,
        n_clusters_val=n_clusters_val,
        n_scored_validation=n_scored,
        n_unassigned_validation=n_unassigned,
        assignment_method=assignment.method,
        assignment_supported=True,
        feasible=feasible,
        feasibility_reason=reason,
        val_vs_reference_ari=(val_metrics or {}).get("adjusted_rand_index"),
        val_vs_reference_nmi=(val_metrics or {}).get("normalized_mutual_info"),
        val_vs_reference_agreement=(val_metrics or {}).get("agreement_fraction"),
        train_vs_reference_ari=(train_metrics or {}).get("adjusted_rand_index"),
        train_vs_reference_nmi=(train_metrics or {}).get("normalized_mutual_info"),
        notes=list(assignment.notes),
        train_labels=train_labels_map,
        val_labels=val_labels_map,
    )


def summarize_gap(
    gap_m: int, fold_records: list[FoldValidation], plan: SpatialFoldPlan | None
) -> GapValidationSummary | None:
    """Aggregate per-fold records into one gap summary."""
    if plan is None or not fold_records:
        return None
    feasible_records = [f for f in fold_records if f.feasible]
    ari = [f.val_vs_reference_ari for f in feasible_records if f.val_vs_reference_ari is not None]
    nmi = [f.val_vs_reference_nmi for f in feasible_records if f.val_vs_reference_nmi is not None]
    agreement = [
        f.val_vs_reference_agreement
        for f in feasible_records
        if f.val_vs_reference_agreement is not None
    ]
    match_counts = [
        f.val_vs_reference_agreement * f.n_scored_validation
        for f in feasible_records
        if f.val_vs_reference_agreement is not None
    ]
    scored_total = sum(f.n_scored_validation for f in feasible_records)
    retentions = [f.retention_fraction for f in fold_records]

    return GapValidationSummary(
        gap_m=int(gap_m),
        n_folds_total=len(fold_records),
        n_folds_feasible=len(feasible_records),
        n_folds_infeasible=len(fold_records) - len(feasible_records),
        infeasible_reasons=[
            f"fold {f.fold_id}: {f.feasibility_reason}"
            for f in fold_records
            if not f.feasible
        ],
        mean_val_ari=(float(np.mean(ari)) if ari else None),
        min_val_ari=(float(np.min(ari)) if ari else None),
        max_val_ari=(float(np.max(ari)) if ari else None),
        mean_val_nmi=(float(np.mean(nmi)) if nmi else None),
        mean_consistency=(float(np.mean(agreement)) if agreement else None),
        pooled_consistency=(float(sum(match_counts) / scored_total) if scored_total else None),
        min_retention_fraction=(float(np.min(retentions)) if retentions else None),
        mean_retention_fraction=(float(np.mean(retentions)) if retentions else None),
        total_excluded_training=int(sum(f.n_excluded_training for f in fold_records)),
        n_validation_origins=int(sum(f.n_validation for f in fold_records)),
        n_scored_validation_origins=int(scored_total),
        n_unassigned_validation_origins=int(
            sum(f.n_unassigned_validation for f in fold_records)
        ),
        assignment_method=(fold_records[0].assignment_method if fold_records else "n/a"),
        assignment_supported=all(f.assignment_supported for f in fold_records),
    )


def pairwise_training_agreement(
    train_label_maps: Mapping[int, Mapping[str, int]],
) -> dict[str, Any]:
    """ARI between every pair of fold-trained clusterings on shared training origins.

    This is *agreement between two clusterings on the same origins* — distinct
    from held-out-vs-reference agreement and from across-fold stability. Only
    folds whose retained-training labellings are available are compared; a pair
    that shares fewer than two training origins (or where either labelling is
    single-cluster) is reported as ``None`` rather than fabricated.
    """
    out: dict[str, Any] = {}
    fold_ids = sorted(train_label_maps)
    for i, fold_i in enumerate(fold_ids):
        for fold_j in fold_ids[i + 1:]:
            metrics = compare_clusterings(train_label_maps[fold_i], train_label_maps[fold_j])
            out[f"{fold_i}|{fold_j}"] = (
                {
                    "adjusted_rand_index": _round(metrics["adjusted_rand_index"]),
                    "normalized_mutual_info": _round(metrics["normalized_mutual_info"]),
                    "n_common_origins": metrics["n_common_origins"],
                }
                if metrics
                else None
            )
    return out


# ---------------------------------------------------------------------------
# Cluster profiling (raw values)
# ---------------------------------------------------------------------------
def build_cluster_profiles(
    raw: pd.DataFrame,
    labels: Mapping[str, int],
    feature_names: tuple[str, ...],
    *,
    eligible_count: int,
) -> pd.DataFrame:
    """Descriptive per-cluster feature profiles using the **original** values.

    One row per (cluster, feature). Missing values are excluded from the computed
    statistics and reported as ``missing_count``. Noise origins are reported as
    their own ``is_noise`` cluster, never merged into a regular cluster.
    """
    frame = raw.copy()
    frame["_label"] = frame[ORIGIN_ID].astype(str).map(labels)
    frame = frame.dropna(subset=["_label"])
    frame["_label"] = frame["_label"].astype(int)

    denominator = int(eligible_count) if eligible_count else int(len(frame))
    rows: list[dict[str, Any]] = []
    for label in sorted(frame["_label"].unique()):
        group = frame.loc[frame["_label"] == label]
        n_origins = int(len(group))
        for feature in feature_names:
            stats = compute_feature_statistics(group[feature])
            rows.append(
                {
                    "cluster_label": int(label),
                    "is_noise": int(label) == NOISE_LABEL,
                    "feature": feature,
                    "n_origins": n_origins,
                    "pct_of_eligible": _round(100.0 * n_origins / denominator) if denominator else None,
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


def build_cluster_sizes(
    labels: Mapping[str, int], *, eligible_count: int
) -> pd.DataFrame:
    """Cluster membership summary (count and share of the eligible cohort)."""
    counts: dict[int, int] = {}
    for value in labels.values():
        counts[int(value)] = counts.get(int(value), 0) + 1
    total = sum(counts.values())
    denominator = int(eligible_count) if eligible_count else total
    rows = [
        {
            "cluster_label": int(label),
            "is_noise": int(label) == NOISE_LABEL,
            "n_origins": int(n),
            "pct_of_eligible": _round(100.0 * n / denominator) if denominator else None,
            "pct_of_clustered": _round(100.0 * n / total) if total else None,
        }
        for label, n in sorted(counts.items())
    ]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Geographic summary (EPSG:32636)
# ---------------------------------------------------------------------------
def build_geographic_summary(
    coords_metric: pd.DataFrame,
    labels: Mapping[str, int],
    *,
    grid_spacing_m: float = ORIGIN_GRID_SPACING_M,
) -> pd.DataFrame:
    """Descriptive per-cluster geographic summary in the project metric CRS.

    Centroid / span come from the actual origin geometry (EPSG:32636, metres).
    ``mean_nn_distance_m`` is the mean within-cluster nearest-neighbour distance
    (a dispersion proxy) and ``occupied_grid_cells`` counts distinct grid cells at
    ``grid_spacing_m`` (a concentration proxy). These are descriptive only.
    """
    if coords_metric.empty:
        return pd.DataFrame(
            columns=[
                "cluster_label",
                "is_noise",
                "n_origins",
                "centroid_x_m",
                "centroid_y_m",
                "span_x_m",
                "span_y_m",
                "bbox_area_m2",
                "mean_nn_distance_m",
                "occupied_grid_cells",
                "grid_cells_per_origin",
                "crs",
            ]
        )

    blocks = assign_spatial_blocks(coords_metric, float(grid_spacing_m))
    extent = cluster_geographic_extent(blocks, labels)

    rows: list[dict[str, Any]] = []
    frame = blocks.copy()
    frame["_label"] = frame[ORIGIN_ID].astype(str).map(labels)
    frame = frame.dropna(subset=["_label"])
    for label, group in frame.groupby("_label", sort=True):
        label_int = int(label)
        xs = group[METRIC_X_COLUMN].to_numpy(dtype="float64")
        ys = group[METRIC_Y_COLUMN].to_numpy(dtype="float64")
        xy = np.column_stack([xs, ys])
        mean_nn = _mean_nearest_neighbour(xy)
        cells = int(group[BLOCK_ID_COLUMN].nunique(dropna=True))
        ext = extent.get(str(label_int), {})
        rows.append(
            {
                "cluster_label": label_int,
                "is_noise": label_int == NOISE_LABEL,
                "n_origins": int(len(group)),
                "centroid_x_m": _round(ext.get("centroid_x_m")),
                "centroid_y_m": _round(ext.get("centroid_y_m")),
                "span_x_m": _round(ext.get("span_x_m")),
                "span_y_m": _round(ext.get("span_y_m")),
                "bbox_area_m2": _round(
                    float(ext.get("span_x_m", 0.0)) * float(ext.get("span_y_m", 0.0))
                ),
                "mean_nn_distance_m": _round(mean_nn),
                "occupied_grid_cells": cells,
                "grid_cells_per_origin": _round(cells / len(group)) if len(group) else None,
                "crs": METRIC_CRS,
            }
        )
    return pd.DataFrame(rows)


def _mean_nearest_neighbour(xy: np.ndarray) -> float | None:
    """Mean nearest-neighbour distance within one point set (metres)."""
    n = xy.shape[0]
    if n < 2:
        return None
    diff = xy[:, None, :] - xy[None, :, :]
    dist = np.sqrt((diff ** 2).sum(-1))
    np.fill_diagonal(dist, np.inf)
    return float(dist.min(axis=1).mean())


# ---------------------------------------------------------------------------
# Sensitivity comparison
# ---------------------------------------------------------------------------
def build_sensitivity_rows(
    result: ProfileValidationResult,
) -> list[dict[str, Any]]:
    """Flatten one (area, profile) result into sensitivity-comparison rows.

    One row per validated gap. The rows describe *differences* only; nothing here
    declares a configuration superior.
    """
    rows: list[dict[str, Any]] = []
    for gap_m in sorted(result.gap_summaries):
        summary = result.gap_summaries[gap_m]
        plan = result.fold_plans.get(gap_m)
        if plan is None:
            rows.append(
                {
                    "study_area_id": result.area_id,
                    "profile": result.profile,
                    "profile_label": result.profile_label,
                    "gap_m": int(gap_m),
                    "algorithm": result.reference.algorithm,
                    "n_clusters": result.reference.n_clusters,
                    "block_size_m": None,
                    "n_folds": None,
                    "n_folds_feasible": 0,
                    "mean_val_ari": None,
                    "min_val_ari": None,
                    "mean_val_nmi": None,
                    "mean_consistency": None,
                    "min_retention_fraction": None,
                    "total_excluded_training": None,
                    "n_validation_origins": 0,
                    "n_scored_validation_origins": 0,
                    "n_unassigned_validation_origins": 0,
                    "note": "no feasible Phase 8.3.1 configuration recorded",
                }
            )
            continue
        rows.append(
            {
                "study_area_id": result.area_id,
                "profile": result.profile,
                "profile_label": result.profile_label,
                "gap_m": int(gap_m),
                "algorithm": result.reference.algorithm,
                "n_clusters": result.reference.n_clusters,
                "block_size_m": float(plan.block_size_m),
                "n_folds": int(plan.n_folds),
                "n_folds_feasible": int(summary.n_folds_feasible) if summary else 0,
                "mean_val_ari": _round(summary.mean_val_ari) if summary else None,
                "min_val_ari": _round(summary.min_val_ari) if summary else None,
                "mean_val_nmi": _round(summary.mean_val_nmi) if summary else None,
                "mean_consistency": _round(summary.mean_consistency) if summary else None,
                "min_retention_fraction": (
                    _round(summary.min_retention_fraction) if summary else None
                ),
                "total_excluded_training": (
                    int(summary.total_excluded_training) if summary else None
                ),
                "n_validation_origins": int(summary.n_validation_origins) if summary else 0,
                "n_scored_validation_origins": (
                    int(summary.n_scored_validation_origins) if summary else 0
                ),
                "n_unassigned_validation_origins": (
                    int(summary.n_unassigned_validation_origins) if summary else 0
                ),
                "note": "descriptive sensitivity comparison only; no configuration is declared superior",
            }
        )
    return rows


# ---------------------------------------------------------------------------
# Top-level per-area/profile orchestration
# ---------------------------------------------------------------------------
def validate_area_profile(
    area_id: str,
    profile: str,
    root: Path | None = None,
    *,
    phase8_4_dir: Path | None = None,
    config: ValidationConfig = DEFAULT_VALIDATION_CONFIG,
) -> ProfileValidationResult:
    """Run the complete Phase 8.5 validation/profiling for one (area, profile)."""
    assert_allowed_area(area_id)
    reference = load_reference_clustering(area_id, profile, root, phase8_4_dir=phase8_4_dir)
    raw = load_profile_features(area_id, profile, root)
    metric, accounting = load_origin_cohort_metric(
        area_id, profile, root, config.spatial
    )

    limitations: list[str] = []
    if not reference.feasible or reference.n_clusters is None:
        limitations.append(
            "Phase 8.4 recorded no feasible recommended configuration for this "
            "(area, profile); no spatial stability score can be computed."
        )

    fold_plans: dict[int, SpatialFoldPlan | None] = {}
    fold_validations: dict[int, list[FoldValidation]] = {}
    gap_summaries: dict[int, GapValidationSummary | None] = {}
    pairwise: dict[int, dict[str, Any]] = {}
    recommendations: dict[int, dict[str, Any]] = {}

    for gap_m in config.gaps_m:
        try:
            recommendation = load_fold_recommendation(area_id, profile, gap_m, root)
        except MissingArtifactError as exc:
            limitations.append(
                f"Gap {gap_m} m could not be validated: {exc}"
            )
            fold_plans[gap_m] = None
            fold_validations[gap_m] = []
            gap_summaries[gap_m] = None
            continue

        recommendations[gap_m] = recommendation
        plan = build_spatial_fold_plan(
            area_id, profile, gap_m, recommendation, root, config=config.spatial
        )
        fold_plans[gap_m] = plan

        if plan is None:
            limitations.append(
                f"Gap {gap_m} m: Phase 8.3.1 recorded no feasible fold configuration "
                "for this (area, profile); the limitation is reported rather than "
                "forcing a stability score."
            )
            fold_validations[gap_m] = []
            gap_summaries[gap_m] = None
            continue

        if not plan.reconciliation.get("per_fold_counts_match", True):
            limitations.append(
                f"Gap {gap_m} m: reconstructed fold counts did not reconcile exactly "
                "with the Phase 8.3.1 diagnostics."
            )

        records: list[FoldValidation] = []
        train_label_maps: dict[int, dict[str, int]] = {}
        for fold_id in sorted(plan.folds):
            record = validate_spatial_fold(
                plan, fold_id, raw, reference, config=config.clustering
            )
            records.append(record)
            if record.feasible and record.train_labels:
                train_label_maps[fold_id] = record.train_labels
        fold_validations[gap_m] = records
        gap_summaries[gap_m] = summarize_gap(gap_m, records, plan)
        pairwise[gap_m] = pairwise_training_agreement(train_label_maps)

        n_feasible = sum(1 for r in records if r.feasible)
        if n_feasible < len(records):
            limitations.append(
                f"Gap {gap_m} m: {len(records) - n_feasible} of {len(records)} fold(s) "
                "were infeasible and are reported explicitly."
            )

    # --- descriptive profiling over the reference (full-data) clustering ---
    eligible_count = int(accounting.get("included_in_profile", len(reference.labels)))
    cluster_profiles = build_cluster_profiles(
        raw, reference.labels, reference.feature_names, eligible_count=eligible_count
    )
    cluster_sizes = build_cluster_sizes(reference.labels, eligible_count=eligible_count)
    geographic_summary = build_geographic_summary(metric, reference.labels)

    if {METRIC_X_COLUMN, METRIC_Y_COLUMN}.issubset(metric.columns):
        metric_xy = metric[[METRIC_X_COLUMN, METRIC_Y_COLUMN]].to_numpy(dtype="float64")
        excluded_missing_coordinates = int(
            (~np.isfinite(metric_xy).all(axis=1)).sum()
        )
    else:
        excluded_missing_coordinates = 0

    coverage = {
        "study_area_id": area_id,
        "profile": profile,
        "profile_label": PROFILE_LABELS[profile],
        "cohort": _inclusion_from_accounting(accounting),
        "documented_eligible_origins": int(DOCUMENTED_ELIGIBLE_ORIGINS.get(area_id, 0)),
        "reference_origins": int(reference.n_origins),
        "coordinate_origins": int(len(metric)),
        "excluded_missing_coordinates": excluded_missing_coordinates,
        "metric_crs": METRIC_CRS,
        "moran_i_reference_walkability_score": MORAN_I_REFERENCE.get(area_id),
        "moran_i_note": (
            "Recorded Moran's I describes the composite walkability_score only and "
            "is NOT recomputed here; it is context, not a feature-level "
            "autocorrelation range."
        ),
    }

    metadata = {
        "phase": "8.5",
        "phase_title": "Spatial-fold validation & descriptive profiling of Phase 8.4 clusters",
        "study_area_id": area_id,
        "profile": profile,
        "profile_label": PROFILE_LABELS[profile],
        "reference": reference.as_dict(),
        "inputs": {
            "phase8_4": dict(reference.source_paths),
            "phase8_3_1": {
                str(gap_m): recommendations.get(gap_m, {}).get("source_path")
                for gap_m in config.gaps_m
            },
            "feature_matrix": str(
                resolve_area_feature_paths(area_id, root)[
                    "dimension_features" if profile == PROFILE_DIMENSION else "indicator_features"
                ]
            ),
            "feature_metadata": str(resolve_area_feature_paths(area_id, root)["feature_metadata"]),
        },
        "assignment_methods": {
            "kmeans_native_predict": ASSIGNMENT_METHODS["kmeans_native_predict"],
            "agglomerative_nearest_training_centroid": ASSIGNMENT_METHODS[
                "agglomerative_nearest_training_centroid"
            ],
            "unsupported": ASSIGNMENT_METHODS["unsupported"],
        },
        "fold_plans": {
            str(gap_m): (plan.as_dict() if plan else None)
            for gap_m, plan in fold_plans.items()
        },
        "gap_summaries": {
            str(gap_m): (summary.as_dict() if summary else None)
            for gap_m, summary in gap_summaries.items()
        },
        "coverage": coverage,
        "caveats": {
            "area": VALIDATION_CAVEATS.get(area_id, []),
            "global": VALIDATION_CAVEATS["global"],
        },
        "gap_interpretation": GAP_INTERPRETATION_NOTE,
        "config": config.as_dict(),
        "reproducibility": {
            "generated_at_utc": _generated_at(),
            "software_versions": _software_versions(),
            "clustering_reproducibility": build_reproducibility_metadata(config.clustering),
            "inputs": "read-only Phase 8.4 clustering outputs + Phase 8.3.1 fold design",
            "inputs_modified": False,
        },
    }

    return ProfileValidationResult(
        area_id=area_id,
        profile=profile,
        profile_label=PROFILE_LABELS[profile],
        reference=reference,
        fold_plans=fold_plans,
        fold_validations=fold_validations,
        gap_summaries=gap_summaries,
        pairwise_training_agreement=pairwise,
        coverage=coverage,
        cluster_profiles=cluster_profiles,
        cluster_sizes=cluster_sizes,
        geographic_summary=geographic_summary,
        limitations=limitations,
        metadata=metadata,
    )


# ---------------------------------------------------------------------------
# Output writing
# ---------------------------------------------------------------------------
def _fold_frame(result: ProfileValidationResult) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for gap_m in sorted(result.fold_validations):
        for record in result.fold_validations[gap_m]:
            rows.append(record.as_dict())
    return pd.DataFrame(rows)


def _gap_comparison_frame(result: ProfileValidationResult) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for gap_m in sorted(result.gap_summaries):
        summary = result.gap_summaries[gap_m]
        plan = result.fold_plans.get(gap_m)
        if summary is None:
            rows.append(
                {
                    "study_area_id": result.area_id,
                    "profile": result.profile,
                    "gap_m": int(gap_m),
                    "block_size_m": None,
                    "n_folds": None,
                    "n_folds_feasible": 0,
                    "n_folds_infeasible": 0,
                    "mean_val_ari": None,
                    "min_val_ari": None,
                    "mean_val_nmi": None,
                    "mean_consistency": None,
                    "pooled_consistency": None,
                    "min_retention_fraction": None,
                    "total_excluded_training": None,
                    "n_validation_origins": 0,
                    "n_scored_validation_origins": 0,
                    "n_unassigned_validation_origins": 0,
                    "note": "no feasible Phase 8.3.1 configuration recorded",
                }
            )
            continue
        rows.append(
            {
                "study_area_id": result.area_id,
                "profile": result.profile,
                "gap_m": int(gap_m),
                "block_size_m": float(plan.block_size_m) if plan else None,
                "n_folds": int(plan.n_folds) if plan else None,
                "n_folds_feasible": int(summary.n_folds_feasible),
                "n_folds_infeasible": int(summary.n_folds_infeasible),
                "mean_val_ari": _round(summary.mean_val_ari),
                "min_val_ari": _round(summary.min_val_ari),
                "mean_val_nmi": _round(summary.mean_val_nmi),
                "mean_consistency": _round(summary.mean_consistency),
                "pooled_consistency": _round(summary.pooled_consistency),
                "min_retention_fraction": _round(summary.min_retention_fraction),
                "total_excluded_training": int(summary.total_excluded_training),
                "n_validation_origins": int(summary.n_validation_origins),
                "n_scored_validation_origins": int(summary.n_scored_validation_origins),
                "n_unassigned_validation_origins": int(summary.n_unassigned_validation_origins),
                "note": "descriptive comparison only; the gap is a sensitivity configuration",
            }
        )
    return pd.DataFrame(rows)


def write_profile_validation_outputs(
    result: ProfileValidationResult, out_dir: Path
) -> dict[str, Path]:
    """Write one (area, profile) validation result; never touches source data."""
    assert_allowed_area(result.area_id)
    stem = _profile_stem(result.area_id, result.profile)
    profile_dir = out_dir / result.area_id / result.profile_label
    profile_dir.mkdir(parents=True, exist_ok=True)

    paths = {
        "spatial_fold_validation": profile_dir / f"{stem}_spatial_fold_validation.csv",
        "gap_comparison": profile_dir / f"{stem}_gap_comparison.csv",
        "stability_summary": profile_dir / f"{stem}_stability_summary.json",
        "cluster_profiles": profile_dir / f"{stem}_cluster_profiles.csv",
        "cluster_sizes": profile_dir / f"{stem}_cluster_sizes.csv",
        "geographic_summary": profile_dir / f"{stem}_geographic_summary.csv",
        "validation_coverage": profile_dir / f"{stem}_validation_coverage.json",
        "metadata": profile_dir / f"{stem}_validation_metadata.json",
    }

    _fold_frame(result).to_csv(paths["spatial_fold_validation"], index=False)
    _gap_comparison_frame(result).to_csv(paths["gap_comparison"], index=False)
    result.cluster_profiles.to_csv(paths["cluster_profiles"], index=False)
    result.cluster_sizes.to_csv(paths["cluster_sizes"], index=False)
    result.geographic_summary.to_csv(paths["geographic_summary"], index=False)
    paths["validation_coverage"].write_text(
        json.dumps(result.coverage, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    paths["stability_summary"].write_text(
        json.dumps(
            {
                "phase": "8.5",
                "study_area_id": result.area_id,
                "profile": result.profile,
                "profile_label": result.profile_label,
                "reference": result.reference.as_dict(),
                "gap_summaries": {
                    str(gap_m): (summary.as_dict() if summary else None)
                    for gap_m, summary in result.gap_summaries.items()
                },
                "pairwise_training_agreement": {
                    str(gap_m): agreement
                    for gap_m, agreement in result.pairwise_training_agreement.items()
                },
                "limitations": list(result.limitations),
                "caveats": {
                    "area": VALIDATION_CAVEATS.get(result.area_id, []),
                    "global": VALIDATION_CAVEATS["global"],
                },
                "gap_interpretation": GAP_INTERPRETATION_NOTE,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    paths["metadata"].write_text(
        json.dumps(result.metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return paths


def write_cross_area_validation_summary(
    area_summaries: list[dict[str, Any]],
    sensitivity_rows: list[dict[str, Any]],
    out_dir: Path,
    *,
    config: ValidationConfig = DEFAULT_VALIDATION_CONFIG,
) -> dict[str, Path]:
    """Write the Phase 8.5 cross-area summary and sensitivity comparison."""
    out_dir.mkdir(parents=True, exist_ok=True)
    sensitivity_path = out_dir / "phase8_5_sensitivity_comparison.csv"
    pd.DataFrame(sensitivity_rows).to_csv(sensitivity_path, index=False)

    summary_path = out_dir / "phase8_5_summary.json"
    payload = {
        "phase": "8.5",
        "phase_title": "Spatial-fold validation & descriptive profiling of Phase 8.4 clusters",
        "profile_separation": (
            "Dimension-level and indicator-level validation are independent and are "
            "never merged; study areas are never combined into a single validation "
            "population."
        ),
        "read_only_inputs": (
            "All Phase 8.4 clustering outputs and Phase 8.3.1 fold designs are read "
            "only. No Phase 2–8.4 artifact is modified."
        ),
        "reference_clustering_role": (
            "The Phase 8.4 baseline clustering is a DESCRIPTIVE REFERENCE for "
            "comparison, not independent ground truth. Its validation labels are "
            "never used as training targets."
        ),
        "target_exclusion": (
            "walkability_score is never a clustering feature, a validation target or "
            "ground truth."
        ),
        "gaps_validated": [int(g) for g in config.gaps_m],
        "gap_interpretation": GAP_INTERPRETATION_NOTE,
        "spatial_crs": METRIC_CRS,
        "spatial_gap_candidates_m": [int(g) for g in SPATIAL_GAP_CANDIDATES_M],
        "separation_reference_m": float(SEPARATION_REFERENCE_M),
        "assignment_methods": dict(ASSIGNMENT_METHODS),
        "stability_metrics": [
            "adjusted_rand_index",
            "normalized_mutual_info (where meaningful)",
            "best-permutation agreement fraction",
            "feasible folds",
            "cluster count / cluster-size distribution",
            "unassigned validation origins",
            "training retention / excluded-origin counts",
        ],
        "comparison_types": {
            "same_origins": "ARI/NMI between two fold-trained clusterings on shared training origins",
            "held_out_vs_reference": "ARI/NMI/agreement between held-out assignments and the descriptive Phase 8.4 reference",
            "across_folds": "distribution of held-out-vs-reference scores across spatial folds",
        },
        "caveats": VALIDATION_CAVEATS,
        "config": config.as_dict(),
        "reproducibility": {
            "generated_at_utc": _generated_at(),
            "software_versions": _software_versions(),
            "inputs_modified": False,
        },
        "areas": list(area_summaries),
    }
    summary_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return {"summary": summary_path, "sensitivity_comparison": sensitivity_path}


def build_area_summary_entry(result: ProfileValidationResult) -> dict[str, Any]:
    """Build the compact cross-area summary entry for one (area, profile)."""
    return {
        "study_area_id": result.area_id,
        "profile": result.profile,
        "profile_label": result.profile_label,
        "reference": result.reference.as_dict(),
        "coverage": result.coverage,
        "gap_summaries": {
            str(gap_m): (summary.as_dict() if summary else None)
            for gap_m, summary in result.gap_summaries.items()
        },
        "limitations": list(result.limitations),
        "caveats": {
            "area": VALIDATION_CAVEATS.get(result.area_id, []),
            "global": VALIDATION_CAVEATS["global"],
        },
    }


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def run_phase8_5(
    areas: tuple[str, ...] = ALLOWED_STUDY_AREAS,
    root: Path | None = None,
    config: ValidationConfig = DEFAULT_VALIDATION_CONFIG,
    output_dir: Path | None = None,
    *,
    phase8_4_dir: Path | None = None,
) -> dict[str, Any]:
    """Run the Phase 8.5 validation/profiling pipeline for the given areas.

    For each area and each Phase 8.1 profile (dimension / indicator) the Phase 8.4
    baseline clustering is validated under the Phase 8.3.1 whole-block spatial
    folds for every configured gap, and descriptive cluster/geographic profiles are
    written. Study areas are never pooled.
    """
    from geospatial.config.loader import get_project_root

    project_root = root or get_project_root()
    for area in areas:
        assert_allowed_area(area)

    out_dir = output_dir or resolve_phase8_5_output_dir(project_root)
    out_dir.mkdir(parents=True, exist_ok=True)

    results: list[ProfileValidationResult] = []
    area_summaries: list[dict[str, Any]] = []
    sensitivity_rows: list[dict[str, Any]] = []

    for area in areas:
        for profile in (PROFILE_DIMENSION, PROFILE_INDICATOR):
            result = validate_area_profile(
                area,
                profile,
                project_root,
                phase8_4_dir=phase8_4_dir,
                config=config,
            )
            write_profile_validation_outputs(result, out_dir)
            results.append(result)
            area_summaries.append(build_area_summary_entry(result))
            sensitivity_rows.extend(build_sensitivity_rows(result))

    written = write_cross_area_validation_summary(
        area_summaries, sensitivity_rows, out_dir, config=config
    )
    return {
        "phase": "8.5",
        "output_dir": out_dir,
        "summary_path": written["summary"],
        "sensitivity_path": written["sensitivity_comparison"],
        "results": results,
        "area_summaries": area_summaries,
        "sensitivity_rows": sensitivity_rows,
        "config": config.as_dict(),
    }


__all__ = [
    # constants
    "OUTPUT_SUBDIR",
    "DEFAULT_VALIDATION_GAPS_M",
    "GAP_DIR_STEM",
    "MIN_ORIGINS_FOR_SCORE",
    "MIN_CLUSTERS_FOR_SCORE",
    "ASSIGNMENT_METHODS",
    "VALIDATION_CAVEATS",
    "GAP_INTERPRETATION_NOTE",
    # errors
    "ClusteringValidationError",
    "MissingArtifactError",
    "UnsupportedAssignmentError",
    # config
    "ValidationConfig",
    "DEFAULT_VALIDATION_CONFIG",
    # containers
    "ReferenceClustering",
    "SpatialFoldPlan",
    "FoldValidation",
    "GapValidationSummary",
    "ProfileValidationResult",
    "HeldOutAssignment",
    # paths
    "resolve_phase8_5_output_dir",
    "resolve_phase8_3_1_dir",
    "resolve_diagnostics_path",
    "resolve_reference_clustering_dir",
    # loading
    "load_reference_clustering",
    "load_fold_recommendation",
    # folds
    "build_spatial_fold_plan",
    "validate_spatial_fold",
    "summarize_gap",
    "pairwise_training_agreement",
    # assignment
    "assign_held_out_labels",
    # metrics
    "label_invariant_agreement",
    "compare_clusterings",
    # profiling
    "build_cluster_profiles",
    "build_cluster_sizes",
    "build_geographic_summary",
    # sensitivity
    "build_sensitivity_rows",
    "build_area_summary_entry",
    # writers
    "write_profile_validation_outputs",
    "write_cross_area_validation_summary",
    # pipeline
    "validate_area_profile",
    "run_phase8_5",
]
