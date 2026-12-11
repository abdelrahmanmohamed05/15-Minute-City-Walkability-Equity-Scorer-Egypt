"""Reproducible CLI runner for Phase 8.5: spatial-fold validation & profiling.

This runner is a **validation/profiling** entry point. For every active study area
and for each Phase 8.1 profile **independently** (dimension-level and
indicator-level) it:

- loads the read-only Phase 8.4 baseline clustering for that (area, profile)
  (``data/processed/ml/clusters/{area}/{profile_label}/``) as a *descriptive
  reference*;
- reconstructs the Phase 8.3.1 **whole-block** spatial folds (verbatim block size
  and fold count) for each configured gap and reconciles the reconstructed counts
  against the recorded diagnostics;
- refits the documented scaler on the **retained training origins only** and
  assigns the held-out validation origins with the documented procedure
  (K-Means native ``predict``; Agglomerative nearest training-cluster centroid;
  unsupported methods reported as unsupported);
- reports label-invariant stability metrics (ARI / NMI / best-permutation
  agreement / feasible folds / unassigned / retention);
- writes descriptive cluster profiles (raw values), cluster sizes and geographic
  summaries (EPSG:32636) to ``data/processed/ml/validation/{area}/{profile_label}/``.

Nothing is trained against ``walkability_score``; the two profiles are never
merged and no study areas are combined. Every Phase 2–8.4 artifact is read only.
The spatial gap is a **sensitivity configuration only** — it is not an estimated
autocorrelation range and does not prove independence of observations.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geospatial.clustering.feature_matrix import (
    ALLOWED_STUDY_AREAS,
    FeatureMatrixError,
    assert_allowed_area,
)
from geospatial.clustering.unsupervised_clustering import (
    DEFAULT_CONFIG,
    DEFAULT_RANDOM_SEED,
)
from geospatial.clustering.clustering_validation import (
    DEFAULT_VALIDATION_CONFIG,
    GAP_INTERPRETATION_NOTE,
    VALIDATION_CAVEATS,
    resolve_phase8_5_output_dir,
    run_phase8_5,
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
            "Run Phase 8.5 spatial-fold validation and descriptive profiling of "
            "the Phase 8.4 exploratory clusters (dimension and indicator profiles, "
            "per study area). Validation only — no supervised model is trained."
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
        help="Output directory (defaults to data/processed/ml/validation).",
    )
    parser.add_argument(
        "--phase8-4-dir",
        default=None,
        help=(
            "Override the Phase 8.4 output directory to read as the reference "
            "(defaults to data/processed/ml/clusters)."
        ),
    )
    parser.add_argument(
        "--gaps",
        default=",".join(str(g) for g in DEFAULT_VALIDATION_CONFIG.gaps_m),
        help=(
            "Comma-separated spatial gaps (metres) to validate. A Phase 8.3.1 "
            "diagnostics directory must exist for each (default: 0,500)."
        ),
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_RANDOM_SEED,
        help="Random seed mirrored for fold-level refits (default: 42).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    log_path = PROJECT_ROOT / "data" / "reports" / "ml" / "clustering_validation.log"
    logger = setup_geospatial_logging(name="geospatial.phase8.5", log_file=log_path)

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
        DEFAULT_VALIDATION_CONFIG,
        gaps_m=gaps,
        clustering=replace(DEFAULT_CONFIG, random_seed=args.seed),
    )

    out_dir = (
        Path(args.output_dir)
        if args.output_dir
        else resolve_phase8_5_output_dir(PROJECT_ROOT)
    )
    phase8_4_dir = Path(args.phase8_4_dir) if args.phase8_4_dir else None

    logger.info("Phase 8.5 spatial-fold validation for areas: %s", selected)
    logger.info(
        "Config: gaps=%s seed=%d profiles=[dimension, indicator]",
        list(config.gaps_m),
        config.clustering.random_seed,
    )

    result = run_phase8_5(
        areas=tuple(selected),
        root=PROJECT_ROOT,
        config=config,
        output_dir=out_dir,
        phase8_4_dir=phase8_4_dir,
    )

    for profile_result in result["results"]:
        reference = profile_result.reference
        for gap_m, summary in profile_result.gap_summaries.items():
            if summary is None:
                logger.warning(
                    "[%s][%s] gap=%dm no feasible Phase 8.3.1 fold configuration; "
                    "limitation reported.",
                    profile_result.area_id,
                    profile_result.profile_label,
                    gap_m,
                )
                continue
            logger.info(
                "[%s][%s] gap=%dm algorithm=%s k=%s folds=%d feasible=%d "
                "mean_val_ari=%s mean_consistency=%s unassigned=%d",
                profile_result.area_id,
                profile_result.profile_label,
                gap_m,
                reference.algorithm,
                reference.n_clusters,
                summary.n_folds_total,
                summary.n_folds_feasible,
                summary.mean_val_ari,
                summary.mean_consistency,
                summary.n_unassigned_validation_origins,
            )
        for limitation in profile_result.limitations:
            logger.warning("[%s][%s] %s", profile_result.area_id, profile_result.profile_label, limitation)

    logger.info("Wrote cross-area summary -> %s", display_path(result["summary_path"]))
    logger.info("Wrote sensitivity comparison -> %s", display_path(result["sensitivity_path"]))
    logger.info(
        "Phase 8.5 validation completed. Stability under spatial folds describes "
        "internal agreement only; it is not scientific validity."
    )
    logger.info(GAP_INTERPRETATION_NOTE)
    for key in ("global", "heliopolis", "nasr_city", "obour_city"):
        for caveat in VALIDATION_CAVEATS[key]:
            logger.info("Caveat (%s): %s", key, caveat)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
