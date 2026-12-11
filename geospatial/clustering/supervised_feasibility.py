"""Phase 8.7 — Supervised prediction feasibility assessment.

This module is an **assessment-only** layer. It does **not** train any
supervised model, does **not** fabricate target labels, and does **not** download
external data. It answers one narrow, auditable question: *can a supervised
machine-learning task be scientifically justified with the data the project
already holds, and if not, what independent target data would be required?*

What this module is **not**:

- It is **not** a model-training phase. No regressor, classifier or target
  encoder is ever fit.
- It is **not** ground-truth discovery. A mathematically derived score, a
  clustering label, or a feature-derived category is never accepted as an
  independent supervised target.
- It is **not** an external-data acquisition phase. External candidates are
  inventoried and clearly marked *unverified*; nothing is downloaded.

Design guardrails (Phase 8.7):

- **Read-only inputs.** Only Phase 8.1 cohort metadata (eligible-origin counts)
  is read, and never written. All Phase 8.7 output lives under
  ``data/processed/ml/phase8_7/``.
- **The composite is never a target.** ``walkability_score`` is an exact
  weighted sum of the four dimension scores; predicting it from its own
  components is formula reconstruction, not independent prediction.
- **Derived quantities are rejected.** ``walkability_class``, the four dimension
  scores, the equity flags and the data-quality descriptors are analytical
  quantities, not observed outcomes.
- **Cluster labels are not ground truth.** The Phase 8.4 clustering is an
  exploratory, descriptive grouping.
- **Study areas are never combined.** Each area is assessed on its own
  population; ``obour_city_nuca`` is never loaded or permitted.
- **No imputation.** A missing target observation is reported as a coverage gap,
  never filled.
- **No fabricated performance.** No predictive-performance metric is ever
  claimed without a valid independent target.

Reference: the Phase 8.0 readiness audit
(``docs/phase8/phase8_0_ml_readiness_audit.md``) established that no independent
observed target exists in the repository; Phase 8.7 turns that one-line verdict
into a reproducible, auditable assessment layer.
"""

from __future__ import annotations

import json
import math
import platform
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import pandas as pd

from geospatial.clustering.feature_matrix import (
    ALLOWED_STUDY_AREAS,
    DIMENSION_FEATURES,
    FORBIDDEN_FEATURE_COLUMNS,
    INDICATOR_FEATURES,
    ORIGIN_ID,
    SOURCE_LIMITATION_CONTEXT,
    UNAVAILABLE_STUDY_AREAS,
    assert_allowed_area,
)
from geospatial.clustering.feature_quality import (
    PROFILE_DIMENSION,
    PROFILE_INDICATOR,
    PROFILE_LABELS,
    resolve_area_feature_paths,
)
from geospatial.clustering.clustering_validation import (
    VALIDATION_CAVEATS,
)
from geospatial.clustering.spatial_validation import (
    BLOCK_ID_COLUMN,
    DOCUMENTED_ELIGIBLE_ORIGINS,
    FOLD_ID_COLUMN,
    MORAN_I_REFERENCE,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
#: Phase 8.7 output subdirectory (never overlaps Phase 8.1–8.6).
OUTPUT_SUBDIR: str = "phase8_7"

PHASE: str = "8.7"
PHASE_TITLE: str = "Supervised prediction feasibility assessment"

# --- Readiness statuses -----------------------------------------------------
READINESS_READY: str = "ready"
READINESS_CONDITIONALLY_READY: str = "conditionally_ready"
READINESS_NOT_READY: str = "not_ready"
READINESS_INSUFFICIENT_EVIDENCE: str = "insufficient_evidence"

READINESS_STATUSES: tuple[str, ...] = (
    READINESS_READY,
    READINESS_CONDITIONALLY_READY,
    READINESS_NOT_READY,
    READINESS_INSUFFICIENT_EVIDENCE,
)

# --- Target independence verdicts -------------------------------------------
#: An externally observed outcome, independent of the project features.
TARGET_VERDICT_INDEPENDENT: str = "independent_observed"
#: An exact/near-exact mathematical function of the project features.
TARGET_VERDICT_DERIVED: str = "derived_from_features"
#: An unsupervised clustering label — never ground truth.
TARGET_VERDICT_LABEL: str = "unsupervised_label_not_ground_truth"
#: An analytical input (e.g. allocated population), not an observed outcome.
TARGET_VERDICT_INPUT: str = "analytical_input_not_outcome"
#: An operational / data-quality descriptor, not an outcome.
TARGET_VERDICT_DESCRIPTOR: str = "operational_descriptor"
#: No evidence supplied; independence cannot be asserted (conservative).
TARGET_VERDICT_UNKNOWN: str = "unknown_no_evidence"

TARGET_VERDICTS: tuple[str, ...] = (
    TARGET_VERDICT_INDEPENDENT,
    TARGET_VERDICT_DERIVED,
    TARGET_VERDICT_LABEL,
    TARGET_VERDICT_INPUT,
    TARGET_VERDICT_DESCRIPTOR,
    TARGET_VERDICT_UNKNOWN,
)

# --- Supported supervised tasks ---------------------------------------------
TASK_REGRESSION: str = "regression"
TASK_CLASSIFICATION: str = "classification"
TASK_NEITHER: str = "neither"

SUPPORTED_TASKS: tuple[str, ...] = (TASK_REGRESSION, TASK_CLASSIFICATION, TASK_NEITHER)

# --- Leakage kinds ----------------------------------------------------------
LEAKAGE_TARGET_FEATURE_OVERLAP: str = "target_feature_overlap"
LEAKAGE_DIRECT_DERIVATION: str = "direct_mathematical_derivation"
LEAKAGE_PROXY: str = "proxy_leakage"
LEAKAGE_SPATIAL: str = "spatial_leakage"
LEAKAGE_TEMPORAL: str = "temporal_leakage"
LEAKAGE_GEOGRAPHIC_MATCHING: str = "geographic_matching_risk"
LEAKAGE_INSUFFICIENT_COVERAGE: str = "insufficient_target_coverage"
LEAKAGE_DUPLICATE_OBSERVATIONS: str = "duplicate_or_conflicting_observations"
LEAKAGE_INCOMPATIBLE_PERIODS: str = "incompatible_measurement_periods"

LEAKAGE_KINDS: tuple[str, ...] = (
    LEAKAGE_TARGET_FEATURE_OVERLAP,
    LEAKAGE_DIRECT_DERIVATION,
    LEAKAGE_PROXY,
    LEAKAGE_SPATIAL,
    LEAKAGE_TEMPORAL,
    LEAKAGE_GEOGRAPHIC_MATCHING,
    LEAKAGE_INSUFFICIENT_COVERAGE,
    LEAKAGE_DUPLICATE_OBSERVATIONS,
    LEAKAGE_INCOMPATIBLE_PERIODS,
)

# --- Leakage severities -----------------------------------------------------
SEVERITY_BLOCKING: str = "blocking"
SEVERITY_HIGH: str = "high"
SEVERITY_MEDIUM: str = "medium"
SEVERITY_INFO: str = "info"

SEVERITIES: tuple[str, ...] = (
    SEVERITY_BLOCKING,
    SEVERITY_HIGH,
    SEVERITY_MEDIUM,
    SEVERITY_INFO,
)

# --- Leakage assessment statuses (fail-closed tri-state) --------------------
#: A leakage condition was positively detected by a check that actually ran.
LEAKAGE_STATUS_DETECTED: str = "leakage_detected"
#: Every required check ran and positively returned "no leakage".
LEAKAGE_STATUS_CLEAR: str = "no_leakage_detected"
#: A required check could not be evaluated (missing evidence or skipped), so
#: leakage-freedom can **not** be certified. This is never a pass.
LEAKAGE_STATUS_UNABLE: str = "unable_to_assess"

LEAKAGE_STATUSES: tuple[str, ...] = (
    LEAKAGE_STATUS_DETECTED,
    LEAKAGE_STATUS_CLEAR,
    LEAKAGE_STATUS_UNABLE,
)

#: Leakage checks that **gate** the leakage-free claim. If any of these cannot
#: be evaluated, the suite returns :data:`LEAKAGE_STATUS_UNABLE` and
#: ``leakage_free=False`` — the absence of a detection is never treated as a pass.
REQUIRED_LEAKAGE_CHECKS: tuple[str, ...] = (
    LEAKAGE_TARGET_FEATURE_OVERLAP,
    LEAKAGE_DIRECT_DERIVATION,
    LEAKAGE_PROXY,
    LEAKAGE_SPATIAL,
    LEAKAGE_TEMPORAL,
    LEAKAGE_GEOGRAPHIC_MATCHING,
    LEAKAGE_INSUFFICIENT_COVERAGE,
    LEAKAGE_DUPLICATE_OBSERVATIONS,
)

#: Advisory, non-gating checks. When one of these cannot be evaluated the suite
#: records it and discloses it, but it does **not** by itself invalidate the
#: leakage-free claim. A *detection* from an optional check still blocks.
#:
#: ``incompatible_measurement_periods`` is advisory because the gate-bearing
#: ``temporal_leakage`` check already compares the candidate's reference year
#: against the feature period; the within-target consistency diagnostic is an
#: additional signal that needs per-observation years, which are often
#: unavailable.
OPTIONAL_LEAKAGE_CHECKS: tuple[str, ...] = (LEAKAGE_INCOMPATIBLE_PERIODS,)

#: Key under which the project-wide (global) validation caveats are stored in
#: ``clustering_validation.VALIDATION_CAVEATS``.
GLOBAL_CAVEAT_KEY: str = "global"

# --- External verification statuses -----------------------------------------
#: A source the project already consumes. It exists, but it is an *input* of
#: the walkability/equity pipeline and therefore **not independent** of the
#: project features — it can never serve as an external validation target.
VERIFICATION_VERIFIED_SOURCE_NOT_INDEPENDENT: str = "verified_source_not_independent"
#: A candidate data opportunity. Availability, coverage and licence are
#: **not** asserted — this is a proposal requiring separate verification.
VERIFICATION_PROPOSED_NOT_VERIFIED: str = "proposed_candidate_not_verified"

#: Documented composite formula, quoted from ``geospatial/config/walkability.yaml``.
WALKABILITY_COMPOSITE_FORMULA: str = (
    "walkability_score = 0.40*accessibility_score + 0.20*connectivity_score + "
    "0.20*service_diversity_score + 0.20*network_density_score"
)

#: Temporal provenance of the project features. Kept as documented context so a
#: candidate target can be checked for period compatibility (read-only).
FEATURE_MEASUREMENT_CONTEXT: str = (
    "Features mix OSM live extracts (retrieved 2026) with WorldPop 2020 and "
    "HDX/CAPMAS COD-AB v01 (2017). No single feature 'year' exists; temporal "
    "compatibility must be judged against this documented range."
)

#: Safeguards carried verbatim into every Phase 8.7 machine-readable output.
FEASIBILITY_SAFEGUARDS: tuple[str, ...] = (
    "Assessment only — no supervised model is trained.",
    "No target label or observation is fabricated.",
    "walkability_score is never a target, a feature, an explanatory variable or "
    "an importance source.",
    "The four dimension scores and the derived classification are analytical "
    "quantities, not independent targets.",
    "Phase 8.4 cluster labels are an exploratory grouping, not supervised "
    "ground truth.",
    "No imputation of missing target observations is performed.",
    "No external dataset is downloaded in this phase.",
    "No predictive performance is claimed without a valid independent target.",
    "Study areas are kept separate; obour_city_nuca is never loaded.",
    "Existing Phase 8.1–8.6 artifacts and Phase 2–5 outputs are read-only.",
)

#: Areas explicitly rejected by Phase 8.7 (documented but unavailable).
REJECTED_STUDY_AREAS: tuple[str, ...] = UNAVAILABLE_STUDY_AREAS

#: Phase 8.1 metadata file suffix used only to read cohort sizes (read-only).
_PHASE8_1_METADATA_SUFFIX: str = "feature_metadata.csv"


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class SupervisedFeasibilityError(ValueError):
    """Base class for Phase 8.7 feasibility-assessment failures."""


class DerivedTargetError(SupervisedFeasibilityError):
    """Raised when a derived/non-independent quantity is proposed as a target."""


class TargetLeakageError(SupervisedFeasibilityError):
    """Raised when a proposed target overlaps the explanatory features."""


class InsufficientTargetDataError(SupervisedFeasibilityError):
    """Raised when a target frame cannot support a coverage/duplication check."""


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FeasibilityConfig:
    """Documented, reproducible Phase 8.7 thresholds.

    Every threshold is explicit and applied uniformly. None is tuned to force a
    particular verdict: the classification is driven by the *evidence*, and the
    blocking condition (absence of an independent target) is a scientific fact,
    not a threshold choice.
    """

    # --- Target coverage ---------------------------------------------------
    #: Minimum fraction of eligible origins that must carry a target value
    #: before a within-area model can be contemplated at all.
    min_required_coverage_fraction: float = 0.60
    #: Coverage at or above which the coverage condition is fully satisfied.
    recommended_coverage_fraction: float = 0.80
    #: Minimum number of distinct target observations required.
    min_required_target_observations: int = 50

    # --- Temporal compatibility -------------------------------------------
    #: Reference measurement year of the project features (WorldPop 2020).
    reference_measurement_year: int = 2020
    #: Maximum acceptable |target_year - reference_year| for a compatible join.
    max_measurement_year_gap: int = 3

    #: Spatial-gap sensitivity configurations referenced from Phase 8.5.
    gaps_m: tuple[int, ...] = (0, 500)

    def as_dict(self) -> dict[str, Any]:
        """Return the settings as a plain, JSON-safe mapping."""
        return {
            "min_required_coverage_fraction": float(self.min_required_coverage_fraction),
            "recommended_coverage_fraction": float(self.recommended_coverage_fraction),
            "min_required_target_observations": int(self.min_required_target_observations),
            "reference_measurement_year": int(self.reference_measurement_year),
            "max_measurement_year_gap": int(self.max_measurement_year_gap),
            "gaps_m": [int(g) for g in self.gaps_m],
        }


DEFAULT_CONFIG = FeasibilityConfig()


# ---------------------------------------------------------------------------
# Small numeric / metadata helpers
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


def _generated_at() -> str:
    return datetime.now(timezone.utc).isoformat()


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


# ---------------------------------------------------------------------------
# Target candidate registry
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class TargetAssessment:
    """A documented assessment of one candidate supervised target."""

    target_name: str
    verdict: str
    independent: bool
    supports_task: str
    rationale: str
    derived_from: tuple[str, ...] = ()
    source_ref: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "target_name": self.target_name,
            "verdict": self.verdict,
            "independent": bool(self.independent),
            "supports_task": self.supports_task,
            "rationale": self.rationale,
            "derived_from": list(self.derived_from),
            "source_ref": self.source_ref,
        }


