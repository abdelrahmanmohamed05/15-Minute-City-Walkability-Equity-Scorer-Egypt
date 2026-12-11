"""Reproducible CLI runner for Phase 8.6: clustering explainability.

This runner is a **read-only, descriptive explainability** entry point built on
top of the exploratory Phase 8.4 baseline clustering (the primary source of
cluster membership) and the Phase 8.5 spatial-fold validation artifacts
(supporting stability evidence). For every active study area and for each Phase
8.1 profile **independently** (dimension-level and indicator-level) it:

- loads the read-only Phase 8.4 baseline clustering for that (area, profile)
  (``data/processed/ml/phase8_4/{area}/{profile_label}/``) as the descriptive
  reference grouping and asserts one-to-one ``origin_id`` alignment against the
  Phase 8.1 feature matrix (row position is never used);
- profiles every valid input feature per cluster and area-wide, using the
  **original, unscaled** feature values (count, share of eligible, mean, median,
  std, IQR, min, max, missing count);
- computes per (cluster, feature) descriptive distinction metrics (raw mean /
  median difference, Cohen's d vs the complement, a bounded unit-free
  separation score) and ranks features by the unit-free separation score only;
- builds neutral, feature-derived interpretation summaries with explicit
  thresholds (no value judgements; no forced labels);
- integrates the Phase 8.5 Gap 0 / Gap 500 stability evidence under one explicit
  rule-based confidence classification (no combined numeric confidence score is
  fabricated; infeasible folds remain visible);
- compares the two profiles **within** each area without matching cluster ids;
- reports per-cluster geographic context in EPSG:32636 as *supporting context*
  only (coordinates are never explanatory features).

Outputs are written to ``data/processed/ml/phase8_6/`` (never overlapping Phase
8.4 / 8.5). Nothing is trained against ``walkability_score``, the two profiles
are never merged and no study areas are combined. Every Phase 2-8.5 artifact is
read only. This is unsupervised, descriptive explainability — not causal
inference and not supervised feature importance.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geospatial.clustering.explainability import (
    DEFAULT_CONFIG,
    DEFAULT_GAPS_M,
    EXPLAINABILITY_SAFEGUARDS,
    STABILITY_CONFIDENCE_RULE,
    resolve_phase8_6_output_dir,
    run_phase8_6,
)
from geospatial.clustering.feature_matrix import (
    ALLOWED_STUDY_AREAS,
    FeatureMatrixError,
    assert_allowed_area,
)
from geospatial.clustering.clustering_validation import (
    GAP_INTERPRETATION_NOTE,
    VALIDATION_CAVEATS,
)
from geospatial.utils.logging import setup_geospatial_logging


def display_path(path: Path, root: Path = PROJECT_ROOT) -> str:
    """Return a log-friendly display string for a possibly-relative path."""
    resolved = Path(path).resolve()
    try:
        return str(resolved.relative_to(Path(root).resolve()))
    except ValueError:
        return str(resolved)


def _parse_csv(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run Phase 8.6 clustering explainability for the exploratory Phase "
            "8.4 clusters (dimension and indicator profiles, per study area). "
            "Descriptive only - no model is trained and no source artifact is "
            "modified."
        )
    )
    parser.add_argument(
        "--area",
        default="all",
        help="Study area ID (heliopolis, nasr_city, obour_city) or 'all'.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Output directory (defaults to data/processed/ml/phase8_6).",
    )
    parser.add_argument(
        "--gaps",
        default=",".join(str(g) for g in DEFAULT_GAPS_M),
        help=(
            "Comma-separated Phase 8.5 spatial gaps (metres) whose stability "
            "evidence is integrated (default: 0,500)."
        ),
    )
    parser.add_argument(
        "--distinguishing-threshold",
        type=float,
        default=DEFAULT_CONFIG.distinguishing_separation_threshold,
        help=(
            "Unit-free separation score at/above which a feature is called "
            "distinguishing (default: 0.50)."
        ),
    )
    parser.add_argument(
        "--moderate-threshold",
        type=float,
        default=DEFAULT_CONFIG.moderate_separation_threshold,
        help=(
            "Unit-free separation score at/above which a feature is called "
            "moderate (default: 0.15)."
        ),
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=DEFAULT_CONFIG.top_k_features,
        help="Number of distinguishing features quoted per cluster (default: 3).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    log_path = PROJECT_ROOT / "data" / "reports" / "phase8" / "phase8_6_explainability.log"
    logger = setup_geospatial_logging(name="geospatial.phase8.6", log_file=log_path)

    try:
        gaps = tuple(int(g) for g in _parse_csv(args.gaps))
    except ValueError:
        logger.error("--gaps must be a comma-separated list of integers.")
        return 1
    if not gaps or any(g < 0 for g in gaps):
        logger.error("--gaps must contain at least one non-negative integer.")
        return 1

    if args.area == "all":
        selected = list(ALLOWED_STUDY_AREAS)
    else:
        try:
            assert_allowed_area(args.area)
        except FeatureMatrixError as exc:
            logger.error("%s", exc)
            return 1
        selected = [args.area]

    config = replace(
        DEFAULT_CONFIG,
        gaps_m=gaps,
        distinguishing_separation_threshold=float(args.distinguishing_threshold),
        moderate_separation_threshold=float(args.moderate_threshold),
        top_k_features=int(args.top_k),
    )

    out_dir = (
        Path(args.output_dir)
        if args.output_dir
        else resolve_phase8_6_output_dir(PROJECT_ROOT)
    )

    logger.info("Phase 8.6 clustering explainability for areas: %s", selected)
    logger.info(
        "Config: gaps=%s distinguishing>=%.2f moderate>=%.2f top_k=%d "
        "profiles=[dimension, indicator]",
        list(config.gaps_m),
        config.distinguishing_separation_threshold,
        config.moderate_separation_threshold,
        config.top_k_features,
    )

    result = run_phase8_6(
        areas=tuple(selected),
        root=PROJECT_ROOT,
        config=config,
        output_dir=out_dir,
    )

    for profile_result in result["results"]:
        reference = profile_result.reference
        stability = profile_result.stability_aware
        logger.info(
            "[%s][%s] clusters=%s algorithm=%s stability_confidence=%s",
            profile_result.area_id,
            profile_result.profile_label,
            reference.n_clusters,
            reference.algorithm,
            stability.get("confidence"),
        )
        if not stability.get("stability_evidence_present"):
            logger.warning(
                "[%s][%s] Phase 8.5 stability evidence absent; interpretations are "
                "reported as insufficient-evidence rather than claimed stable.",
                profile_result.area_id,
                profile_result.profile_label,
            )
        for reason in stability.get("confidence_reasons", []):
            logger.info(
                "[%s][%s] stability: %s",
                profile_result.area_id,
                profile_result.profile_label,
                reason,
            )
        summary = profile_result.interpretation_summaries
        for cluster in summary.get("clusters", []):
            top = cluster.get("distinguishing_features", [])
            top_feature = top[0]["feature"] if top else None
            logger.info(
                "[%s][%s] cluster=%s n=%s reliability=%s label=%r top_feature=%s",
                profile_result.area_id,
                profile_result.profile_label,
                cluster.get("cluster_label"),
                cluster.get("n_origins"),
                cluster.get("feature_reliability"),
                cluster.get("neutral_profile_label"),
                top_feature,
            )
        for limitation in profile_result.limitations:
            logger.warning(
                "[%s][%s] %s",
                profile_result.area_id,
                profile_result.profile_label,
                limitation,
            )

    logger.info("Wrote cross-area summary -> %s", display_path(result["cross_area_summary_path"]))
    logger.info("Wrote flat cluster summary CSV -> %s", display_path(result["cluster_summary_csv_path"]))
    logger.info("Wrote consolidated summary -> %s", display_path(result["summary_path"]))
    logger.info(
        "Phase 8.6 explainability completed. Cluster profiles are descriptive, "
        "not causal, and the Walkability Score is never a feature or target."
    )
    logger.info(STABILITY_CONFIDENCE_RULE)
    logger.info(GAP_INTERPRETATION_NOTE)
    for safeguard in EXPLAINABILITY_SAFEGUARDS:
        logger.info("Safeguard: %s", safeguard)
    for key in ("global", "heliopolis", "nasr_city", "obour_city"):
        for caveat in VALIDATION_CAVEATS[key]:
            logger.info("Caveat (%s): %s", key, caveat)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
