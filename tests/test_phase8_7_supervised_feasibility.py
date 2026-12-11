"""Phase 8.7 — supervised prediction feasibility assessment tests.

Scope (mirrors ``tests/test_phase8_6_explainability.py``):

* **Pure in-memory** tests for the target registry, target-independence guards,
  the leakage suite, the external-target inventory and the readiness
  classifier.
* A **synthetic on-disk project** built inside ``tmp_path`` (Phase 8.1 cohort
  metadata plus representative Phase 8.2–8.6 artifacts) so the full Phase 8.7
  pipeline can be exercised offline.

Nothing here trains a supervised model, fabricates a target, downloads external
data or reads the real project artifacts. The tests are authored but **not
executed** as part of the Phase 8.7 task (implementation-only).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pytest

from geospatial.clustering.feature_matrix import (
    ALLOWED_STUDY_AREAS,
    DIMENSION_FEATURES,
    FORBIDDEN_FEATURE_COLUMNS,
    INDICATOR_FEATURES,
    ORIGIN_ID,
    UNAVAILABLE_STUDY_AREAS,
    DisallowedStudyAreaError,
)
from geospatial.clustering.clustering_validation import VALIDATION_CAVEATS
from geospatial.clustering.spatial_validation import (
    BLOCK_ID_COLUMN,
    DOCUMENTED_ELIGIBLE_ORIGINS,
    FOLD_ID_COLUMN,
    MORAN_I_REFERENCE,
)
from geospatial.clustering.supervised_feasibility import (
    DERIVED_TARGET_ASSESSMENTS,
    DEFAULT_CONFIG,
    EXTERNAL_TARGET_INVENTORY,
    FEASIBILITY_SAFEGUARDS,
    FEATURE_MEASUREMENT_CONTEXT,
    GLOBAL_CAVEAT_KEY,
    LEAKAGE_DIRECT_DERIVATION,
    LEAKAGE_DUPLICATE_OBSERVATIONS,
    LEAKAGE_GEOGRAPHIC_MATCHING,
    LEAKAGE_INCOMPATIBLE_PERIODS,
    LEAKAGE_INSUFFICIENT_COVERAGE,
    LEAKAGE_KINDS,
    LEAKAGE_SPATIAL,
    LEAKAGE_STATUSES,
    LEAKAGE_STATUS_CLEAR,
    LEAKAGE_STATUS_DETECTED,
    LEAKAGE_STATUS_UNABLE,
    LEAKAGE_TARGET_FEATURE_OVERLAP,
    LEAKAGE_TEMPORAL,
    NON_TARGET_COLUMNS,
    OPTIONAL_LEAKAGE_CHECKS,
    OUTPUT_SUBDIR,
    PHASE,
    READINESS_CONDITIONALLY_READY,
    READINESS_CRITERIA,
    READINESS_INSUFFICIENT_EVIDENCE,
    READINESS_NOT_READY,
    READINESS_READY,
    READINESS_STATUSES,
    REJECTED_STUDY_AREAS,
    REQUIRED_LEAKAGE_CHECKS,
    SEVERITY_BLOCKING,
    SEVERITY_HIGH,
    SUPPORTED_TASKS,
    TARGET_VERDICT_DERIVED,
    TARGET_VERDICT_DESCRIPTOR,
    TARGET_VERDICT_INPUT,
    TARGET_VERDICT_LABEL,
    TARGET_VERDICT_UNKNOWN,
    TARGET_VERDICTS,
    TASK_NEITHER,
    TASK_REGRESSION,
    VERIFICATION_PROPOSED_NOT_VERIFIED,
    VERIFICATION_VERIFIED_SOURCE_NOT_INDEPENDENT,
    VERIFIED_SOURCES_NOT_INDEPENDENT,
    WALKABILITY_COMPOSITE_FORMULA,
    DerivedTargetError,
    FeasibilityConfig,
    InsufficientTargetDataError,
    ReadinessEvidence,
    SupervisedFeasibilityError,
    TargetLeakageError,
    assert_independent_target,
    assert_target_not_feature,
    build_area_readiness_assessment,
    build_assessment_metadata,
    build_external_target_inventory,
    build_external_target_inventory_frame,
    build_leakage_assessment_payload,
    build_project_readiness_assessment,
    build_readiness_frames,
    build_target_feasibility_assessment,
    check_direct_derivation,
    check_duplicate_target_observations,
    check_geographic_matching,
    check_measurement_period_consistency,
    check_proxy_leakage,
    check_spatial_leakage,
    check_target_coverage,
    check_target_feature_overlap,
    check_temporal_compatibility,
    classify_readiness,
    evaluate_target_candidate,
    resolve_phase8_7_output_dir,
    run_leakage_suite,
    run_phase8_7,
)

AREA_A = "heliopolis"
AREA_B = "nasr_city"
AREA_C = "obour_city"
FORBIDDEN_AREA = "obour_city_nuca"

#: Number of eligible rows written per area in the synthetic metadata.
_N_ELIGIBLE = 6
_N_INELIGIBLE = 2


# ---------------------------------------------------------------------------
# Synthetic on-disk project fixture
# ---------------------------------------------------------------------------
@dataclass
class SyntheticProject:
    root: Path
    ml_dir: Path
    output_dir: Path


def _metadata_frame(area: str) -> pd.DataFrame:
    ids = [f"{area}_o{i:03d}" for i in range(_N_ELIGIBLE + _N_INELIGIBLE)]
    status = ["eligible"] * _N_ELIGIBLE + ["ineligible"] * _N_INELIGIBLE
    return pd.DataFrame({ORIGIN_ID: ids, "eligibility_status": status})


def _p(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _write_preserved_artifacts(root: Path) -> None:
    """Write representative Phase 8.2–8.6 artifacts that must never change."""
    ml = root / "data" / "processed" / "ml"
    _p(ml / f"{AREA_A}_feature_quality.json", '{"phase": "8.2"}\n')
    _p(
        ml / "phase8_4" / AREA_A / "dimension_level" / f"{AREA_A}_dimension_level_clusters.csv",
        "origin_id,cluster_label\n" + "".join(f"{AREA_A}_o{i:03d},0\n" for i in range(_N_ELIGIBLE)),
    )
    _p(
        ml / "phase8_5" / AREA_A / "dimension_level" / f"{AREA_A}_dimension_level_stability_summary.json",
        '{"phase": "8.5"}\n',
    )
    _p(
        ml / "phase8_6" / AREA_A / "dimension_level" / f"{AREA_A}_dimension_level_explainability.json",
        '{"phase": "8.6"}\n',
    )
    _p(ml / "phase8_3_1" / AREA_A / "diagnostics.json", '{"phase": "8.3.1"}\n')


def _write_phase8_1_metadata(root: Path) -> None:
    ml = root / "data" / "processed" / "ml"
    ml.mkdir(parents=True, exist_ok=True)
    for area in ALLOWED_STUDY_AREAS:
        _metadata_frame(area).to_csv(ml / f"{area}_feature_metadata.csv", index=False)


def _snapshot_tree(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


@pytest.fixture()
def synthetic_project(tmp_path: Path) -> SyntheticProject:
    """Minimal on-disk project: Phase 8.1 metadata + preserved 8.2–8.6 files."""
    root = tmp_path
    ml = root / "data" / "processed" / "ml"
    _write_phase8_1_metadata(root)
    _write_preserved_artifacts(root)
    return SyntheticProject(root=root, ml_dir=ml, output_dir=tmp_path / "phase8_7_out")


# ---------------------------------------------------------------------------
# Small helpers for leakage-suite frames
# ---------------------------------------------------------------------------
def _origin_frame(n: int, value: float = 1.0) -> pd.DataFrame:
    return pd.DataFrame(
        {ORIGIN_ID: [f"o{i:03d}" for i in range(n)], "observed_target": [value] * n}
    )


# ---------------------------------------------------------------------------
# 1. Constants, documentation and path helpers
# ---------------------------------------------------------------------------
def test_phase_and_output_subdir():
    assert PHASE == "8.7"
    assert OUTPUT_SUBDIR == "phase8_7"


def test_output_dir_does_not_overlap_earlier_phases(tmp_path: Path):
    out = resolve_phase8_7_output_dir(tmp_path)
    assert out.name == "phase8_7"
    assert out.parent.name == "ml"
    assert out.parent.parent.name == "processed"
    for earlier in ("phase8_4", "phase8_5", "phase8_6"):
        assert out.name != earlier


def test_readiness_statuses_are_documented():
    assert set(READINESS_STATUSES) == {
        READINESS_READY,
        READINESS_CONDITIONALLY_READY,
        READINESS_NOT_READY,
        READINESS_INSUFFICIENT_EVIDENCE,
    }
    assert set(READINESS_CRITERIA) == set(READINESS_STATUSES)
    for text in READINESS_CRITERIA.values():
        assert isinstance(text, str) and text.strip()


def test_readiness_ready_criteria_require_valid_target_not_feature_count():
    text = READINESS_CRITERIA[READINESS_READY].lower()
    assert "independent" in text
    assert "not sufficient" in text


def test_composite_formula_is_documented_as_weighted_sum():
    assert "walkability_score" in WALKABILITY_COMPOSITE_FORMULA
    for weight in ("0.40", "0.20"):
        assert weight in WALKABILITY_COMPOSITE_FORMULA
    for component in DIMENSION_FEATURES:
        assert component in WALKABILITY_COMPOSITE_FORMULA


def test_measurement_context_documents_temporal_range():
    assert "WorldPop 2020" in FEATURE_MEASUREMENT_CONTEXT
    assert "OSM" in FEATURE_MEASUREMENT_CONTEXT


def test_safeguards_cover_all_phase_constraints():
    joined = " ".join(FEASIBILITY_SAFEGUARDS).lower()
    assert "no supervised model is trained" in joined
    assert "walkability_score is never a target" in joined
    assert "cluster labels" in joined and "not supervised ground truth" in joined
    assert "no imputation" in joined
    assert "no external dataset is downloaded" in joined
    assert "no predictive performance" in joined
    assert "obour_city_nuca is never loaded" in joined
    assert "read-only" in joined


def test_forbidden_area_is_documented_and_excluded():
    assert REJECTED_STUDY_AREAS == UNAVAILABLE_STUDY_AREAS == (FORBIDDEN_AREA,)
    assert FORBIDDEN_AREA not in ALLOWED_STUDY_AREAS


def test_non_target_columns_cover_composites_and_both_profiles():
    assert {"walkability_score", "walkability_class", "cluster_label"} <= NON_TARGET_COLUMNS
    assert set(FORBIDDEN_FEATURE_COLUMNS) <= NON_TARGET_COLUMNS
    assert set(DIMENSION_FEATURES) <= NON_TARGET_COLUMNS
    assert set(INDICATOR_FEATURES) <= NON_TARGET_COLUMNS


# ---------------------------------------------------------------------------
# 2. Configuration
# ---------------------------------------------------------------------------
def test_default_config_thresholds_are_ordered_and_explicit():
    cfg = DEFAULT_CONFIG
    assert 0.0 < cfg.min_required_coverage_fraction < cfg.recommended_coverage_fraction <= 1.0
    assert cfg.min_required_target_observations > 0
    assert cfg.max_measurement_year_gap >= 0
    assert cfg.gaps_m == (0, 500)


def test_config_as_dict_is_json_safe():
    payload = FeasibilityConfig().as_dict()
    assert set(payload) == {
        "min_required_coverage_fraction",
        "recommended_coverage_fraction",
        "min_required_target_observations",
        "reference_measurement_year",
        "max_measurement_year_gap",
        "gaps_m",
    }
    assert payload["gaps_m"] == [0, 500]
    json.dumps(payload)


def test_configured_tasks_and_verdict_sets_are_consistent():
    assert set(SUPPORTED_TASKS) == {"regression", "classification", "neither"}
    assert set(TARGET_VERDICTS) == {
        TARGET_VERDICT_DERIVED,
        "independent_observed",
        TARGET_VERDICT_LABEL,
        TARGET_VERDICT_INPUT,
        TARGET_VERDICT_DESCRIPTOR,
        TARGET_VERDICT_UNKNOWN,
    }


# ---------------------------------------------------------------------------
# 3. Target registry: no independent target exists
# ---------------------------------------------------------------------------
def test_registry_contains_no_independent_target():
    assert DERIVED_TARGET_ASSESSMENTS
    for entry in DERIVED_TARGET_ASSESSMENTS:
        assert entry.independent is False
        assert entry.supports_task == TASK_NEITHER
        assert entry.rationale.strip()


def test_registry_names_are_unique_and_indexable_by_name():
    names = [a.target_name for a in DERIVED_TARGET_ASSESSMENTS]
    assert len(names) == len(set(names))
    from geospatial.clustering.supervised_feasibility import TARGET_REGISTRY

    assert set(TARGET_REGISTRY) == set(names)


def test_walkability_score_is_rejected_as_an_independent_target():
    assessment = evaluate_target_candidate("walkability_score")
    assert assessment["verdict"] == TARGET_VERDICT_DERIVED
    assert assessment["independent"] is False
    assert assessment["supports_task"] == TASK_NEITHER
    with pytest.raises(DerivedTargetError):
        assert_independent_target("walkability_score")


def test_walkability_class_is_rejected():
    with pytest.raises(DerivedTargetError):
        assert_independent_target("walkability_class")


def test_dimension_scores_are_rejected_as_derived():
    for name in DIMENSION_FEATURES:
        assessment = evaluate_target_candidate(name)
        assert assessment["verdict"] == TARGET_VERDICT_DERIVED
        assert assessment["independent"] is False
        with pytest.raises(DerivedTargetError):
            assert_independent_target(name)


def test_cluster_label_is_not_ground_truth():
    assessment = evaluate_target_candidate("cluster_label")
    assert assessment["verdict"] == TARGET_VERDICT_LABEL
    assert assessment["independent"] is False
    assert "ground truth" in assessment["rationale"].lower()
    with pytest.raises(DerivedTargetError):
        assert_independent_target("cluster_label")


def test_cluster_label_rejected_by_registry_even_when_leakage_suite_cannot_detect():
    """The registry rejects ``cluster_label`` independently of the leakage suite.

    ``cluster_label`` is an unsupervised Phase 8.4 label, not a mathematical
    derivation of features: the leakage suite's ``check_direct_derivation``
    cannot mark it ``detected`` (its registry verdict is
    ``unsupervised_label_not_ground_truth``, not ``derived_from_features``, and
    it declares no ``derived_from``). The registry must nevertheless reject it as
    supervised ground truth — the two guards are independent, and the registry is
    the authoritative rejection.
    """
    # The leakage suite cannot positively classify it as a derivation.
    derivation = check_direct_derivation("cluster_label")
    assert derivation.detected is False
    # Yet the registry rejects it outright — it is never independent ground truth.
    assessment = evaluate_target_candidate("cluster_label")
    assert assessment["verdict"] == TARGET_VERDICT_LABEL
    assert assessment["independent"] is False
    assert assessment["supports_task"] == TASK_NEITHER
    assert assessment["derived_from"] == []
    with pytest.raises(DerivedTargetError):
        assert_independent_target("cluster_label")
    # And it remains a non-target column.
    assert "cluster_label" in NON_TARGET_COLUMNS


def test_allocated_population_is_an_input_not_an_outcome():
    assessment = evaluate_target_candidate("allocated_population")
    assert assessment["verdict"] == TARGET_VERDICT_INPUT
    assert assessment["independent"] is False


def test_equity_flags_are_rule_derived():
    for name in ("is_zero_access_15m", "is_below_3_pois_15m", "is_low_acc_score"):
        assert evaluate_target_candidate(name)["verdict"] == TARGET_VERDICT_DERIVED


def test_data_quality_descriptors_are_not_outcomes():
    for name in ("score_completeness", "data_confidence"):
        assert evaluate_target_candidate(name)["verdict"] == TARGET_VERDICT_DESCRIPTOR
        assert evaluate_target_candidate(name)["independent"] is False


def test_unknown_target_is_conservatively_not_independent():
    assessment = evaluate_target_candidate("pedestrian_counts_hypothetical")
    assert assessment["verdict"] == TARGET_VERDICT_UNKNOWN
    assert assessment["independent"] is False
    with pytest.raises(DerivedTargetError):
        assert_independent_target("pedestrian_counts_hypothetical")


def test_target_that_is_a_feature_is_reported_as_leakage():
    assessment = evaluate_target_candidate("acc_band_5m_score", feature_names=INDICATOR_FEATURES)
    assert assessment["independent"] is False
    assert "acc_band_5m_score" in assessment["feature_overlap"]


def test_assert_target_not_feature_detects_feature_and_forbidden_collisions():
    with pytest.raises(TargetLeakageError):
        assert_target_not_feature("local_real_nodes", INDICATOR_FEATURES)
    with pytest.raises(TargetLeakageError):
        assert_target_not_feature("walkability_score", ())
    # A genuinely external name does not collide.
    assert_target_not_feature("observed_pedestrian_count", DIMENSION_FEATURES)


def test_all_feasibility_errors_share_the_base_class():
    for exc in (DerivedTargetError, TargetLeakageError, InsufficientTargetDataError):
        assert issubclass(exc, SupervisedFeasibilityError)


# ---------------------------------------------------------------------------
# 4. Leakage checks
# ---------------------------------------------------------------------------
def test_feature_overlap_check_flags_forbidden_and_feature_names():
    hit = check_target_feature_overlap("walkability_score", DIMENSION_FEATURES)
    assert hit.detected is True and hit.severity == SEVERITY_BLOCKING
    assert hit.kind == LEAKAGE_TARGET_FEATURE_OVERLAP
    miss = check_target_feature_overlap("observed_pedestrian_count", DIMENSION_FEATURES)
    assert miss.detected is False


def test_direct_derivation_check():
    hit = check_direct_derivation("walkability_score")
    assert hit.detected is True and hit.kind == LEAKAGE_DIRECT_DERIVATION
    miss = check_direct_derivation("observed_pedestrian_count")
    assert miss.detected is False


def test_proxy_leakage_check_detects_derived_and_declared_proxies():
    assert check_proxy_leakage("walkability_score").detected is True
    assert check_proxy_leakage("observed_x", proxy_features=("observed_x",)).detected is True
    assert check_proxy_leakage("observed_x").detected is False


def test_spatial_leakage_origin_level_passes_coarse_unit_fails():
    ok = check_spatial_leakage(pd.DataFrame({ORIGIN_ID: ["o1", "o2"]}))
    assert ok.detected is False and ok.kind == LEAKAGE_SPATIAL
    coarse = check_spatial_leakage(pd.DataFrame({BLOCK_ID_COLUMN: ["b1", "b2"]}))
    assert coarse.detected is True and coarse.severity == SEVERITY_HIGH
    fold_only = check_spatial_leakage(pd.DataFrame({FOLD_ID_COLUMN: ["f1"]}))
    assert fold_only.detected is True
    undefined = check_spatial_leakage(pd.DataFrame({"observed_target": [1.0]}))
    assert undefined.detected is False


def test_geographic_matching_risk_without_shared_id():
    risky = check_geographic_matching(pd.DataFrame({"lon": [31.0], "lat": [30.0]}))
    assert risky.detected is True and risky.kind == LEAKAGE_GEOGRAPHIC_MATCHING
    exact = check_geographic_matching(pd.DataFrame({ORIGIN_ID: ["o1"]}))
    assert exact.detected is False


def test_temporal_compatibility_detects_incompatible_year():
    within = check_temporal_compatibility(2020, reference_year=2020, tolerance=3)
    assert within.detected is False
    far = check_temporal_compatibility(2010, reference_year=2020, tolerance=3)
    assert far.detected is True and far.kind == LEAKAGE_TEMPORAL
    unknown = check_temporal_compatibility(None, reference_year=2020, tolerance=3)
    assert unknown.detected is False


def test_target_coverage_detects_insufficient_coverage():
    frame = _origin_frame(3)
    low = check_target_coverage(frame, total_origins=10, min_coverage_fraction=0.60)
    assert low.detected is True and low.kind == LEAKAGE_INSUFFICIENT_COVERAGE
    frame_full = _origin_frame(9)
    ok = check_target_coverage(frame_full, total_origins=10, min_coverage_fraction=0.60)
    assert ok.detected is False


def test_target_coverage_excludes_missing_target_values():
    frame = pd.DataFrame(
        {ORIGIN_ID: [f"o{i}" for i in range(10)], "observed_target": [1.0] * 4 + [None] * 6}
    )
    finding = check_target_coverage(
        frame, total_origins=10, min_coverage_fraction=0.60, target_col="observed_target"
    )
    assert finding.detected is True  # only 4 covered of 10


def test_target_coverage_requires_positive_total_and_origin_column():
    with pytest.raises(InsufficientTargetDataError):
        check_target_coverage(_origin_frame(1), total_origins=0, min_coverage_fraction=0.6)
    with pytest.raises(InsufficientTargetDataError):
        check_target_coverage(
            pd.DataFrame({"observed_target": [1.0]}),
            total_origins=10,
            min_coverage_fraction=0.6,
        )


def test_duplicate_target_observations_detect_conflicts():
    conflicting = pd.DataFrame(
        {ORIGIN_ID: ["o1", "o1", "o2"], "observed_target": [1.0, 2.0, 3.0]}
    )
    hit = check_duplicate_target_observations(conflicting, target_col="observed_target")
    assert hit.detected is True and hit.kind == LEAKAGE_DUPLICATE_OBSERVATIONS

    benign = pd.DataFrame(
        {ORIGIN_ID: ["o1", "o1", "o2"], "observed_target": [1.0, 1.0, 3.0]}
    )
    ok = check_duplicate_target_observations(benign, target_col="observed_target")
    assert ok.detected is False

    clean = pd.DataFrame({ORIGIN_ID: ["o1", "o2"], "observed_target": [1.0, 2.0]})
    assert check_duplicate_target_observations(clean, target_col="observed_target").detected is False


def test_duplicate_check_requires_origin_and_target_columns():
    with pytest.raises(InsufficientTargetDataError):
        check_duplicate_target_observations(
            pd.DataFrame({"observed_target": [1.0]}), target_col="observed_target"
        )
    with pytest.raises(InsufficientTargetDataError):
        check_duplicate_target_observations(pd.DataFrame({ORIGIN_ID: ["o1"]}), target_col="missing")


def test_incompatible_measurement_periods_within_a_target():
    assert check_measurement_period_consistency([2020, 2020], tolerance=3).detected is False
    assert check_measurement_period_consistency([2020], tolerance=3).detected is False
    hit = check_measurement_period_consistency([2010, 2020], tolerance=3)
    assert hit.detected is True and hit.kind == LEAKAGE_INCOMPATIBLE_PERIODS
    assert check_measurement_period_consistency([2018, 2020], tolerance=3).detected is False


def test_leakage_kinds_constant_is_complete():
    assert set(LEAKAGE_KINDS) == {
        LEAKAGE_TARGET_FEATURE_OVERLAP,
        LEAKAGE_DIRECT_DERIVATION,
        "proxy_leakage",
        LEAKAGE_SPATIAL,
        LEAKAGE_TEMPORAL,
        LEAKAGE_GEOGRAPHIC_MATCHING,
        LEAKAGE_INSUFFICIENT_COVERAGE,
        LEAKAGE_DUPLICATE_OBSERVATIONS,
        LEAKAGE_INCOMPATIBLE_PERIODS,
    }


def test_leakage_suite_without_frame_is_fail_closed_not_free():
    """A required check skipped for want of evidence must never be a pass."""
    report = run_leakage_suite("observed_pedestrian_count")
    assert report["any_detected"] is False
    # Fail-closed: an unevaluable required check yields unable_to_assess,
    # so leakage_free can never be produced merely because nothing was detected.
    assert report["leakage_status"] == LEAKAGE_STATUS_UNABLE
    assert report["leakage_free"] is False
    for kind in (
        LEAKAGE_SPATIAL,
        LEAKAGE_GEOGRAPHIC_MATCHING,
        LEAKAGE_DUPLICATE_OBSERVATIONS,
        LEAKAGE_INSUFFICIENT_COVERAGE,
    ):
        assert kind in report["skipped_checks"]
    # Those four are gating (required) checks, not advisory ones.
    assert set(report["skipped_required_checks"]) >= {
        LEAKAGE_SPATIAL,
        LEAKAGE_GEOGRAPHIC_MATCHING,
        LEAKAGE_DUPLICATE_OBSERVATIONS,
        LEAKAGE_INSUFFICIENT_COVERAGE,
    }


def test_required_and_optional_leakage_checks_partition_all_checks():
    """Required vs optional checks are explicit and disjoint."""
    required = set(REQUIRED_LEAKAGE_CHECKS)
    optional = set(OPTIONAL_LEAKAGE_CHECKS)
    assert required and optional
    assert not (required & optional)
    assert required | optional == set(LEAKAGE_KINDS)
    # The within-target period diagnostic is advisory; temporal leakage gates.
    assert LEAKAGE_INCOMPATIBLE_PERIODS in optional
    assert LEAKAGE_TEMPORAL in required
    assert LEAKAGE_SPATIAL in required
    assert LEAKAGE_INSUFFICIENT_COVERAGE in required


def test_leakage_suite_reports_required_and_optional_checks_explicitly():
    report = run_leakage_suite("observed_pedestrian_count")
    assert report["required_checks"] == list(REQUIRED_LEAKAGE_CHECKS)
    assert report["optional_checks"] == list(OPTIONAL_LEAKAGE_CHECKS)


def test_leakage_suite_clear_only_when_every_required_check_actually_ran():
    """leakage_free=True is possible *only* for an assessed no_leakage_detected."""
    frame = pd.DataFrame(
        {ORIGIN_ID: [f"o{i:03d}" for i in range(10)], "observed_target": [1.0] * 10}
    )
    report = run_leakage_suite(
        "observed_target",
        target_frame=frame,
        total_origins=10,
        target_year=2020,
        observation_years=[2020],
    )
    assert report["leakage_status"] == LEAKAGE_STATUS_CLEAR
    assert report["leakage_free"] is True
    assert report["any_detected"] is False
    assert report["skipped_required_checks"] == []
    assert report["unevaluated_required_checks"] == []


def test_leakage_suite_missing_target_column_is_unable_to_assess():
    """A frame without the target column cannot be coverage/duplicate-checked."""
    frame = pd.DataFrame({ORIGIN_ID: ["o1", "o2"]})
    report = run_leakage_suite(
        "observed_target", target_frame=frame, total_origins=10, target_year=2020,
        observation_years=[2020],
    )
    assert report["leakage_status"] == LEAKAGE_STATUS_UNABLE
    assert report["leakage_free"] is False
    assert LEAKAGE_DUPLICATE_OBSERVATIONS in report["skipped_required_checks"]
    assert LEAKAGE_INSUFFICIENT_COVERAGE in report["skipped_required_checks"]


def test_leakage_suite_unknown_measurement_year_is_unable_to_assess():
    """No target year -> temporal leakage cannot be confirmed; never a pass."""
    frame = pd.DataFrame(
        {ORIGIN_ID: [f"o{i:03d}" for i in range(10)], "observed_target": [1.0] * 10}
    )
    report = run_leakage_suite(
        "observed_target", target_frame=frame, total_origins=10, target_year=None
    )
    assert report["leakage_status"] == LEAKAGE_STATUS_UNABLE
    assert report["leakage_free"] is False
    assert LEAKAGE_TEMPORAL in report["unevaluated_required_checks"]
    # The target is still leakage_free=False, even though nothing was detected.
    assert report["any_detected"] is False


def test_leakage_suite_flags_derived_target_as_blocking():
    report = run_leakage_suite(
        "walkability_score", feature_names=DIMENSION_FEATURES + INDICATOR_FEATURES
    )
    assert report["any_detected"] is True
    assert report["leakage_free"] is False
    assert LEAKAGE_DIRECT_DERIVATION in report["blocking_kinds"]
    assert LEAKAGE_TARGET_FEATURE_OVERLAP in report["blocking_kinds"]


def test_leakage_suite_with_frame_runs_coverage_and_duplicate_checks():
    frame = pd.DataFrame(
        {ORIGIN_ID: ["o1", "o1"], "observed_target": [1.0, 2.0]}
    )
    report = run_leakage_suite(
        "observed_target",
        target_frame=frame,
        total_origins=10,
        target_year=2020,
        observation_years=[2020],
    )
    kinds = {c["kind"] for c in report["checks"]}
    assert LEAKAGE_DUPLICATE_OBSERVATIONS in kinds
    assert LEAKAGE_INSUFFICIENT_COVERAGE in kinds
    assert report["any_detected"] is True


def test_leakage_finding_as_dict_is_json_safe():
    finding = check_direct_derivation("walkability_score")
    payload = finding.as_dict()
    json.dumps(payload)
    assert set(payload) == {"kind", "severity", "detected", "detail", "evaluated"}


def test_unevaluable_findings_carry_evaluated_false():
    """The fail-closed primitive: unevaluable checks are not passes."""
    # No spatial identifier -> spatial leakage cannot be assessed.
    spatial = check_spatial_leakage(pd.DataFrame({"observed_target": [1.0]}))
    assert spatial.detected is False and spatial.evaluated is False
    # No origin_id and no coordinates -> matching is undefined.
    geom = check_geographic_matching(pd.DataFrame({"observed_target": [1.0]}))
    assert geom.detected is False and geom.evaluated is False
    # Unknown measurement year -> temporal compatibility cannot be confirmed.
    temporal = check_temporal_compatibility(None, reference_year=2020, tolerance=3)
    assert temporal.detected is False and temporal.evaluated is False
    # No per-observation years -> within-target period consistency unknown.
    period = check_measurement_period_consistency([], tolerance=3)
    assert period.detected is False and period.evaluated is False
    # A check that genuinely ran and found nothing is evaluated.
    ran = check_direct_derivation("observed_pedestrian_count")
    assert ran.detected is False and ran.evaluated is True


# ---------------------------------------------------------------------------
# 5. External target inventory
# ---------------------------------------------------------------------------
def test_external_inventory_is_non_empty_and_unverified():
    assert EXTERNAL_TARGET_INVENTORY
    for candidate in EXTERNAL_TARGET_INVENTORY:
        assert candidate.verification_status == VERIFICATION_PROPOSED_NOT_VERIFIED
        assert candidate.supported_task in SUPPORTED_TASKS
        assert candidate.potential_biases


def test_external_inventory_candidates_declare_required_fields():
    for candidate in EXTERNAL_TARGET_INVENTORY:
        payload = candidate.as_dict()
        for field in (
            "target_concept",
            "measurement_unit",
            "potential_source",
            "geographic_coverage_requirement",
            "spatial_resolution_requirement",
            "temporal_coverage_and_frequency",
            "join_key_or_matching",
            "expected_sample_size_requirement",
            "independent_from_existing_features",
            "verification_status",
        ):
            assert str(payload[field]).strip()


def test_external_inventory_marks_candidates_as_proposed_not_verified():
    cand = EXTERNAL_TARGET_INVENTORY[0]
    assert cand.as_dict()["verification_status"] == VERIFICATION_PROPOSED_NOT_VERIFIED
    # At least one candidate must be usable for regression only after verification.
    assert any(c.supported_task == TASK_REGRESSION for c in EXTERNAL_TARGET_INVENTORY)


def test_verified_sources_are_inputs_not_targets():
    assert VERIFIED_SOURCES_NOT_INDEPENDENT
    for source in VERIFIED_SOURCES_NOT_INDEPENDENT:
        assert source["status"] == VERIFICATION_VERIFIED_SOURCE_NOT_INDEPENDENT
        assert source["why_not_a_target"].strip()


def test_external_inventory_proposes_named_sources_unverified():
    """Concrete named providers are offered as leads, never as verified facts."""
    with_names = [c for c in EXTERNAL_TARGET_INVENTORY if c.candidate_named_sources]
    assert with_names, "expected at least one concrete named lead"
    for candidate in EXTERNAL_TARGET_INVENTORY:
        for name in candidate.candidate_named_sources:
            # Every named lead must be explicitly marked proposed/unverified.
            assert "proposed" in name.lower()
            assert "unverified" in name.lower()
            # No URL may be smuggled into the inventory.
            assert "http://" not in name and "https://" not in name


def test_external_inventory_named_sources_are_carried_into_outputs():
    frame = build_external_target_inventory_frame()
    assert "candidate_named_sources" in frame.columns
    as_list = build_external_target_inventory()
    assert any(entry["candidate_named_sources"] for entry in as_list)
    for entry in as_list:
        # The field is always present and JSON-serialisable.
        assert isinstance(entry["candidate_named_sources"], list)


def test_external_inventory_preserves_observed_vs_derived_distinction():
    """Independent observed targets and derived analytical indicators are distinct."""
    for candidate in EXTERNAL_TARGET_INVENTORY:
        # Every external candidate is an *observed* independent target concept,
        # never one of the project's own derived analytical quantities.
        assert candidate.target_concept not in NON_TARGET_COLUMNS
        assert candidate.independent_from_existing_features.strip()
    # The derived quantities remain non-targets.
    assert {"walkability_score", "walkability_class", "cluster_label"} <= NON_TARGET_COLUMNS


def test_inventory_builders_return_plain_structures():
    as_list = build_external_target_inventory()
    assert isinstance(as_list, list) and isinstance(as_list[0], dict)
    json.dumps(as_list)

    frame = build_external_target_inventory_frame()
    assert len(frame) == len(EXTERNAL_TARGET_INVENTORY)
    assert "potential_biases" in frame.columns
    assert "verification_status" in frame.columns


# ---------------------------------------------------------------------------
# 6. Readiness classification
# ---------------------------------------------------------------------------
def _evidence(**overrides) -> ReadinessEvidence:
    base = dict(
        study_area_id=AREA_A,
        independent_target_present=True,
        target_name="observed_pedestrian_count",
        eligible_origin_count=140,
        n_target_observations=140,
        target_coverage_fraction=0.95,
        measurement_period_compatible=True,
        leakage_status=LEAKAGE_STATUS_CLEAR,
        validation_strategy_defined=True,
    )
    base.update(overrides)
    return ReadinessEvidence(**base)


def test_no_independent_target_is_not_ready():
    result = classify_readiness(_evidence(independent_target_present=False))
    assert result["status"] == READINESS_NOT_READY
    assert result["reasons"]


def test_leakage_detected_target_is_not_ready():
    result = classify_readiness(_evidence(leakage_status=LEAKAGE_STATUS_DETECTED))
    assert result["status"] == READINESS_NOT_READY
    assert result["leakage_status"] == LEAKAGE_STATUS_DETECTED


def test_unable_to_assess_leakage_is_insufficient_evidence_not_a_pass():
    """A skipped/unevaluable required check can never yield ready."""
    result = classify_readiness(_evidence(leakage_status=LEAKAGE_STATUS_UNABLE))
    assert result["status"] == READINESS_INSUFFICIENT_EVIDENCE
    # unable_to_assess is a *derived reporting* False, never an implied pass.
    assert result["leakage_status"] == LEAKAGE_STATUS_UNABLE
    assert result["leakage_free"] is False
    assert "unable_to_assess" in " ".join(result["reasons"])


def test_missing_leakage_evidence_cannot_yield_ready():
    """leakage_status=None (no assessment at all) is unknown, never a pass."""
    result = classify_readiness(_evidence(leakage_status=None, leakage_free=None))
    assert result["status"] == READINESS_INSUFFICIENT_EVIDENCE
    # A missing status resolves to unable_to_assess — never clear.
    assert result["leakage_status"] == LEAKAGE_STATUS_UNABLE
    assert "leakage assessment" in " ".join(result["reasons"])


def test_leakage_free_true_without_status_cannot_produce_ready():
    """The legacy boolean bypass: leakage_free=True alone must never yield ready.

    A bare boolean can never *establish* a certified no_leakage_detected. Even
    with every other readiness requirement satisfied, an absent leakage_status
    must resolve to unable_to_assess and block the ready classification.
    """
    result = classify_readiness(_evidence(leakage_status=None, leakage_free=True))
    assert result["status"] != READINESS_READY
    assert result["status"] == READINESS_INSUFFICIENT_EVIDENCE
    assert result["leakage_status"] == LEAKAGE_STATUS_UNABLE
    assert result["leakage_free"] is False


def test_missing_leakage_status_resolves_to_unable_to_assess():
    """An absent leakage_status must resolve to unable_to_assess, not clear."""
    for legacy in (True, False, None):
        result = classify_readiness(_evidence(leakage_status=None, leakage_free=legacy))
        if legacy is False:
            # A legacy False is a detection, never an unassessable state.
            assert result["leakage_status"] == LEAKAGE_STATUS_DETECTED
        else:
            assert result["leakage_status"] == LEAKAGE_STATUS_UNABLE


def test_explicit_clear_leakage_status_still_yields_ready():
    """An explicit, valid tri-state no_leakage_detected is authoritative."""
    result = classify_readiness(_evidence(leakage_status=LEAKAGE_STATUS_CLEAR))
    assert result["status"] == READINESS_READY
    assert result["leakage_status"] == LEAKAGE_STATUS_CLEAR
    assert result["leakage_free"] is True


def test_legacy_leakage_free_false_is_conservatively_detected():
    """A legacy leakage_free=False remains conservatively honoured as detected."""
    result = classify_readiness(_evidence(leakage_status=None, leakage_free=False))
    assert result["status"] == READINESS_NOT_READY
    assert result["leakage_status"] == LEAKAGE_STATUS_DETECTED
    assert result["leakage_free"] is False


def test_explicit_tri_state_status_is_authoritative_over_legacy_boolean():
    """An explicit status always wins, in either direction."""
    # unable + legacy True -> unable (not ready).
    unable = classify_readiness(
        _evidence(leakage_status=LEAKAGE_STATUS_UNABLE, leakage_free=True)
    )
    assert unable["leakage_status"] == LEAKAGE_STATUS_UNABLE
    assert unable["status"] == READINESS_INSUFFICIENT_EVIDENCE
    # clear + legacy False -> clear (legacy False cannot override an explicit pass).
    clear = classify_readiness(
        _evidence(leakage_status=LEAKAGE_STATUS_CLEAR, leakage_free=False)
    )
    assert clear["leakage_status"] == LEAKAGE_STATUS_CLEAR
    assert clear["status"] == READINESS_READY


def test_explicit_leakage_status_overrides_legacy_boolean():
    """The classifier acts on the tri-state status, not the boolean."""
    result = classify_readiness(
        _evidence(leakage_status=LEAKAGE_STATUS_UNABLE, leakage_free=True)
    )
    assert result["status"] == READINESS_INSUFFICIENT_EVIDENCE


def test_unknown_leakage_status_value_is_rejected():
    with pytest.raises(SupervisedFeasibilityError):
        classify_readiness(_evidence(leakage_status="probably_fine"))


def test_ready_payload_reports_clear_leakage_status():
    result = classify_readiness(_evidence())
    assert result["status"] == READINESS_READY
    assert result["leakage_status"] == LEAKAGE_STATUS_CLEAR
    assert result["leakage_free"] is True


def test_missing_determination_yields_insufficient_evidence():
    result = classify_readiness(_evidence(n_target_observations=None))
    assert result["status"] == READINESS_INSUFFICIENT_EVIDENCE
    assert "observation count" in " ".join(result["reasons"])


def test_every_missing_determination_downgrades_to_insufficient_evidence():
    for field in ("n_target_observations", "target_coverage_fraction", "measurement_period_compatible"):
        result = classify_readiness(_evidence(**{field: None}))
        assert result["status"] == READINESS_INSUFFICIENT_EVIDENCE


def test_below_minimum_observation_count_is_not_ready():
    result = classify_readiness(
        _evidence(n_target_observations=DEFAULT_CONFIG.min_required_target_observations - 1)
    )
    assert result["status"] == READINESS_NOT_READY


def test_below_minimum_coverage_is_not_ready():
    result = classify_readiness(
        _evidence(target_coverage_fraction=DEFAULT_CONFIG.min_required_coverage_fraction - 0.01)
    )
    assert result["status"] == READINESS_NOT_READY


def test_incompatible_period_is_not_ready():
    result = classify_readiness(_evidence(measurement_period_compatible=False))
    assert result["status"] == READINESS_NOT_READY


def test_ready_requires_recommended_coverage_and_validation_strategy():
    result = classify_readiness(_evidence())
    assert result["status"] == READINESS_READY
    assert result["criteria"] == READINESS_CRITERIA[READINESS_READY]


def test_conditionally_ready_below_recommended_coverage():
    result = classify_readiness(
        _evidence(target_coverage_fraction=DEFAULT_CONFIG.min_required_coverage_fraction + 0.01)
    )
    assert result["status"] == READINESS_CONDITIONALLY_READY


def test_conditionally_ready_when_validation_strategy_undefined():
    result = classify_readiness(_evidence(validation_strategy_defined=False))
    assert result["status"] == READINESS_CONDITIONALLY_READY


def test_project_readiness_worst_area_dominates():
    ready = classify_readiness(_evidence(study_area_id=AREA_A))
    blocked = classify_readiness(
        _evidence(study_area_id=AREA_B, independent_target_present=False)
    )
    project = build_project_readiness_assessment([ready, blocked])
    assert project["status"] == READINESS_NOT_READY
    assert project["per_area_status"][AREA_B] == READINESS_NOT_READY


def test_project_readiness_aggregation_is_explicit_worst_area():
    project = build_project_readiness_assessment(
        [classify_readiness(_evidence()), classify_readiness(_evidence(study_area_id=AREA_B))]
    )
    assert project["aggregation_rule"] == "worst_area"
    assert "worst" in project["aggregation_note"].lower()


def test_insufficient_evidence_outranks_conditionally_ready_in_aggregation():
    """Unable-to-assess evidence dominates a merely conditional area."""
    conditional = classify_readiness(
        _evidence(
            study_area_id=AREA_A,
            target_coverage_fraction=DEFAULT_CONFIG.min_required_coverage_fraction + 0.01,
        )
    )
    unable = classify_readiness(
        _evidence(study_area_id=AREA_B, leakage_status=LEAKAGE_STATUS_UNABLE)
    )
    assert conditional["status"] == READINESS_CONDITIONALLY_READY
    project = build_project_readiness_assessment([conditional, unable])
    assert project["status"] == READINESS_INSUFFICIENT_EVIDENCE


def test_project_readiness_with_no_areas_is_insufficient_evidence():
    project = build_project_readiness_assessment([])
    assert project["status"] == READINESS_INSUFFICIENT_EVIDENCE
    assert project["areas_assessed"] == 0


def test_project_payload_schema():
    project = build_project_readiness_assessment(
        [classify_readiness(_evidence()), classify_readiness(_evidence(study_area_id=AREA_B))]
    )
    assert set(project) >= {
        "status",
        "criteria",
        "areas_assessed",
        "counts_by_status",
        "blocking_gate",
        "per_area_status",
    }
    json.dumps(project)


# ---------------------------------------------------------------------------
# 7. Consolidated builders and output schemas
# ---------------------------------------------------------------------------
def test_target_feasibility_payload_schema():
    payload = build_target_feasibility_assessment()
    assert payload["phase"] == PHASE
    assert payload["independent_target_present"] is False
    assert "NOT YET SCIENTIFICALLY FEASIBLE" in payload["verdict"]
    assert len(payload["candidate_target_assessments"]) == len(DERIVED_TARGET_ASSESSMENTS)
    assert payload["why_blocked"] and payload["what_is_required"]
    assert payload["config"] == DEFAULT_CONFIG.as_dict()
    assert payload["reproducibility"]["models_trained"] is False
    assert payload["reproducibility"]["external_data_downloaded"] is False
    json.dumps(payload)


def test_leakage_payload_schema_and_detects_derived_targets():
    payload = build_leakage_assessment_payload()
    assert set(payload["leakage_kinds"]) == set(LEAKAGE_KINDS)
    assert payload["summary"]["targets_assessed"] == len(DERIVED_TARGET_ASSESSMENTS)
    assert payload["summary"]["targets_with_blocking_leakage"] >= 1
    by_name = {t["target_name"]: t for t in payload["target_assessments"]}
    assert LEAKAGE_DIRECT_DERIVATION in by_name["walkability_score"]["blocking_kinds"]
    for entry in payload["target_assessments"]:
        assert "registry_verdict" in entry
    json.dumps(payload)


def test_readiness_frames_schema():
    # Build two synthetic area payloads without any disk access.
    area_assessments = [
        classify_readiness(_evidence(study_area_id=AREA_A, independent_target_present=False)),
        classify_readiness(_evidence(study_area_id=AREA_B, independent_target_present=False)),
    ]
    frame, payload = build_readiness_frames(area_assessments)
    assert set(frame.columns) >= {
        "study_area_id",
        "status",
        "independent_target_present",
        "eligible_origin_count",
        "reasons",
    }
    assert len(frame) == 2
    assert payload["project"]["status"] == READINESS_NOT_READY
    json.dumps(payload)


def test_assessment_metadata_schema():
    payload = build_assessment_metadata()
    assert payload["phase"] == PHASE
    assert payload["thresholds"] == DEFAULT_CONFIG.as_dict()
    assert payload["documented_eligible_origin_counts"] == dict(DOCUMENTED_ELIGIBLE_ORIGINS)
    assert payload["moran_i_reference"] == dict(MORAN_I_REFERENCE)
    assert payload["assumptions"] and payload["limitations"]
    assert payload["safeguards"] == list(FEASIBILITY_SAFEGUARDS)
    assert payload["methodology"]["leakage_checks"] == list(LEAKAGE_KINDS)
    json.dumps(payload)


def test_assessment_metadata_declares_leakage_and_caveat_contract():
    payload = build_assessment_metadata()
    methodology = payload["methodology"]
    assert methodology["required_leakage_checks"] == list(REQUIRED_LEAKAGE_CHECKS)
    assert methodology["optional_leakage_checks"] == list(OPTIONAL_LEAKAGE_CHECKS)
    assert methodology["leakage_statuses"] == list(LEAKAGE_STATUSES)
    assert "unable_to_assess" in methodology["leakage_rule"]
    assert "worst" in methodology["readiness_aggregation"].lower()
    # Global caveats are carried verbatim from clustering_validation.
    assert payload["global_validation_caveats"] == VALIDATION_CAVEATS[GLOBAL_CAVEAT_KEY]


def test_thresholds_are_documented_as_project_conventions():
    payload = build_assessment_metadata()
    note = payload["thresholds_note"].lower()
    assert "convention" in note
    assert "not empirically" in note or "not empirical" in note


def test_leakage_payload_declares_fail_closed_tri_state():
    payload = build_leakage_assessment_payload()
    assert payload["leakage_statuses"] == list(LEAKAGE_STATUSES)
    assert payload["required_checks"] == list(REQUIRED_LEAKAGE_CHECKS)
    assert payload["optional_checks"] == list(OPTIONAL_LEAKAGE_CHECKS)
    assert "unable_to_assess" in payload["leakage_semantics"]
    summary = payload["summary"]
    for key in ("targets_leakage_detected", "targets_unable_to_assess", "targets_leakage_free"):
        assert key in summary
    # No candidate is ever certified leakage-free from an unassessed suite.
    assert summary["targets_leakage_free"] == 0
    # Every target is either positively detected or explicitly unable_to_assess;
    # nothing falls silently through to a pass.
    assert (
        summary["targets_leakage_detected"] + summary["targets_unable_to_assess"]
        == len(DERIVED_TARGET_ASSESSMENTS)
    )
    for entry in payload["target_assessments"]:
        assert entry["leakage_status"] in LEAKAGE_STATUSES
        assert entry["leakage_free"] is (entry["leakage_status"] == LEAKAGE_STATUS_CLEAR)
        assert entry["leakage_status"] != LEAKAGE_STATUS_CLEAR


def test_readiness_payload_carries_global_and_per_area_caveats():
    area_assessments = [
        classify_readiness(_evidence(study_area_id=AREA_A, independent_target_present=False))
    ]
    _, payload = build_readiness_frames(area_assessments)
    caveats = payload["validation_caveats"]
    assert caveats["global"] == VALIDATION_CAVEATS[GLOBAL_CAVEAT_KEY]
    per_area = caveats["per_area"]
    assert set(per_area) == set(DOCUMENTED_ELIGIBLE_ORIGINS)
    # The wording is preserved verbatim, never paraphrased.
    assert per_area[AREA_B] == VALIDATION_CAVEATS[AREA_B]
    assert payload["leakage_statuses"] == list(LEAKAGE_STATUSES)
    json.dumps(payload)


# ---------------------------------------------------------------------------
# 8. Per-area assessment against the synthetic on-disk project
# ---------------------------------------------------------------------------
def test_area_assessment_reads_eligible_count_and_is_not_ready(synthetic_project):
    payload = build_area_readiness_assessment(AREA_A, root=synthetic_project.root)
    assert payload["status"] == READINESS_NOT_READY
    assert payload["eligible_origin_count"] == _N_ELIGIBLE
    assert payload["independent_target_present"] is False
    assert payload["documented_eligible_origins"] == DOCUMENTED_ELIGIBLE_ORIGINS[AREA_A]
    assert payload["moran_i_reference"] == MORAN_I_REFERENCE[AREA_A]
    json.dumps(payload)


def test_area_assessment_includes_global_and_area_caveats(synthetic_project):
    payload = build_area_readiness_assessment(AREA_A, root=synthetic_project.root)
    caveats = payload["caveats"]
    # Project-wide caveats must never be dropped from a per-area assessment.
    assert caveats["global"] == VALIDATION_CAVEATS[GLOBAL_CAVEAT_KEY]
    assert VALIDATION_CAVEATS[AREA_A] == [
        c for c in caveats["area"] if c in VALIDATION_CAVEATS[AREA_A]
    ]
    json.dumps(payload)


def test_area_assessment_never_fabricates_a_count_when_metadata_absent(tmp_path: Path):
    payload = build_area_readiness_assessment(AREA_A, root=tmp_path)
    assert payload["eligible_origin_count"] is None
    assert payload["status"] == READINESS_NOT_READY


def test_forbidden_study_area_is_rejected_by_area_assessment(synthetic_project):
    with pytest.raises(DisallowedStudyAreaError):
        build_area_readiness_assessment(FORBIDDEN_AREA, root=synthetic_project.root)


def test_run_phase8_7_rejects_forbidden_study_area(synthetic_project):
    with pytest.raises(DisallowedStudyAreaError):
        run_phase8_7(
            areas=(FORBIDDEN_AREA,),
            root=synthetic_project.root,
            output_dir=synthetic_project.output_dir,
        )


def test_run_phase8_7_writes_all_artifacts(synthetic_project):
    result = run_phase8_7(root=synthetic_project.root, output_dir=synthetic_project.output_dir)
    out = synthetic_project.output_dir
    expected = {
        "phase8_7_external_target_inventory.csv",
        "phase8_7_external_target_inventory.json",
        "phase8_7_target_feasibility_assessment.json",
        "phase8_7_leakage_assessment.json",
        "phase8_7_area_readiness.csv",
        "phase8_7_area_readiness.json",
        "phase8_7_assessment_metadata.json",
        "phase8_7_feasibility_report.md",
    }
    written = {p.name for p in out.iterdir()}
    assert expected <= written
    assert result["project_status"] == READINESS_NOT_READY
    assert "NOT YET SCIENTIFICALLY FEASIBLE" in result["verdict"]
    assert len(result["area_assessments"]) == len(ALLOWED_STUDY_AREAS)
    for key in (
        "inventory_csv",
        "inventory_json",
        "target_feasibility",
        "leakage_assessment",
        "readiness_csv",
        "readiness_json",
        "assessment_metadata",
        "feasibility_report",
    ):
        assert key in result["paths"]

    # The JSON artifacts must round-trip and state the blocked verdict.
    feasibility = json.loads(
        (out / "phase8_7_target_feasibility_assessment.json").read_text(encoding="utf-8")
    )
    assert feasibility["independent_target_present"] is False


def test_run_phase8_7_areas_are_kept_separate(synthetic_project):
    result = run_phase8_7(root=synthetic_project.root, output_dir=synthetic_project.output_dir)
    area_ids = {a["study_area_id"] for a in result["area_assessments"]}
    assert area_ids == set(ALLOWED_STUDY_AREAS)
    assert FORBIDDEN_AREA not in area_ids


# ---------------------------------------------------------------------------
# 9. Preservation of Phase 8.1–8.6 artifacts
# ---------------------------------------------------------------------------
def test_run_phase8_7_preserves_existing_artifacts(synthetic_project):
    before = _snapshot_tree(synthetic_project.ml_dir)
    assert before  # the fixture wrote Phase 8.1–8.6 stand-ins
    run_phase8_7(root=synthetic_project.root, output_dir=synthetic_project.output_dir)
    after = _snapshot_tree(synthetic_project.ml_dir)
    assert after == before


def test_run_phase8_7_writes_only_inside_the_output_dir(synthetic_project):
    run_phase8_7(root=synthetic_project.root, output_dir=synthetic_project.output_dir)
    # The default Phase 8.7 directory must not have been created implicitly.
    assert not resolve_phase8_7_output_dir(synthetic_project.root).exists()
    produced = {p.name for p in synthetic_project.output_dir.iterdir()}
    assert produced  # outputs landed in the requested directory only