#: Documented, read-from-source assessments of the project's own candidate
#: targets. Every one of these is **not** an independent observed outcome.
DERIVED_TARGET_ASSESSMENTS: tuple[TargetAssessment, ...] = (
    TargetAssessment(
        target_name="walkability_score",
        verdict=TARGET_VERDICT_DERIVED,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale=(
            "Exact deterministic weighted sum of the four dimension scores. "
            "Any model predicting it from those components is performing "
            "formula reconstruction, not independent predictive validation."
        ),
        derived_from=DIMENSION_FEATURES,
        source_ref="geospatial/config/walkability.yaml; docs/phase8/phase8_0_ml_readiness_audit.md §7",
    ),
    TargetAssessment(
        target_name="walkability_class",
        verdict=TARGET_VERDICT_DERIVED,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale=(
            "Discretised form of the composite walkability_score; carries the "
            "same circularity and adds only threshold-boundary artefacts."
        ),
        derived_from=("walkability_score",),
        source_ref="geospatial/config/walkability.yaml",
    ),
    TargetAssessment(
        target_name="accessibility_score",
        verdict=TARGET_VERDICT_DERIVED,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale=(
            "Deterministic capped-ratio aggregation of the accessibility time-band "
            "indicators, which are themselves features."
        ),
        derived_from=("acc_band_5m_score", "acc_band_10m_score", "acc_band_15m_score"),
        source_ref="geospatial/scoring/dimensions.py; geospatial/scoring/normalization.py",
    ),
    TargetAssessment(
        target_name="connectivity_score",
        verdict=TARGET_VERDICT_DERIVED,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale=(
            "Deterministic aggregation of five connectivity indicators that are "
            "themselves features."
        ),
        derived_from=(
            "local_real_nodes",
            "local_intersections_3plus",
            "intersection_density_per_sqkm",
            "three_way_plus_pct",
            "non_dead_end_pct",
        ),
        source_ref="geospatial/scoring/dimensions.py",
    ),
    TargetAssessment(
        target_name="service_diversity_score",
        verdict=TARGET_VERDICT_DERIVED,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale=(
            "Deterministic function of active_categories_15m, which is a feature."
        ),
        derived_from=("active_categories_15m",),
        source_ref="geospatial/scoring/dimensions.py",
    ),
    TargetAssessment(
        target_name="network_density_score",
        verdict=TARGET_VERDICT_DERIVED,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale=(
            "Deterministic function of the local network length / density "
            "indicators, which are features."
        ),
        derived_from=("local_physical_length_km", "local_network_density_km_per_sqkm"),
        source_ref="geospatial/scoring/dimensions.py",
    ),
    TargetAssessment(
        target_name="allocated_population",
        verdict=TARGET_VERDICT_INPUT,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale=(
            "A WorldPop-derived analytical *input* used to weight accessibility, "
            "not an observed outcome. Predicting it from accessibility inverts "
            "causality and is not a walkability target."
        ),
        derived_from=("WorldPop 2020 modelled population",),
        source_ref="geospatial/config/equity.yaml; docs/phase8/phase8_0_ml_readiness_audit.md §7",
    ),
    TargetAssessment(
        target_name="is_zero_access_15m",
        verdict=TARGET_VERDICT_DERIVED,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale=(
            "Rule-derived from the accessibility signal; predicting it from the "
            "same accessibility features is reconstruction."
        ),
        derived_from=("reachable_total_15m",),
        source_ref="geospatial/config/equity.yaml",
    ),
    TargetAssessment(
        target_name="is_below_3_pois_15m",
        verdict=TARGET_VERDICT_DERIVED,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale="Rule-derived accessibility threshold flag, not an observation.",
        derived_from=("reachable_total_15m",),
        source_ref="geospatial/config/equity.yaml",
    ),
    TargetAssessment(
        target_name="is_low_acc_score",
        verdict=TARGET_VERDICT_DERIVED,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale="Rule-derived accessibility-score flag, not an observation.",
        derived_from=("accessibility_score",),
        source_ref="geospatial/config/equity.yaml",
    ),
    TargetAssessment(
        target_name="cluster_label",
        verdict=TARGET_VERDICT_LABEL,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale=(
            "An exploratory Phase 8.4 clustering label. It is produced by an "
            "unsupervised algorithm over the same features and is never ground "
            "truth; using it as a classification target would be circular."
        ),
        derived_from=tuple(),
        source_ref="geospatial/clustering/unsupervised_clustering.py",
    ),
    TargetAssessment(
        target_name="score_completeness",
        verdict=TARGET_VERDICT_DESCRIPTOR,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale="A data-quality descriptor, not an outcome.",
        derived_from=tuple(),
        source_ref="geospatial/scoring/",
    ),
    TargetAssessment(
        target_name="data_confidence",
        verdict=TARGET_VERDICT_DESCRIPTOR,
        independent=False,
        supports_task=TASK_NEITHER,
        rationale="An operational provenance descriptor, not an outcome.",
        derived_from=tuple(),
        source_ref="geospatial/scoring/",
    ),
)

#: Lookup by target name.
TARGET_REGISTRY: dict[str, TargetAssessment] = {
    a.target_name: a for a in DERIVED_TARGET_ASSESSMENTS
}

#: Every project column that can never be an independent supervised target
#: (the forbidden-feature set plus the four dimension scores and composites).
NON_TARGET_COLUMNS: frozenset[str] = frozenset(
    set(FORBIDDEN_FEATURE_COLUMNS)
    | set(DIMENSION_FEATURES)
    | set(INDICATOR_FEATURES)
    | {"walkability_score", "walkability_class", "cluster_label"}
)


# ---------------------------------------------------------------------------
# Target independence evaluation + guards
# ---------------------------------------------------------------------------
def evaluate_target_candidate(
    target_name: str,
    *,
    feature_names: Sequence[str] = (),
) -> dict[str, Any]:
    """Return a documented independence assessment for one candidate target.

    The verdict is drawn from :data:`TARGET_REGISTRY` when the target is a known
    project column; otherwise the feature list is inspected. An unknown target
    with no supporting evidence is conservatively reported as
    ``unknown_no_evidence`` with ``independent=False`` — independence is never
    asserted by default.
    """
    features = set(map(str, feature_names))
    entry = TARGET_REGISTRY.get(target_name)

    feature_overlap: list[str] = []
    if target_name in features:
        feature_overlap.append(target_name)
    if target_name in FORBIDDEN_FEATURE_COLUMNS:
        feature_overlap.append(target_name)

    if entry is not None:
        verdict = entry.verdict
        independent = entry.independent
        rationale = entry.rationale
        derived_from = list(entry.derived_from)
        supports_task = entry.supports_task
        source_ref = entry.source_ref
    elif target_name in features:
        verdict = TARGET_VERDICT_DERIVED
        independent = False
        rationale = (
            "The proposed target is itself an explanatory feature; predicting it "
            "from the feature set is target-feature leakage."
        )
        derived_from = []
        supports_task = TASK_NEITHER
        source_ref = "Phase 8.1 feature profile"
    elif target_name in NON_TARGET_COLUMNS:
        verdict = TARGET_VERDICT_DERIVED
        independent = False
        rationale = (
            "The proposed target is a known project-derived column and is not an "
            "independent observed outcome."
        )
        derived_from = []
        supports_task = TASK_NEITHER
        source_ref = "Phase 8.1 forbidden-column set"
    else:
        verdict = TARGET_VERDICT_UNKNOWN
        independent = False
        rationale = (
            "No evidence was supplied that this quantity is an independent "
            "observed outcome. Independence is never asserted without evidence."
        )
        derived_from = []
        supports_task = TASK_NEITHER
        source_ref = ""

    return {
        "target_name": target_name,
        "verdict": verdict,
        "independent": bool(independent),
        "supports_task": supports_task,
        "rationale": rationale,
        "derived_from": derived_from,
        "feature_overlap": sorted(set(feature_overlap)),
        "source_ref": source_ref,
    }


