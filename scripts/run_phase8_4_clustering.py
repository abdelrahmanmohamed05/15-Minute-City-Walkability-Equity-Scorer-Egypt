"""Reproducible CLI runner for Phase 8.4: exploratory unsupervised clustering.

This runner is an **exploratory** entry point. For every active study area and for
each Phase 8.1 profile **independently** (dimension-level and indicator-level) it:

- loads the read-only Phase 8.1 profile matrix for that area
  (``data/processed/ml/{area}_{profile}_features.csv``);
- validates / gates the feature columns (never imputing, never silently removing;
  unprocessable origins are excluded with an explicit reason);
- fits the documented scaler per (area, profile) — StandardScaler by default;
- evaluates candidate K-Means / Agglomerative configurations (k = 2..6) and,
  only when explicitly enabled, DBSCAN;
- recommends one configuration using the documented parsimony rule (never
  "highest metric wins") while writing the full candidate metric table;
- writes self-describing cluster assignments / metrics / metadata to
  ``data/processed/ml/phase8_4/{area}/{profile_label}/``.

Nothing is trained against ``walkability_score``; the two profiles are never
merged and no study areas are combined. No Phase 2–8.3 artifact is modified, and
no model is validated here (spatial validation is Phase 8.5).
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
    ALGORITHM_DBSCAN,
    BASELINE_VARIANT,
    DEFAULT_CONFIG,
    DEFAULT_K_VALUES,
    DEFAULT_RANDOM_SEED,
    DEPENDENCY_SENSITIVITY_VARIANTS,
    EXPLORATORY_CAVEATS,
    SCALER_STANDARD,
    SUPPORTED_ALGORITHMS,
    SUPPORTED_SCALERS,
    available_scalers,
    resolve_clustering_output_dir,
    run_phase8_4,
)
from geospatial.utils.logging import setup_geospatial_logging


def display_path(path: Path, root: Path = PROJECT_ROOT) -> str:
    """Return a log-friendly display string for a possibly-relative path.

    ``--output-dir`` may be relative, in which case generated paths are relative
    too; ``Path.relative_to`` with an absolute root would then raise. This helper
    resolves both sides and never raises for paths outside the project root. It
    only formats output for logging and never suppresses genuine write errors.
    """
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
            "Run Phase 8.4 exploratory unsupervised clustering over the Phase 8.1 "
            "feature matrices (dimension and indicator profiles, per study area). "
            "Exploratory only — no validated classification is produced."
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
        help="Output directory (defaults to data/processed/ml/phase8_4).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_RANDOM_SEED,
        help="Random seed for reproducible initialisation (default: 42).",
    )
    parser.add_argument(
        "--scaler",
        choices=list(SUPPORTED_SCALERS),
        default=SCALER_STANDARD,
        help=(
            "Documented scaling strategy: 'standard' (z-score, default) or "
            "'robust'. Scaling is fit separately per study area and profile."
        ),
    )
    parser.add_argument(
        "--algorithms",
        default="kmeans,agglomerative",
        help=(
            "Comma-separated candidate algorithms from "
            + ", ".join(SUPPORTED_ALGORITHMS)
            + " (default: kmeans,agglomerative)."
        ),
    )
    parser.add_argument(
        "--include-dbscan",
        action="store_true",
        help=(
            "Additionally evaluate DBSCAN. Off by default: its eps/min_samples "
            "cannot be configured for these datasets without arbitrary "
            "assumptions."
        ),
    )
    parser.add_argument(
        "--k-values",
        default=",".join(str(k) for k in DEFAULT_K_VALUES),
        help="Comma-separated candidate cluster counts (default: 2,3,4,5,6).",
    )
    parser.add_argument(
        "--sensitivity-variants",
        default="",
        help=(
            "Comma-separated dependency-aware sensitivity variants to run "
            "*in addition to* the preserved baseline (default: none). Known "
            "variants: "
            + ", ".join(name for name in DEPENDENCY_SENSITIVITY_VARIANTS if name != BASELINE_VARIANT)
            + ". Variants are written to a separate variants/ directory."
        ),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    log_path = PROJECT_ROOT / "data" / "reports" / "phase8" / "phase8_4_clustering.log"
    logger = setup_geospatial_logging(name="geospatial.phase8.4", log_file=log_path)

    algorithms = _parse_csv(args.algorithms)
    if args.include_dbscan and ALGORITHM_DBSCAN not in algorithms:
        algorithms = [*algorithms, ALGORITHM_DBSCAN]
    unknown = [a for a in algorithms if a not in SUPPORTED_ALGORITHMS]
    if unknown:
        logger.error("Unknown algorithm(s): %s", unknown)
        return 1
    try:
        k_values = tuple(int(k) for k in _parse_csv(args.k_values))
    except ValueError:
        logger.error("--k-values must be a comma-separated list of integers.")
        return 1
    if not k_values:
        logger.error("--k-values must contain at least one integer.")
        return 1

    variants = [v for v in _parse_csv(args.sensitivity_variants)]
    unknown_variants = [
        v for v in variants if v not in DEPENDENCY_SENSITIVITY_VARIANTS or v == BASELINE_VARIANT
    ]
    if unknown_variants:
        logger.error("Unknown sensitivity variant(s): %s", unknown_variants)
        return 1

    config = replace(
        DEFAULT_CONFIG,
        random_seed=args.seed,
        k_values=k_values,
        algorithms=tuple(algorithms),
        scaler=args.scaler,
        sensitivity_variants=tuple(variants),
    )

    if args.area == "all":
        selected = list(ALLOWED_STUDY_AREAS)
    else:
        try:
            assert_allowed_area(args.area)
        except FeatureMatrixError as exc:
            logger.error("%s", exc)
            return 1
        selected = [args.area]

    out_dir = (
        Path(args.output_dir) if args.output_dir else resolve_clustering_output_dir(PROJECT_ROOT)
    )

    logger.info("Phase 8.4 exploratory clustering for areas: %s", selected)
    logger.info(
        "Config: seed=%d scaler=%s algorithms=%s k=%s variants=%s",
        config.random_seed,
        config.scaler,
        list(config.algorithms),
        list(config.k_values),
        [BASELINE_VARIANT, *config.sensitivity_variants],
    )
    available = available_scalers()
    logger.info("Available documented scalers: %s", list(available))

    result = run_phase8_4(
        areas=tuple(selected),
        root=PROJECT_ROOT,
        config=config,
        output_dir=out_dir,
    )

    for profile_result in result["results"]:
        recommended = profile_result.recommended
        if recommended is None:
            logger.warning(
                "[%s][%s][%s] no feasible configuration; wrote assignments with all "
                "origins marked as unclustered (label %s).",
                profile_result.area_id,
                profile_result.profile_label,
                profile_result.variant,
                profile_result.assignment["cluster_label"].iloc[0]
                if len(profile_result.assignment)
                else "-1",
            )
        else:
            logger.info(
                "[%s][%s][%s] n_clustered=%d n_excluded=%d recommended=%s k=%s "
                "silhouette=%s feasible=%d/%d",
                profile_result.area_id,
                profile_result.profile_label,
                profile_result.variant,
                int((profile_result.assignment["cluster_label"] != -1).sum()),
                profile_result.preprocessing.n_excluded,
                recommended["algorithm"],
                recommended["n_clusters"],
                recommended["silhouette"],
                int(sum(1 for c in profile_result.candidates if c.get("feasible"))),
                len(profile_result.candidates),
            )

    logger.info("Wrote cross-area summary -> %s", display_path(result["summary_path"]))
    logger.info(
        "Phase 8.4 exploratory clustering completed. "
        "These are EXPLORATORY results, not validated classifications."
    )
    for key in ("global", "heliopolis", "nasr_city", "obour_city"):
        logger.info("Caveat (%s): %s", key, EXPLORATORY_CAVEATS[key])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