def assert_independent_target(target_name: str) -> None:
    """Raise :class:`DerivedTargetError` if ``target_name`` is not independent."""
    assessment = evaluate_target_candidate(target_name)
    if not assessment["independent"]:
        raise DerivedTargetError(
            f"Target '{target_name}' is not an independent observed outcome "
            f"(verdict={assessment['verdict']}). {assessment['rationale']}"
        )


def assert_target_not_feature(
    target_name: str, feature_names: Sequence[str]
) -> None:
    """Raise :class:`TargetLeakageError` if the target overlaps the features."""
    features = set(map(str, feature_names))
    if target_name in features or target_name in FORBIDDEN_FEATURE_COLUMNS:
        raise TargetLeakageError(
            f"Target '{target_name}' overlaps the explanatory feature set; using "
            "it as a target would leak the label into the predictors."
        )


# ---------------------------------------------------------------------------
# Leakage checks
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class LeakageFinding:
    """One leakage check outcome.

    ``evaluated`` records whether the check could actually reach a verdict for
    the supplied evidence. A finding with ``evaluated=False`` is **neither** a
    detection **nor** a pass: the evidence required to evaluate the condition
    was unavailable, so the check must be treated as *unable to assess*. This is
    the fail-closed primitive the leakage suite depends on.
    """

    kind: str
    severity: str
    detected: bool
    detail: str
    evaluated: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "severity": self.severity,
            "detected": bool(self.detected),
            "detail": self.detail,
            "evaluated": bool(self.evaluated),
        }


def check_target_feature_overlap(
    target_name: str, feature_names: Sequence[str]
) -> LeakageFinding:
    """Detect a direct target/feature name collision."""
    features = set(map(str, feature_names))
    overlap = sorted(({target_name} & features) | ({target_name} & set(FORBIDDEN_FEATURE_COLUMNS)))
    detected = bool(overlap)
    return LeakageFinding(
        kind=LEAKAGE_TARGET_FEATURE_OVERLAP,
        severity=SEVERITY_BLOCKING,
        detected=detected,
        detail=(
            f"Target '{target_name}' is also an explanatory/forbidden feature."
            if detected
            else f"Target '{target_name}' does not collide with the feature set."
        ),
    )


def check_direct_derivation(target_name: str) -> LeakageFinding:
    """Detect a target that is a documented mathematical derivation of features."""
    entry = TARGET_REGISTRY.get(target_name)
    detected = entry is not None and entry.verdict == TARGET_VERDICT_DERIVED
    derived = list(entry.derived_from) if entry else []
    return LeakageFinding(
        kind=LEAKAGE_DIRECT_DERIVATION,
        severity=SEVERITY_BLOCKING,
        detected=detected,
        detail=(
            f"Target '{target_name}' is derived from {derived}."
            if detected
            else f"Target '{target_name}' has no documented feature derivation."
        ),
    )


def check_proxy_leakage(
    target_name: str,
    *,
    feature_names: Sequence[str] = (),
    proxy_features: Sequence[str] = (),
) -> LeakageFinding:
    """Detect a target that is a proxy for a feature (derived or declared proxy)."""
    proxies = set(map(str, proxy_features))
    entry = TARGET_REGISTRY.get(target_name)
    is_derived = entry is not None and bool(entry.derived_from)
    detected = target_name in proxies or is_derived or target_name in set(map(str, feature_names))
    return LeakageFinding(
        kind=LEAKAGE_PROXY,
        severity=SEVERITY_HIGH,
        detected=detected,
        detail=(
            f"Target '{target_name}' acts as a proxy for project features."
            if detected
            else f"No proxy relationship declared for target '{target_name}'."
        ),
    )


def check_spatial_leakage(
    target_frame: pd.DataFrame,
    *,
    origin_id_col: str = ORIGIN_ID,
    block_col: str = BLOCK_ID_COLUMN,
) -> LeakageFinding:
    """Detect target observations whose spatial support is coarser than origins.

    An origin-level target (keyed by ``origin_id``) can reuse the Phase 8.3
    spatial-block design. A target keyed only by a coarser block/unit identifier
    cannot, and risks pseudo-replication across the origins it covers.
    """
    cols = set(map(str, getattr(target_frame, "columns", [])))
    if origin_id_col in cols:
        return LeakageFinding(
            kind=LEAKAGE_SPATIAL,
            severity=SEVERITY_HIGH,
            detected=False,
            detail="Target is origin-level (keyed by origin_id); it can reuse the Phase 8.3 spatial blocks.",
        )
    if block_col in cols or FOLD_ID_COLUMN in cols:
        return LeakageFinding(
            kind=LEAKAGE_SPATIAL,
            severity=SEVERITY_HIGH,
            detected=True,
            detail=(
                "Target is keyed only by a coarser spatial unit, not by origin_id: "
                "within-unit spatial dependence cannot be excluded and the Phase "
                "8.3 origin-level blocks cannot be reused."
            ),
        )
    return LeakageFinding(
        kind=LEAKAGE_SPATIAL,
        severity=SEVERITY_MEDIUM,
        detected=False,
        evaluated=False,
        detail=(
            "Target carries no spatial identifier; spatial leakage cannot be "
            "assessed until it is aligned to the origin grid. Not a pass."
        ),
    )


def check_geographic_matching(
    target_frame: pd.DataFrame,
    *,
    origin_id_col: str = ORIGIN_ID,
    lon_col: str = "lon",
    lat_col: str = "lat",
) -> LeakageFinding:
    """Detect targets that can only be matched geometrically (no shared id)."""
    cols = set(map(str, getattr(target_frame, "columns", [])))
    if origin_id_col in cols:
        return LeakageFinding(
            kind=LEAKAGE_GEOGRAPHIC_MATCHING,
            severity=SEVERITY_MEDIUM,
            detected=False,
            detail="Target shares origin_id; alignment is exact (no geometric guessing).",
        )
    if lon_col in cols and lat_col in cols:
        return LeakageFinding(
            kind=LEAKAGE_GEOGRAPHIC_MATCHING,
            severity=SEVERITY_HIGH,
            detected=True,
            detail=(
                "Target has coordinates but no shared origin_id; matching would "
                "rely on nearest/buffer geometry and is a documented risk."
            ),
        )
    return LeakageFinding(
        kind=LEAKAGE_GEOGRAPHIC_MATCHING,
        severity=SEVERITY_MEDIUM,
        detected=False,
        evaluated=False,
        detail="Target carries neither origin_id nor coordinates; matching is undefined. Not a pass.",
    )


def check_temporal_compatibility(
    target_year: int | None,
    *,
    reference_year: int,
    tolerance: int,
) -> LeakageFinding:
    """Detect a target whose measurement period is incompatible with the features."""
    if target_year is None:
        return LeakageFinding(
            kind=LEAKAGE_TEMPORAL,
            severity=SEVERITY_MEDIUM,
            detected=False,
            evaluated=False,
            detail=(
                "Target measurement year is unknown; compatibility cannot be "
                "confirmed. Not a pass."
            ),
        )
    gap = abs(int(target_year) - int(reference_year))
    detected = gap > int(tolerance)
    return LeakageFinding(
        kind=LEAKAGE_TEMPORAL,
        severity=SEVERITY_HIGH,
        detected=detected,
        detail=(
            f"Target year {target_year} is {gap} year(s) from the reference year "
            f"{reference_year} (tolerance {tolerance})."
        ),
    )


def check_target_coverage(
    target_frame: pd.DataFrame,
    *,
    total_origins: int,
    min_coverage_fraction: float,
    origin_id_col: str = ORIGIN_ID,
    target_col: str | None = None,
) -> LeakageFinding:
    """Detect insufficient target coverage over the eligible origin cohort."""
    if total_origins <= 0:
        raise InsufficientTargetDataError(
            "total_origins must be positive to compute target coverage."
        )
    if origin_id_col not in getattr(target_frame, "columns", []):
        raise InsufficientTargetDataError(
            f"Target frame has no '{origin_id_col}' column; coverage is undefined."
        )
    frame = target_frame
    if target_col is not None:
        frame = frame.loc[frame[target_col].notna()]
    n_covered = int(frame[origin_id_col].nunique())
    fraction = n_covered / float(total_origins)
    detected = fraction < float(min_coverage_fraction)
    return LeakageFinding(
        kind=LEAKAGE_INSUFFICIENT_COVERAGE,
        severity=SEVERITY_HIGH,
        detected=detected,
        detail=(
            f"{n_covered}/{total_origins} origins covered "
            f"({fraction:.3f} vs required {min_coverage_fraction:.3f})."
        ),
    )


def check_duplicate_target_observations(
    target_frame: pd.DataFrame,
    *,
    target_col: str,
    origin_id_col: str = ORIGIN_ID,
) -> LeakageFinding:
    """Detect duplicated origins and conflicting target values.

    A duplicated ``origin_id`` with a single distinct value is a benign repeat;
    a duplicated ``origin_id`` with more than one distinct value is a
    **conflicting observation** and is reported as detected.
    """
    if origin_id_col not in getattr(target_frame, "columns", []):
        raise InsufficientTargetDataError(
            f"Target frame has no '{origin_id_col}' column; duplicates are undefined."
        )
    if target_col not in getattr(target_frame, "columns", []):
        raise InsufficientTargetDataError(
            f"Target frame has no '{target_col}' column; duplicates are undefined."
        )
    frame = target_frame.loc[:, [origin_id_col, target_col]].copy()
    dup_mask = frame[origin_id_col].duplicated(keep=False)
    n_duplicated_rows = int(dup_mask.sum())
    conflicting = 0
    if n_duplicated_rows:
        grouped = frame.loc[dup_mask].groupby(origin_id_col)[target_col].nunique(dropna=True)
        conflicting = int((grouped > 1).sum())
    detected = conflicting > 0
    return LeakageFinding(
        kind=LEAKAGE_DUPLICATE_OBSERVATIONS,
        severity=SEVERITY_HIGH if detected else SEVERITY_INFO,
        detected=detected,
        detail=(
            f"{conflicting} origin(s) carry conflicting target values across "
            f"{n_duplicated_rows} duplicated row(s)."
            if conflicting
            else f"No conflicting duplicate observations ({n_duplicated_rows} repeated row(s))."
        ),
    )


def check_measurement_period_consistency(
    years: Sequence[int | None],
    *,
    tolerance: int,
) -> LeakageFinding:
    """Detect incompatible measurement periods *within* a candidate target."""
    known = sorted({int(y) for y in years if y is not None})
    if not known:
        return LeakageFinding(
            kind=LEAKAGE_INCOMPATIBLE_PERIODS,
            severity=SEVERITY_MEDIUM,
            detected=False,
            evaluated=False,
            detail=(
                "No per-observation measurement years are known; within-target "
                "period consistency cannot be assessed. Not a pass."
            ),
        )
    if len(known) == 1:
        return LeakageFinding(
            kind=LEAKAGE_INCOMPATIBLE_PERIODS,
            severity=SEVERITY_MEDIUM,
            detected=False,
            detail="Target observations share a single measurement period.",
        )
    span = known[-1] - known[0]
    detected = span > int(tolerance)
    return LeakageFinding(
        kind=LEAKAGE_INCOMPATIBLE_PERIODS,
        severity=SEVERITY_HIGH,
        detected=detected,
        detail=(
            f"Target mixes observation years spanning {span} year(s): {known}."
            if detected
            else f"Target mixes observation years within the tolerance: {known}."
        ),
    )


def _resolve_leakage_status(
    findings: Sequence[LeakageFinding],
    skipped_required: Sequence[str],
) -> str:
    """Resolve the fail-closed tri-state leakage status from the raw findings.

    Precedence (a *detection* always dominates an inability to assess):

    1. :data:`LEAKAGE_STATUS_DETECTED` — any check positively detected leakage
       at blocking or high severity.
    2. :data:`LEAKAGE_STATUS_UNABLE` — no detection, but a **required** check
       was skipped or could not be evaluated. The absence of a detection is
       never treated as a pass.
    3. :data:`LEAKAGE_STATUS_CLEAR` — every required check actually ran and
       returned "no leakage".

    Optional checks never gate this decision; a detection from an optional
    check is still governed by rule (1).
    """
    invalidating = any(
        f.detected and f.severity in (SEVERITY_BLOCKING, SEVERITY_HIGH)
        for f in findings
    )
    if invalidating:
        return LEAKAGE_STATUS_DETECTED
    if skipped_required:
        return LEAKAGE_STATUS_UNABLE
    unevaluated_required = any(
        (not f.evaluated) and f.kind in REQUIRED_LEAKAGE_CHECKS for f in findings
    )
    if unevaluated_required:
        return LEAKAGE_STATUS_UNABLE
    return LEAKAGE_STATUS_CLEAR


def run_leakage_suite(
    target_name: str,
    *,
    feature_names: Sequence[str] = (),
    target_frame: pd.DataFrame | None = None,
    total_origins: int | None = None,
    target_year: int | None = None,
    observation_years: Sequence[int | None] = (),
    proxy_features: Sequence[str] = (),
    config: FeasibilityConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Run the full leakage suite and aggregate the findings **fail-closed**.

    The suite reports a tri-state :data:`LEAKAGE_STATUSES` verdict rather than a
    bare boolean:

    * ``leakage_detected`` — a check positively found leakage.
    * ``unable_to_assess`` — at least one **required** check could not be
      evaluated (missing target frame, missing ``origin_id``/target column,
      unknown measurement year, or a skipped required check). This is **never**
      a pass.
    * ``no_leakage_detected`` — every required check actually ran and returned
      "no leakage".

    ``leakage_free`` is ``True`` **only** for ``no_leakage_detected``; it can
    never be produced merely because no leakage was detected. ``required_checks``
    and ``optional_checks`` are reported explicitly so a consumer can see which
    checks gate the claim.
    """
    findings: list[LeakageFinding] = [
        check_target_feature_overlap(target_name, feature_names),
        check_direct_derivation(target_name),
        check_proxy_leakage(
            target_name, feature_names=feature_names, proxy_features=proxy_features
        ),
        check_temporal_compatibility(
            target_year,
            reference_year=config.reference_measurement_year,
            tolerance=config.max_measurement_year_gap,
        ),
        check_measurement_period_consistency(
            observation_years, tolerance=config.max_measurement_year_gap
        ),
    ]

    skipped_required: list[str] = []
    skipped_optional: list[str] = []

    if target_frame is None:
        skipped_required.extend(
            (LEAKAGE_SPATIAL, LEAKAGE_GEOGRAPHIC_MATCHING, LEAKAGE_DUPLICATE_OBSERVATIONS)
        )
        skipped_required.append(LEAKAGE_INSUFFICIENT_COVERAGE)
    else:
        frame_cols = set(map(str, getattr(target_frame, "columns", [])))
        # Spatial / geographic checks always evaluate the frame themselves and
        # may return ``evaluated=False`` when no spatial identifier is present.
        findings.append(check_spatial_leakage(target_frame))
        findings.append(check_geographic_matching(target_frame))

        has_origin_id = ORIGIN_ID in frame_cols
        has_target_col = target_name in frame_cols

        if has_origin_id and has_target_col:
            findings.append(
                check_duplicate_target_observations(target_frame, target_col=target_name)
            )
        else:
            skipped_required.append(LEAKAGE_DUPLICATE_OBSERVATIONS)

        if has_origin_id and has_target_col and total_origins is not None:
            findings.append(
                check_target_coverage(
                    target_frame,
                    total_origins=total_origins,
                    min_coverage_fraction=config.min_required_coverage_fraction,
                    target_col=target_name,
                )
            )
        else:
            skipped_required.append(LEAKAGE_INSUFFICIENT_COVERAGE)

    detected = [f.kind for f in findings if f.detected]
    blocking = [f.kind for f in findings if f.detected and f.severity == SEVERITY_BLOCKING]
    unevaluated_required = sorted(
        {f.kind for f in findings if (not f.evaluated) and f.kind in REQUIRED_LEAKAGE_CHECKS}
    )
    unevaluated_optional = sorted(
        {f.kind for f in findings if (not f.evaluated) and f.kind in OPTIONAL_LEAKAGE_CHECKS}
    )

    skipped_required = sorted(set(skipped_required))
    skipped_optional = sorted(set(skipped_optional))
    leakage_status = _resolve_leakage_status(findings, skipped_required)

    return {
        "target_name": target_name,
        "feature_names": list(map(str, feature_names)),
        "checks": [f.as_dict() for f in findings],
        "detected_kinds": detected,
        "blocking_kinds": blocking,
        "skipped_checks": sorted(
            set(skipped_required)
            | set(skipped_optional)
            | set(unevaluated_required)
            | set(unevaluated_optional)
        ),
        "skipped_required_checks": skipped_required,
        "skipped_optional_checks": skipped_optional,
        "unevaluated_required_checks": unevaluated_required,
        "unevaluated_optional_checks": unevaluated_optional,
        "required_checks": list(REQUIRED_LEAKAGE_CHECKS),
        "optional_checks": list(OPTIONAL_LEAKAGE_CHECKS),
        "any_detected": bool(detected),
        "leakage_status": leakage_status,
        "leakage_free": leakage_status == LEAKAGE_STATUS_CLEAR,
    }


# ---------------------------------------------------------------------------
# External target data inventory
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ExternalTargetCandidate:
    """One structured external-target data opportunity (unverified)."""

    target_concept: str
    measurement_unit: str
    potential_source: str
    geographic_coverage_requirement: str
    spatial_resolution_requirement: str
    temporal_coverage_and_frequency: str
    join_key_or_matching: str
    expected_sample_size_requirement: str
    potential_biases: tuple[str, ...]
    independent_from_existing_features: str
    supported_task: str
    verification_status: str
    notes: str
    #: Concrete provider / dataset / programme names that *may* be relevant.
    #: Every name is a **proposal for separate verification**: no availability,
    #: Egypt coverage, licence or access is asserted or implied, and no URL is
    #: given. Names are recorded only because a concrete lead is more useful to a
    #: reviewer than an abstract category.
    candidate_named_sources: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "target_concept": self.target_concept,
            "measurement_unit": self.measurement_unit,
            "potential_source": self.potential_source,
            "candidate_named_sources": list(self.candidate_named_sources),
            "geographic_coverage_requirement": self.geographic_coverage_requirement,
            "spatial_resolution_requirement": self.spatial_resolution_requirement,
            "temporal_coverage_and_frequency": self.temporal_coverage_and_frequency,
            "join_key_or_matching": self.join_key_or_matching,
            "expected_sample_size_requirement": self.expected_sample_size_requirement,
            "potential_biases": list(self.potential_biases),
            "independent_from_existing_features": self.independent_from_existing_features,
            "supported_task": self.supported_task,
            "verification_status": self.verification_status,
            "notes": self.notes,
        }


#: Candidate external target concepts. **None is verified or held.** The
#: ``potential_source`` field names provider *categories* to look for, and
#: ``candidate_named_sources`` lists concrete provider / dataset / programme
#: names that *may* be relevant. Neither field asserts that a specific dataset
#: exists, is downloadable, is licensed, or covers the study areas — every name
#: is a **proposal for separate verification**. No URL is recorded and nothing
#: is downloaded.
EXTERNAL_TARGET_INVENTORY: tuple[ExternalTargetCandidate, ...] = (
    ExternalTargetCandidate(
        target_concept="Observed pedestrian counts / pedestrian activity",
        measurement_unit="pedestrians per unit time (e.g. counts/hour) at a point or screenline",
        potential_source=(
            "Municipal/transport-authority manual or automated count programmes "
            "(provider to be verified); academic field campaigns"
        ),
        geographic_coverage_requirement=(
            "Must cover the same three study areas; separate coverage per area."
        ),
        spatial_resolution_requirement=(
            "Point or short-segment counts that can be attributed to the 250 m "
            "origin grid (or aggregated to explicit origin buffers)."
        ),
        temporal_coverage_and_frequency=(
            "Averaged observation window comparable to the feature period; "
            "repeated counts preferred. Availability unverified."
        ),
        join_key_or_matching=(
            "No shared origin_id expected; precise coordinates + a documented "
            "nearest-origin or buffer rule. Spatial matching risk must be assessed."
        ),
        expected_sample_size_requirement=(
            "Enough counted locations to train/evaluate within an area; heliopolis "
            "(140 origins) is the binding small-n constraint."
        ),
        potential_biases=(
            "Count locations are rarely random (busy streets over-sampled).",
            "Season/weather/time-of-day bias.",
            "Coverage may differ systematically between neighbourhoods (equity bias).",
        ),
        independent_from_existing_features=(
            "Potentially independent (observes behaviour, not OSM structure) — but "
            "only if not derived from the same OSM network; must be verified."
        ),
        supported_task=TASK_REGRESSION,
        verification_status=VERIFICATION_PROPOSED_NOT_VERIFIED,
        candidate_named_sources=(
            "Strava Metro (aggregated active-travel counts) — proposed, unverified; "
            "Egypt coverage in the study areas is not asserted.",
            "Telraam citizen-science traffic counters — proposed, unverified; "
            "device coverage in the study areas is not asserted.",
            "Municipal / Greater Cairo transport-authority pedestrian count "
            "campaigns — proposed, unverified; existence and access not asserted.",
        ),
        notes="Strongest candidate concept; requires a verified holder and licence before use.",
    ),
    ExternalTargetCandidate(
        target_concept="Independent mobility / travel-survey observations",
        measurement_unit="household- or person-level trip/transport indicators (survey instrument)",
        potential_source=(
            "National statistics office household travel/mobility survey "
            "(provider and Egypt coverage to be verified)"
        ),
        geographic_coverage_requirement=(
            "Sub-district granularity sufficient to map to study areas; city-level "
            "tables are too coarse for origin-level modelling."
        ),
        spatial_resolution_requirement=(
            "District/qism/shiyakha level at best; would require an explicit, "
            "documented aggregation and accept ecological-fallacy risk."
        ),
        temporal_coverage_and_frequency=(
            "Survey rounds are infrequent; the available round may not match the "
            "feature period. Availability unverified."
        ),
        join_key_or_matching=(
            "Area-name / P-code join to study-area boundaries — approximate and "
            "not origin-level."
        ),
        expected_sample_size_requirement=(
            "Survey samples are usually far smaller than the origin count; power "
            "is a concern for origin-level regression."
        ),
        potential_biases=(
            "Self-reported mobility and recall bias.",
            "Sampling frames under-represent informal settlements.",
            "Spatial aggregation hides within-district variation.",
        ),
        independent_from_existing_features=(
            "Potentially independent of project features, but only at a coarser "
            "spatial support; independence is conditional and unverified."
        ),
        supported_task=TASK_REGRESSION,
        verification_status=VERIFICATION_PROPOSED_NOT_VERIFIED,
        candidate_named_sources=(
            "CAPMAS (Egypt Central Agency for Public Mobilization and Statistics) "
            "household / mobility survey rounds — proposed, unverified; the "
            "existence of a usable travel module and its access terms are not "
            "asserted.",
            "World Bank / ITDP urban-mobility studies for Greater Cairo — proposed, "
            "unverified; availability and granularity not asserted.",
        ),
        notes="Spatial-support mismatch is the main scientific obstacle.",
    ),
    ExternalTargetCandidate(
        target_concept="Independently measured accessibility outcome",
        measurement_unit="externally computed accessibility index or observed access rate (unit varies)",
        potential_source=(
            "Independent research/urban-observatory accessibility index (holder to "
            "be located and verified)"
        ),
        geographic_coverage_requirement="Same three study areas, area-separate.",
        spatial_resolution_requirement=(
            "Origin-level or finer to align with the 250 m grid; coarser support "
            "introduces spatial leakage."
        ),
        temporal_coverage_and_frequency=(
            "A single, dated release is acceptable if its reference year is "
            "documented. Availability unverified."
        ),
        join_key_or_matching=(
            "Prefer a shared identifier; otherwise precise coordinates with a "
            "documented matching rule."
        ),
        expected_sample_size_requirement=(
            "One value per origin at minimum to permit spatial-block validation."
        ),
        potential_biases=(
            "Index construction choices may themselves depend on OSM inputs "
            "(a proxy-leakage risk that must be checked before use).",
            "Different methodology can make the index non-comparable to project outputs.",
        ),
        independent_from_existing_features=(
            "Independent only if its construction does not reuse OSM/WorldPop "
            "inputs; this must be verified — otherwise it is a proxy for features."
        ),
        supported_task=TASK_REGRESSION,
        verification_status=VERIFICATION_PROPOSED_NOT_VERIFIED,
        candidate_named_sources=(
            "ITDP 'Pedestrians First' walkability index — proposed, unverified; "
            "Egypt coverage at origin level is not asserted.",
            "Walk Score-style commercial accessibility indices — proposed, "
            "unverified; Egypt coverage and licence are not asserted.",
            "Independent research / urban-observatory accessibility indices — "
            "proposed, unverified; holder and access terms not asserted.",
        ),
        notes="High proxy-leakage risk; verify the index's input sources before use.",
    ),
    ExternalTargetCandidate(
        target_concept="Observed service usage / facility utilization",
        measurement_unit="observed utilization (visits/footfall per facility per period)",
        potential_source=(
            "Facility operators or municipal records (provider to be verified)"
        ),
        geographic_coverage_requirement=(
            "Facilities must be linkable to origins within the three areas only."
        ),
        spatial_resolution_requirement=(
            "Per-facility values attributed to origins via network access; a "
            "supply-side observation, not an origin outcome."
        ),
        temporal_coverage_and_frequency=(
            "Operational records vary in period and completeness. Unverified."
        ),
        join_key_or_matching=(
            "Facility location/identifier → origin access mapping; multiple origins "
            "share a facility (pseudo-replication risk)."
        ),
        expected_sample_size_requirement=(
            "As many facilities as exist (19 POIs in obour_city is far too few)."
        ),
        potential_biases=(
            "Utilization reflects capacity, pricing and opening hours, not only "
            "accessibility — confounding is severe.",
            "obour_city's sparse OSM POIs make coverage acutely incomplete.",
        ),
        independent_from_existing_features=(
            "Potentially independent (demand-side), but confounded and coverage-"
            "limited; independence is conditional and unverified."
        ),
        supported_task=TASK_REGRESSION,
        verification_status=VERIFICATION_PROPOSED_NOT_VERIFIED,
        candidate_named_sources=(
            "Facility-operator visit / footfall records (e.g. school, clinic, "
            "retail operators) — proposed, unverified; access terms not asserted.",
            "Municipal service-utilization registers — proposed, unverified; "
            "existence and granularity not asserted.",
            "Aggregated mobility-platform 'popular times'-style signals — proposed, "
            "unverified; terms of use and coverage not asserted.",
        ),
        notes="Confounding and obour_city coverage make this weak without extra controls.",
    ),
    ExternalTargetCandidate(
        target_concept="Independently collected neighbourhood-level urban indicators",
        measurement_unit="neighbourhood indicator (e.g. audit score, quality-of-life index; unit varies)",
        potential_source=(
            "Independent urban audits / research programmes (holder to be verified)"
        ),
        geographic_coverage_requirement="Study-area or finer, area-separate.",
        spatial_resolution_requirement=(
            "Neighbourhood units are usually coarser than 250 m origins; an "
            "explicit aggregation with ecological-fallacy caveats is required."
        ),
        temporal_coverage_and_frequency="Single audits; period must be documented.",
        join_key_or_matching=(
            "Area/neighbourhood name or polygon overlay; not origin-level."
        ),
        expected_sample_size_requirement=(
            "One value per neighbourhood; may be too few units for within-area "
            "validation."
        ),
        potential_biases=(
            "Neighbourhood delineations differ from the project's single-polygon "
            "areas and may not nest.",
            "Ecological fallacy when projected to origins.",
        ),
        independent_from_existing_features=(
            "Potentially independent if collected by field audit rather than from "
            "OSM; must be verified."
        ),
        supported_task=TASK_CLASSIFICATION,
        verification_status=VERIFICATION_PROPOSED_NOT_VERIFIED,
        candidate_named_sources=(
            "UN-Habitat Global Urban Observatory / urban indicator programme — "
            "proposed, unverified; Egypt coverage and granularity not asserted.",
            "WHO urban-health indicator sets — proposed, unverified; availability "
            "at study-area granularity not asserted.",
            "Independent field urban-audit programmes (e.g. research-university "
            "neighbourhood audits) — proposed, unverified; holder not asserted.",
        ),
        notes="Coarse support limits use to aggregated, not origin-level, tasks.",
    ),
)

#: Sources the project already consumes. They are **verified to exist** as
#: inputs, but they are **not independent** of the project features and can
#: therefore never serve as an external validation target.
VERIFIED_SOURCES_NOT_INDEPENDENT: tuple[dict[str, str], ...] = (
    {
        "source": "OpenStreetMap (OSM)",
        "role": "Network and POI input to the project features",
        "why_not_a_target": (
            "OSM structure is the direct input to the connectivity / network-"
            "density / accessibility features, so an OSM-derived index would "
            "reproduce the predictors rather than validate them."
        ),
        "status": VERIFICATION_VERIFIED_SOURCE_NOT_INDEPENDENT,
    },
    {
        "source": "WorldPop 2020",
        "role": "Modelled population input to population weighting",
        "why_not_a_target": (
            "Population is an analytical input used to weight accessibility; it "
            "is modelled, not observed, and is not a walkability outcome."
        ),
        "status": VERIFICATION_VERIFIED_SOURCE_NOT_INDEPENDENT,
    },
    {
        "source": "geoBoundaries (EGY ADM2) / HDX-CAPMAS COD-AB",
        "role": "Administrative boundary / P-code reference",
        "why_not_a_target": (
            "Boundaries are geometry, not an outcome; they carry no observed "
            "walkability signal."
        ),
        "status": VERIFICATION_VERIFIED_SOURCE_NOT_INDEPENDENT,
    },
)


def build_external_target_inventory() -> list[dict[str, Any]]:
    """Return the external-target inventory as a list of plain dicts."""
    return [c.as_dict() for c in EXTERNAL_TARGET_INVENTORY]


def build_external_target_inventory_frame() -> pd.DataFrame:
    """Return the external-target inventory as a tidy DataFrame (CSV-ready)."""
    rows: list[dict[str, Any]] = []
    for candidate in EXTERNAL_TARGET_INVENTORY:
        row = candidate.as_dict()
        row["potential_biases"] = " | ".join(candidate.potential_biases)
        row["candidate_named_sources"] = " | ".join(candidate.candidate_named_sources)
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Readiness classification
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ReadinessEvidence:
    """The evidence bundle used to classify readiness for one study area.

    A field left as ``None`` means *not determined* — which is treated
    conservatively and never as a pass.

    ``leakage_status`` carries the **tri-state** :data:`LEAKAGE_STATUSES`
    verdict from :func:`run_leakage_suite`, and is the **only** authoritative
    leakage evidence. The classifier consumes this status directly, so a hidden
    ``unable_to_assess`` can never masquerade as a pass.

    ``leakage_free`` is retained **only as a derived/reporting signal**, never as
    authoritative evidence. A bare boolean can never *establish* a certified
    ``no_leakage_detected``: when ``leakage_status`` is absent, a legacy
    ``leakage_free=False`` still resolves conservatively to
    ``leakage_detected``, but ``leakage_free=True`` (or ``None``) resolves to
    ``unable_to_assess`` — never ``clear``.
    """

    study_area_id: str
    independent_target_present: bool
    target_name: str | None = None
    eligible_origin_count: int | None = None
    n_target_observations: int | None = None
    target_coverage_fraction: float | None = None
    measurement_period_compatible: bool | None = None
    leakage_status: str | None = None
    leakage_free: bool | None = None
    validation_strategy_defined: bool = False
    notes: tuple[str, ...] = ()


def _effective_leakage_status(evidence: ReadinessEvidence) -> str:
    """Resolve the leakage status the classifier acts on, **fail-closed**.

    ``leakage_status`` is the only authoritative evidence. A ``ready``
    classification therefore requires an *explicit, valid* ``leakage_status``;
    a bare boolean can never establish a certified ``no_leakage_detected``.

    Resolution when ``leakage_status`` is absent:

    * a legacy ``leakage_free=False`` still resolves to
      :data:`LEAKAGE_STATUS_DETECTED` (a detection is always safe to honour);
    * **any** other case — including a legacy ``leakage_free=True`` — resolves to
      :data:`LEAKAGE_STATUS_UNABLE`. This never certifies leakage-freedom and
      cannot yield ``ready``.

    An unrecognised ``leakage_status`` string is rejected outright. The result
    is never ``None``.
    """
    status = evidence.leakage_status
    if status is not None:
        if status not in LEAKAGE_STATUSES:
            raise SupervisedFeasibilityError(
                f"Unknown leakage_status '{status}'; expected one of {LEAKAGE_STATUSES}."
            )
        return status
    if evidence.leakage_free is False:
        return LEAKAGE_STATUS_DETECTED
    # leakage_free is True, None, or absent: leakage-freedom cannot be certified.
    return LEAKAGE_STATUS_UNABLE


#: Human-readable criteria for each readiness status (documented contract).
READINESS_CRITERIA: dict[str, str] = {
    READINESS_READY: (
        "An independent observed target is available and its leakage status is "
        "positively assessed as no_leakage_detected (every required leakage check "
        "ran); target coverage is at or above the recommended fraction; the "
        "observation count meets the minimum; the measurement period is "
        "compatible; and a spatially aware validation strategy is defined. Many "
        "features or many rows are NOT sufficient — a valid independent target is "
        "mandatory, and an unknown / unable_to_assess leakage status never counts "
        "as a pass."
    ),
    READINESS_CONDITIONALLY_READY: (
        "An independent target with a certified no_leakage_detected status is "
        "available with at least the minimum coverage and observation count, but "
        "one non-blocking condition is unmet (e.g. coverage below the recommended "
        "fraction, or a validation strategy only partially defined)."
    ),
    READINESS_NOT_READY: (
        "A blocking condition is established: no independent target exists, or "
        "the target is leakage_detected (derivation / overlap / proxy), or "
        "coverage / observation count is below the required minimum, or the "
        "measurement period is incompatible."
    ),
    READINESS_INSUFFICIENT_EVIDENCE: (
        "An independent target may exist but a required determination is unknown "
        "or cannot be certified: coverage, observation count, measurement period, "
        "or an unable_to_assess leakage status (a required leakage check was "
        "skipped or unevaluable). Neither readiness nor a definitive not-ready "
        "verdict can be justified, and readiness is never granted."
    ),
}


def classify_readiness(
    evidence: ReadinessEvidence,
    *,
    config: FeasibilityConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Classify one area's supervised-prediction readiness.

    The classification is rule-based and conservative: a missing determination
    is never treated as a pass, and readiness is never granted merely because
    many features or rows exist.
    """
    reasons: list[str] = []

    # (1) The mandatory gate: an independent observed target.
    if not evidence.independent_target_present:
        reasons.append(
            "No independent observed target exists; supervised prediction is "
            "blocked regardless of feature count or row count."
        )
        return _readiness_payload(evidence, READINESS_NOT_READY, reasons)

    # (2) Leakage gate — consume the tri-state status, never only a boolean.
    leakage_status = _effective_leakage_status(evidence)
    if leakage_status == LEAKAGE_STATUS_DETECTED:
        reasons.append(
            "The proposed target is leakage_detected: it leaks into the "
            "explanatory features (derivation / overlap / proxy)."
        )
        return _readiness_payload(evidence, READINESS_NOT_READY, reasons)
    if leakage_status == LEAKAGE_STATUS_UNABLE:
        reasons.append(
            "Leakage status is unable_to_assess: no explicit tri-state leakage "
            "assessment certified leakage-freedom (an absent leakage_status — or "
            "a bare leakage_free boolean — cannot establish no_leakage_detected), "
            "and/or one or more required leakage checks were skipped or could not "
            "be evaluated. This is never a pass and cannot yield ready."
        )
        return _readiness_payload(evidence, READINESS_INSUFFICIENT_EVIDENCE, reasons)

    # (3) Unknown determinations -> at best insufficient evidence.
    unknown = []
    if evidence.n_target_observations is None:
        unknown.append("observation count")
    if evidence.target_coverage_fraction is None:
        unknown.append("target coverage")
    if evidence.measurement_period_compatible is None:
        unknown.append("measurement-period compatibility")
    if unknown:
        reasons.append(
            "Required determination(s) unknown: " + ", ".join(unknown) + "."
        )
        return _readiness_payload(evidence, READINESS_INSUFFICIENT_EVIDENCE, reasons)

    # (4) Hard minimums.
    n_obs = int(evidence.n_target_observations)
    if n_obs < int(config.min_required_target_observations):
        reasons.append(
            f"Target observations ({n_obs}) below the required minimum "
            f"({config.min_required_target_observations})."
        )
        return _readiness_payload(evidence, READINESS_NOT_READY, reasons)

    coverage = float(evidence.target_coverage_fraction)
    if coverage < float(config.min_required_coverage_fraction):
        reasons.append(
            f"Target coverage ({coverage:.3f}) below the required minimum "
            f"({config.min_required_coverage_fraction:.3f})."
        )
        return _readiness_payload(evidence, READINESS_NOT_READY, reasons)

    if evidence.measurement_period_compatible is False:
        reasons.append("Target measurement period is incompatible with the features.")
        return _readiness_payload(evidence, READINESS_NOT_READY, reasons)

    # (5) Ready vs conditionally ready.
    if coverage >= float(config.recommended_coverage_fraction) and evidence.validation_strategy_defined:
        reasons.append(
            "Independent, leakage-free target with recommended coverage, "
            "compatible period and a defined spatial validation strategy."
        )
        return _readiness_payload(evidence, READINESS_READY, reasons)

    if coverage < float(config.recommended_coverage_fraction):
        reasons.append(
            f"Coverage ({coverage:.3f}) is at or above the minimum but below the "
            f"recommended fraction ({config.recommended_coverage_fraction:.3f})."
        )
    if not evidence.validation_strategy_defined:
        reasons.append("A spatially aware validation strategy is not yet defined.")
    return _readiness_payload(evidence, READINESS_CONDITIONALLY_READY, reasons)


def _readiness_payload(
    evidence: ReadinessEvidence, status: str, reasons: Sequence[str]
) -> dict[str, Any]:
    leakage_status = _effective_leakage_status(evidence)
    # ``leakage_free`` is a *derived reporting* field only. It is ``True`` solely
    # for an explicitly certified ``no_leakage_detected``; an ``unable_to_assess``
    # status is reported as ``False`` (never as an implied pass).
    leakage_free = leakage_status == LEAKAGE_STATUS_CLEAR
    return {
        "study_area_id": evidence.study_area_id,
        "status": status,
        "criteria": READINESS_CRITERIA[status],
        "reasons": list(reasons),
        "independent_target_present": bool(evidence.independent_target_present),
        "target_name": evidence.target_name,
        "eligible_origin_count": evidence.eligible_origin_count,
        "n_target_observations": evidence.n_target_observations,
        "target_coverage_fraction": _round(evidence.target_coverage_fraction),
        "measurement_period_compatible": evidence.measurement_period_compatible,
        "leakage_status": leakage_status,
        "leakage_free": leakage_free,
        "validation_strategy_defined": bool(evidence.validation_strategy_defined),
        "notes": list(evidence.notes),
    }


# ---------------------------------------------------------------------------
# Per-area + project assessment
# ---------------------------------------------------------------------------
def _read_eligible_origin_count(area_id: str, root: Path | None = None) -> int | None:
    """Read the Phase 8.1 eligible-origin count if the metadata file exists.

    Read-only. Returns ``None`` (never a fabricated number) when the metadata
    file is unavailable.
    """
    assert_allowed_area(area_id)
    path = resolve_area_feature_paths(area_id, root)["feature_metadata"]
    if not path.exists():
        return None
    try:
        frame = pd.read_csv(path)
    except Exception:  # pragma: no cover - defensive
        return None
    if "eligibility_status" not in frame.columns:
        return None
    return int((frame["eligibility_status"].astype("string") == "eligible").sum())


def _global_validation_caveats() -> list[str]:
    """Return the project-wide validation caveats, verbatim (read-only).

    The wording is preserved exactly as stored in
    ``clustering_validation.VALIDATION_CAVEATS[GLOBAL_CAVEAT_KEY]`` so Phase 8.7
    never paraphrases (and never weakens) the project's own caveats.
    """
    return list(VALIDATION_CAVEATS.get(GLOBAL_CAVEAT_KEY, []))


def build_area_readiness_assessment(
    area_id: str,
    *,
    root: Path | None = None,
    config: FeasibilityConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Assess supervised-prediction readiness for one study area.

    In the current project state no independent observed target exists (Phase
    8.0 audit; Phase 8.7 target registry), so the mandatory gate fails and the
    area is classified ``not_ready``. The eligible-origin count is reported as
    supporting context and is never used to grant readiness.

    Study-area-specific caveats are carried in ``notes`` and in
    ``caveats.area``; the project-wide caveats are carried (verbatim) in
    ``caveats.global`` so a consolidated report never loses either set.
    """
    assert_allowed_area(area_id)
    eligible = _read_eligible_origin_count(area_id, root)

    area_caveats = list(SOURCE_LIMITATION_CONTEXT.get(area_id, [])) + list(
        VALIDATION_CAVEATS.get(area_id, [])
    )
    evidence = ReadinessEvidence(
        study_area_id=area_id,
        independent_target_present=False,
        target_name=None,
        eligible_origin_count=eligible,
        n_target_observations=None,
        target_coverage_fraction=None,
        measurement_period_compatible=None,
        leakage_status=None,
        leakage_free=None,
        validation_strategy_defined=False,
        notes=tuple(
            [f"documented_eligible_origins={DOCUMENTED_ELIGIBLE_ORIGINS.get(area_id)}"]
            + area_caveats
        ),
    )
    payload = classify_readiness(evidence, config=config)
    payload["documented_eligible_origins"] = DOCUMENTED_ELIGIBLE_ORIGINS.get(area_id)
    payload["moran_i_reference"] = MORAN_I_REFERENCE.get(area_id)
    payload["caveats"] = {
        "area": area_caveats,
        "global": _global_validation_caveats(),
    }
    return payload


def build_project_readiness_assessment(
    area_assessments: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate per-area readiness into a conservative project-level verdict.

    The project status is the **worst** area status (``not_ready`` dominates),
    so a single blocked area blocks the overall project verdict.
    """
    order = {
        READINESS_NOT_READY: 3,
        READINESS_INSUFFICIENT_EVIDENCE: 2,
        READINESS_CONDITIONALLY_READY: 1,
        READINESS_READY: 0,
    }
    statuses = [str(a.get("status")) for a in area_assessments]
    if not statuses:
        overall = READINESS_INSUFFICIENT_EVIDENCE
    else:
        overall = max(statuses, key=lambda s: order.get(s, 2))
    n_by_status: dict[str, int] = {s: 0 for s in READINESS_STATUSES}
    for s in statuses:
        n_by_status[s] = n_by_status.get(s, 0) + 1
    return {
        "status": overall,
        "criteria": READINESS_CRITERIA[overall],
        "aggregation_rule": "worst_area",
        "aggregation_note": (
            "The project status is the worst per-area status; not_ready dominates "
            "insufficient_evidence dominates conditionally_ready dominates ready. "
            "Areas are never pooled."
        ),
        "areas_assessed": len(statuses),
        "counts_by_status": n_by_status,
        "blocking_gate": (
            "No independent observed target exists; every area is blocked until "
            "one is acquired, verified and aligned."
            if overall == READINESS_NOT_READY
            else "See per-area reasons."
        ),
        "per_area_status": {
            str(a.get("study_area_id")): str(a.get("status")) for a in area_assessments
        },
    }


# ---------------------------------------------------------------------------
# Consolidated assessment builders
# ---------------------------------------------------------------------------
def build_target_feasibility_assessment(
    *,
    config: FeasibilityConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Build the target-feasibility JSON payload."""
    return {
        "phase": PHASE,
        "phase_title": PHASE_TITLE,
        "generated_at_utc": _generated_at(),
        "software_versions": _software_versions(),
        "scope": {
            "is_supervised_training": False,
            "is_assessment_only": True,
            "narrative": (
                "Phase 8.7 determines whether a supervised task can be "
                "scientifically justified. It trains no model and fabricates no "
                "target."
            ),
        },
        "composite_formula": WALKABILITY_COMPOSITE_FORMULA,
        "feature_measurement_context": FEATURE_MEASUREMENT_CONTEXT,
        "feature_profiles": {
            PROFILE_LABELS[PROFILE_DIMENSION]: list(DIMENSION_FEATURES),
            PROFILE_LABELS[PROFILE_INDICATOR]: list(INDICATOR_FEATURES),
        },
        "candidate_target_assessments": [a.as_dict() for a in DERIVED_TARGET_ASSESSMENTS],
        "independent_target_present": False,
        "verdict": (
            "NOT YET SCIENTIFICALLY FEASIBLE — VALID INDEPENDENT TARGET REQUIRED"
        ),
        "why_blocked": [
            "walkability_score is an exact weighted sum of the four dimension "
            "scores (formula reconstruction, not prediction).",
            "The four dimension scores are deterministic aggregations of the "
            "features.",
            "walkability_class and the equity flags are rule-derived.",
            "Phase 8.4 cluster labels are an exploratory grouping, not ground "
            "truth.",
            "allocated_population is a modelled analytical input, not an outcome.",
            "No externally observed walkability / footfall / access-outcome "
            "dataset is held.",
        ],
        "what_is_required": [
            "An independently observed outcome with defensible spatial alignment "
            "to the 250 m origin grid.",
            "A measurement period compatible with the documented feature range "
            f"({FEATURE_MEASUREMENT_CONTEXT}).",
            "A licence permitting research use.",
            "A spatially aware validation strategy (Phase 8.3 blocks / leave-one-"
            "area-out).",
        ],
        "config": config.as_dict(),
        "reproducibility": {
            "generated_at_utc": _generated_at(),
            "software_versions": _software_versions(),
            "inputs_modified": False,
            "models_trained": False,
            "external_data_downloaded": False,
        },
    }


def build_leakage_assessment_payload(
    *,
    config: FeasibilityConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Build the leakage-assessment JSON payload.

    The suite is run against the project's own candidate targets (no external
    frame), which is exactly the audit required before any external target is
    considered.
    """
    per_target: list[dict[str, Any]] = []
    for assessment in DERIVED_TARGET_ASSESSMENTS:
        suite = run_leakage_suite(
            assessment.target_name,
            feature_names=DIMENSION_FEATURES + INDICATOR_FEATURES,
            config=config,
        )
        suite["registry_verdict"] = assessment.verdict
        per_target.append(suite)

    return {
        "phase": PHASE,
        "phase_title": PHASE_TITLE,
        "generated_at_utc": _generated_at(),
        "leakage_kinds": list(LEAKAGE_KINDS),
        "leakage_statuses": list(LEAKAGE_STATUSES),
        "required_checks": list(REQUIRED_LEAKAGE_CHECKS),
        "optional_checks": list(OPTIONAL_LEAKAGE_CHECKS),
        "leakage_semantics": (
            "Fail-closed tri-state. leakage_free is True only for "
            "no_leakage_detected; a skipped or unevaluable required check yields "
            "unable_to_assess, which is never treated as a pass."
        ),
        "target_assessments": per_target,
        "summary": {
            "targets_assessed": len(per_target),
            "targets_with_blocking_leakage": sum(
                1 for t in per_target if t["blocking_kinds"]
            ),
            "targets_leakage_free": sum(1 for t in per_target if t["leakage_free"]),
            "targets_leakage_detected": sum(
                1
                for t in per_target
                if t["leakage_status"] == LEAKAGE_STATUS_DETECTED
            ),
            "targets_unable_to_assess": sum(
                1
                for t in per_target
                if t["leakage_status"] == LEAKAGE_STATUS_UNABLE
            ),
        },
        "config": config.as_dict(),
        "safeguards": list(FEASIBILITY_SAFEGUARDS),
    }


def build_readiness_frames(
    area_assessments: Sequence[Mapping[str, Any]],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Return the per-area readiness CSV frame and the readiness JSON payload."""
    rows: list[dict[str, Any]] = []
    for a in area_assessments:
        rows.append(
            {
                "study_area_id": a["study_area_id"],
                "status": a["status"],
                "independent_target_present": a["independent_target_present"],
                "eligible_origin_count": a["eligible_origin_count"],
                "n_target_observations": a["n_target_observations"],
                "target_coverage_fraction": a["target_coverage_fraction"],
                "measurement_period_compatible": a["measurement_period_compatible"],
                "leakage_status": a.get("leakage_status"),
                "leakage_free": a["leakage_free"],
                "validation_strategy_defined": a["validation_strategy_defined"],
                "reasons": " | ".join(a["reasons"]),
            }
        )
    frame = pd.DataFrame(rows)

    project = build_project_readiness_assessment(area_assessments)
    payload = {
        "phase": PHASE,
        "phase_title": PHASE_TITLE,
        "generated_at_utc": _generated_at(),
        "readiness_statuses": list(READINESS_STATUSES),
        "readiness_criteria": READINESS_CRITERIA,
        "leakage_statuses": list(LEAKAGE_STATUSES),
        "project": project,
        "areas": [dict(a) for a in area_assessments],
        "validation_caveats": {
            "note": (
                "Project-wide (global) and study-area-specific validation caveats, "
                "carried verbatim from clustering_validation.VALIDATION_CAVEATS."
            ),
            "global": _global_validation_caveats(),
            "per_area": {
                str(area): list(VALIDATION_CAVEATS.get(str(area), []))
                for area in DOCUMENTED_ELIGIBLE_ORIGINS
            },
        },
        "safeguards": list(FEASIBILITY_SAFEGUARDS),
    }
    return frame, payload


def build_assessment_metadata(
    *,
    config: FeasibilityConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Build the machine-readable methodology/limitations metadata payload."""
    return {
        "phase": PHASE,
        "phase_title": PHASE_TITLE,
        "generated_at_utc": _generated_at(),
        "software_versions": _software_versions(),
        "methodology": {
            "target_authorship": (
                "Candidate targets are authored from source inspection of the "
                "project's own scoring formulas and clustering outputs; no target "
                "is invented."
            ),
            "composite_formula": WALKABILITY_COMPOSITE_FORMULA,
            "leakage_checks": list(LEAKAGE_KINDS),
            "required_leakage_checks": list(REQUIRED_LEAKAGE_CHECKS),
            "optional_leakage_checks": list(OPTIONAL_LEAKAGE_CHECKS),
            "leakage_statuses": list(LEAKAGE_STATUSES),
            "leakage_rule": (
                "Fail-closed tri-state. leakage_free is True only when every "
                "required check actually ran and returned no leakage "
                "(no_leakage_detected); a skipped or unevaluable required check "
                "yields unable_to_assess, which is never a pass."
            ),
            "readiness_rule": (
                "Rule-based; the mandatory gate is an independent observed target "
                "with a certified no_leakage_detected leakage status. Missing "
                "determinations (including missing/unable leakage evidence) are "
                "never treated as passes and cannot yield ready."
            ),
            "readiness_aggregation": (
                "Project status is the worst per-area status (worst_area); areas "
                "are never pooled."
            ),
            "external_inventory_scope": (
                "Candidate concepts and proposed named providers only; no "
                "availability, coverage or licence is asserted and no dataset is "
                "downloaded."
            ),
        },
        "thresholds": config.as_dict(),
        "thresholds_note": (
            "These thresholds are project-chosen conventions, not empirically "
            "validated values."
        ),
        "documented_eligible_origin_counts": dict(DOCUMENTED_ELIGIBLE_ORIGINS),
        "moran_i_reference": dict(MORAN_I_REFERENCE),
        "global_validation_caveats": _global_validation_caveats(),
        "manifest_read_only_inputs": {
            "phase8_1_metadata_suffix": _PHASE8_1_METADATA_SUFFIX,
            "note": (
                "Only Phase 8.1 cohort metadata is read (eligible-origin counts). "
                "No Phase 2–8.6 artifact is written or modified."
            ),
        },
        "assumptions": [
            "The Phase 8.0 readiness audit's finding (no independent target) still "
            "holds for the current data.",
            "The documented feature measurement range is 2017–2026 (OSM live 2026; "
            "WorldPop 2020; HDX/CAPMAS 2017).",
            "Study areas are assessed independently; no pooling across areas.",
        ],
        "limitations": [
            "The external inventory is a set of *unverified* data opportunities "
            "(including proposed named providers); no candidate is confirmed to "
            "exist, be downloadable or be licensed.",
            "Readiness thresholds are project-chosen conventions, not empirical "
            "estimates.",
            "Leakage is assessed fail-closed: an unable_to_assess status (a skipped "
            "or unevaluable required check) is never treated as leakage-free and "
            "cannot yield a ready classification.",
            "Strong spatial autocorrelation (documented Moran's I) means origins "
            "are not independent observations and random splits are disallowed.",
            "heliopolis (140 origins) and obour_city (217 origins) are small-n; "
            "obour_city additionally has severe OSM POI under-coverage.",
            "obour_city_nuca remains unavailable (boundary pending) and is never "
            "assessed.",
        ],
        "safeguards": list(FEASIBILITY_SAFEGUARDS),
        "config": config.as_dict(),
    }


# ---------------------------------------------------------------------------
# Output paths + writers
# ---------------------------------------------------------------------------
def resolve_phase8_7_output_dir(root: Path | None = None) -> Path:
    """Return the dedicated Phase 8.7 output directory (no I/O)."""
    from geospatial.config.loader import get_project_root

    return (root or get_project_root()) / "data" / "processed" / "ml" / OUTPUT_SUBDIR


def write_external_target_inventory(
    out_dir: Path,
    *,
    frame: pd.DataFrame | None = None,
) -> dict[str, Path]:
    """Write the external-target inventory as CSV + JSON."""
    out_dir.mkdir(parents=True, exist_ok=True)
    frame = frame if frame is not None else build_external_target_inventory_frame()
    csv_path = out_dir / "phase8_7_external_target_inventory.csv"
    json_path = out_dir / "phase8_7_external_target_inventory.json"
    frame.to_csv(csv_path, index=False)
    payload = {
        "phase": PHASE,
        "generated_at_utc": _generated_at(),
        "candidates": build_external_target_inventory(),
        "verified_sources_not_independent": list(VERIFIED_SOURCES_NOT_INDEPENDENT),
        "note": (
            "All candidates are UNVERIFIED data opportunities. No availability, "
            "coverage, licence or download is asserted."
        ),
    }
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"inventory_csv": csv_path, "inventory_json": json_path}


def write_target_feasibility_assessment(
    payload: Mapping[str, Any], out_dir: Path
) -> Path:
    """Write the target-feasibility JSON."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "phase8_7_target_feasibility_assessment.json"
    path.write_text(json.dumps(dict(payload), indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def write_leakage_assessment(payload: Mapping[str, Any], out_dir: Path) -> Path:
    """Write the leakage-assessment JSON."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "phase8_7_leakage_assessment.json"
    path.write_text(json.dumps(dict(payload), indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def write_readiness_outputs(
    frame: pd.DataFrame, payload: Mapping[str, Any], out_dir: Path
) -> dict[str, Path]:
    """Write the per-area readiness CSV + readiness JSON."""
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "phase8_7_area_readiness.csv"
    json_path = out_dir / "phase8_7_area_readiness.json"
    frame.to_csv(csv_path, index=False)
    json_path.write_text(json.dumps(dict(payload), indent=2, ensure_ascii=False), encoding="utf-8")
    return {"readiness_csv": csv_path, "readiness_json": json_path}


def write_assessment_metadata(payload: Mapping[str, Any], out_dir: Path) -> Path:
    """Write the machine-readable assessment metadata JSON."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "phase8_7_assessment_metadata.json"
    path.write_text(json.dumps(dict(payload), indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def write_feasibility_report_markdown(
    *,
    target_payload: Mapping[str, Any],
    readiness_payload: Mapping[str, Any],
    out_dir: Path,
) -> Path:
    """Write the consolidated Markdown feasibility report."""
    out_dir.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [
        "# Phase 8.7 — Supervised Prediction Feasibility Assessment",
        "",
        "> Assessment only. No supervised model is trained, no target is "
        "fabricated, and no external dataset is downloaded.",
        "",
        "## 1. Verdict",
        "",
        f"**{target_payload['verdict']}**",
        "",
        "### Why supervised prediction is blocked",
        "",
    ]
    for reason in target_payload["why_blocked"]:
        lines.append(f"- {reason}")
    lines += ["", "### What would be required", ""]
    for req in target_payload["what_is_required"]:
        lines.append(f"- {req}")

    lines += [
        "",
        "## 2. Project-level readiness",
        "",
        f"**Status: `{readiness_payload['project']['status']}`**",
        "",
        readiness_payload["project"]["criteria"],
        "",
        readiness_payload["project"]["blocking_gate"],
        "",
        "| Study Area | Status | Eligible Origins | Independent Target |",
        "| --- | --- | ---: | --- |",
    ]
    for area in readiness_payload["areas"]:
        lines.append(
            f"| {area['study_area_id']} | `{area['status']}` | "
            f"{area['eligible_origin_count']} | {area['independent_target_present']} |"
        )

    lines += [
        "",
        "## 3. Candidate targets (project-internal)",
        "",
        "| Target | Verdict | Independent | Supports | Rationale |",
        "| --- | --- | --- | --- | --- |",
    ]
    for a in target_payload["candidate_target_assessments"]:
        lines.append(
            f"| `{a['target_name']}` | {a['verdict']} | {a['independent']} | "
            f"{a['supports_task']} | {a['rationale']} |"
        )

    lines += [
        "",
        "## 4. External target data opportunities (unverified)",
        "",
        "All candidates below are **unverified** data opportunities. No "
        "availability, coverage or licence is asserted. `candidate_named_sources` "
        "lists concrete provider / dataset names only as **proposals for separate "
        "verification** — presence on this list does not imply that a dataset "
        "exists, is downloadable, is licensed, or covers the study areas.",
        "",
    ]
    for c in EXTERNAL_TARGET_INVENTORY:
        lines += [
            f"### {c.target_concept}",
            "",
            f"- **Unit:** {c.measurement_unit}",
            f"- **Potential source (category):** {c.potential_source}",
            f"- **Proposed named sources (unverified):** "
            f"{'; '.join(c.candidate_named_sources) if c.candidate_named_sources else 'none recorded'}",
            f"- **Geographic coverage required:** {c.geographic_coverage_requirement}",
            f"- **Spatial resolution required:** {c.spatial_resolution_requirement}",
            f"- **Temporal coverage / frequency:** {c.temporal_coverage_and_frequency}",
            f"- **Join key / matching:** {c.join_key_or_matching}",
            f"- **Sample size requirement:** {c.expected_sample_size_requirement}",
            f"- **Potential biases:** {'; '.join(c.potential_biases)}",
            f"- **Independence:** {c.independent_from_existing_features}",
            f"- **Supported task:** {c.supported_task}",
            f"- **Verification status:** `{c.verification_status}`",
            f"- **Notes:** {c.notes}",
            "",
        ]

    lines += [
        "## 5. Sources already used by the project (verified, NOT independent)",
        "",
        "| Source | Role | Why it is not a target |",
        "| --- | --- | --- |",
    ]
    for s in VERIFIED_SOURCES_NOT_INDEPENDENT:
        lines.append(
            f"| {s['source']} | {s['role']} | {s['why_not_a_target']} |"
        )

    lines += [
        "",
        "## 6. Leakage checks (fail-closed)",
        "",
        "The leakage suite is **fail-closed**. It reports a tri-state status: "
        "`leakage_detected`, `unable_to_assess`, or `no_leakage_detected`. "
        "`leakage_free` is `True` only for `no_leakage_detected`; a skipped or "
        "unevaluable **required** check yields `unable_to_assess`, which is never "
        "treated as a pass.",
        "",
        "**Required (gating) checks:** "
        + ", ".join(f"`{k}`" for k in REQUIRED_LEAKAGE_CHECKS),
        "",
        "**Optional (advisory) checks:** "
        + ", ".join(f"`{k}`" for k in OPTIONAL_LEAKAGE_CHECKS),
        "",
        "The following leakage kinds are checked explicitly:",
        "",
    ]
    for kind in LEAKAGE_KINDS:
        lines.append(f"- `{kind}`")
    lines += [
        "",
        "See `phase8_7_leakage_assessment.json` for the per-target results.",
        "",
        "## 7. Validation caveats",
        "",
        "Both project-wide (global) and study-area-specific caveats are carried "
        "below, verbatim from `clustering_validation.VALIDATION_CAVEATS`. They are "
        "preserved, not paraphrased.",
        "",
        "### 7.1 Global (project-wide) caveats",
        "",
    ]
    for caveat in readiness_payload.get("validation_caveats", {}).get("global", []):
        lines.append(f"- {caveat}")
    lines += ["", "### 7.2 Study-area-specific caveats", ""]
    per_area = readiness_payload.get("validation_caveats", {}).get("per_area", {})
    for area_id, caveats in per_area.items():
        lines.append(f"**{area_id}**")
        lines.append("")
        for caveat in caveats:
            lines.append(f"- {caveat}")
        lines.append("")

    lines += [
        "## 8. Safeguards",
        "",
    ]
    for s in FEASIBILITY_SAFEGUARDS:
        lines.append(f"- {s}")
    lines += [
        "",
        "---",
        "",
        "No supervised model was trained. No target was fabricated. No external "
        "dataset was downloaded. Phase 8.1–8.6 artifacts and Phase 2–5 outputs "
        "remain unchanged.",
        "",
    ]
    path = out_dir / "phase8_7_feasibility_report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def run_phase8_7(
    areas: tuple[str, ...] = ALLOWED_STUDY_AREAS,
    root: Path | None = None,
    config: FeasibilityConfig = DEFAULT_CONFIG,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Run the Phase 8.7 feasibility-assessment pipeline for the given areas.

    No model is trained and no external data is fetched. Each area is assessed
    independently, an inventory of external target opportunities is written, and
    leakage, readiness, metadata and a consolidated Markdown report are produced
    under ``data/processed/ml/phase8_7/``.
    """
    from geospatial.config.loader import get_project_root

    project_root = root or get_project_root()
    for area in areas:
        assert_allowed_area(area)

    out_dir = output_dir or resolve_phase8_7_output_dir(project_root)
    out_dir.mkdir(parents=True, exist_ok=True)

    target_payload = build_target_feasibility_assessment(config=config)
    leakage_payload = build_leakage_assessment_payload(config=config)

    area_assessments = [
        build_area_readiness_assessment(area, root=project_root, config=config)
        for area in areas
    ]
    readiness_frame, readiness_payload = build_readiness_frames(area_assessments)

    inventory_paths = write_external_target_inventory(out_dir)
    feasibility_path = write_target_feasibility_assessment(target_payload, out_dir)
    leakage_path = write_leakage_assessment(leakage_payload, out_dir)
    readiness_paths = write_readiness_outputs(readiness_frame, readiness_payload, out_dir)
    metadata_path = write_assessment_metadata(
        build_assessment_metadata(config=config), out_dir
    )
    report_path = write_feasibility_report_markdown(
        target_payload=target_payload,
        readiness_payload=readiness_payload,
        out_dir=out_dir,
    )

    return {
        "phase": PHASE,
        "output_dir": out_dir,
        "verdict": target_payload["verdict"],
        "project_status": readiness_payload["project"]["status"],
        "area_assessments": area_assessments,
        "paths": {
            **inventory_paths,
            "target_feasibility": feasibility_path,
            "leakage_assessment": leakage_path,
            **readiness_paths,
            "assessment_metadata": metadata_path,
            "feasibility_report": report_path,
        },
        "config": config.as_dict(),
    }


__all__ = [
    # constants
    "OUTPUT_SUBDIR",
    "PHASE",
    "PHASE_TITLE",
    "READINESS_READY",
    "READINESS_CONDITIONALLY_READY",
    "READINESS_NOT_READY",
    "READINESS_INSUFFICIENT_EVIDENCE",
    "READINESS_STATUSES",
    "READINESS_CRITERIA",
    "TARGET_VERDICT_INDEPENDENT",
    "TARGET_VERDICT_DERIVED",
    "TARGET_VERDICT_LABEL",
    "TARGET_VERDICT_INPUT",
    "TARGET_VERDICT_DESCRIPTOR",
    "TARGET_VERDICT_UNKNOWN",
    "TARGET_VERDICTS",
    "TASK_REGRESSION",
    "TASK_CLASSIFICATION",
    "TASK_NEITHER",
    "SUPPORTED_TASKS",
    "LEAKAGE_KINDS",
    "LEAKAGE_TARGET_FEATURE_OVERLAP",
    "LEAKAGE_DIRECT_DERIVATION",
    "LEAKAGE_PROXY",
    "LEAKAGE_SPATIAL",
    "LEAKAGE_TEMPORAL",
    "LEAKAGE_GEOGRAPHIC_MATCHING",
    "LEAKAGE_INSUFFICIENT_COVERAGE",
    "LEAKAGE_DUPLICATE_OBSERVATIONS",
    "LEAKAGE_INCOMPATIBLE_PERIODS",
    "LEAKAGE_STATUS_DETECTED",
    "LEAKAGE_STATUS_CLEAR",
    "LEAKAGE_STATUS_UNABLE",
    "LEAKAGE_STATUSES",
    "REQUIRED_LEAKAGE_CHECKS",
    "OPTIONAL_LEAKAGE_CHECKS",
    "GLOBAL_CAVEAT_KEY",
    "SEVERITY_BLOCKING",
    "SEVERITY_HIGH",
    "SEVERITY_MEDIUM",
    "SEVERITY_INFO",
    "VERIFICATION_VERIFIED_SOURCE_NOT_INDEPENDENT",
    "VERIFICATION_PROPOSED_NOT_VERIFIED",
    "WALKABILITY_COMPOSITE_FORMULA",
    "FEATURE_MEASUREMENT_CONTEXT",
    "FEASIBILITY_SAFEGUARDS",
    "REJECTED_STUDY_AREAS",
    "NON_TARGET_COLUMNS",
    # errors
    "SupervisedFeasibilityError",
    "DerivedTargetError",
    "TargetLeakageError",
    "InsufficientTargetDataError",
    # config
    "FeasibilityConfig",
    "DEFAULT_CONFIG",
    # registry
    "TargetAssessment",
    "DERIVED_TARGET_ASSESSMENTS",
    "TARGET_REGISTRY",
    # target evaluation + guards
    "evaluate_target_candidate",
    "assert_independent_target",
    "assert_target_not_feature",
    # leakage
    "LeakageFinding",
    "check_target_feature_overlap",
    "check_direct_derivation",
    "check_proxy_leakage",
    "check_spatial_leakage",
    "check_geographic_matching",
    "check_temporal_compatibility",
    "check_target_coverage",
    "check_duplicate_target_observations",
    "check_measurement_period_consistency",
    "run_leakage_suite",
    # external inventory
    "ExternalTargetCandidate",
    "EXTERNAL_TARGET_INVENTORY",
    "VERIFIED_SOURCES_NOT_INDEPENDENT",
    "build_external_target_inventory",
    "build_external_target_inventory_frame",
    # readiness
    "ReadinessEvidence",
    "classify_readiness",
    "build_area_readiness_assessment",
    "build_project_readiness_assessment",
    # builders
    "build_target_feasibility_assessment",
    "build_leakage_assessment_payload",
    "build_readiness_frames",
    "build_assessment_metadata",
    # paths + writers
    "resolve_phase8_7_output_dir",
    "write_external_target_inventory",
    "write_target_feasibility_assessment",
    "write_leakage_assessment",
    "write_readiness_outputs",
    "write_assessment_metadata",
    "write_feasibility_report_markdown",
    # pipeline
    "run_phase8_7",
]
