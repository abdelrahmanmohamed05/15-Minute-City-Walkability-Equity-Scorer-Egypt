"""Reproducible CLI runner for Phase 8.3: spatial validation design.

This runner is a **design/diagnostic** entry point. It does **not** train, fit or
evaluate a clustering model. For each active study area and for **each Phase 8.1
profile independently** (dimension-level and indicator-level) it:

- resolves the profile's **eligible origin cohort** from the Phase 8.1 feature
  metadata (read-only; never the full origin inventory);
- reprojects those coordinates to the project metric CRS (EPSG:32636);
- evaluates every candidate spatial block size / fold configuration;
- recommends one configuration per profile from the actual coordinates;
- optionally enforces a train/validation **spatial gap** (Phase 8.3.1,
  ``--spatial-gap-m``) by excluding — never moving — training origins within the
  gap of a held-out fold, reporting per-fold retained/excluded counts;
- writes self-describing fold-feasibility diagnostics to
  ``data/processed/ml/phase8_3/`` (each section names its profile and cohort);
- writes the feature-redundancy formula audit alongside those diagnostics.

No Phase 2–8.2 artifact is modified.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geospatial.clustering.feature_dependency import build_dependency_report
from geospatial.clustering.feature_matrix import (
    ALLOWED_STUDY_AREAS,
    FeatureMatrixError,
    assert_allowed_area,
)
from geospatial.clustering.spatial_validation import (
    DEFAULT_SPATIAL_CONFIG,
    PROFILE_DIMENSION,
    PROFILE_INDICATOR,
    PROFILE_LABELS,
    SPATIAL_GAP_CANDIDATES_M,
    build_profile_section,
    evaluate_block_size_candidates,
    load_origin_cohort_metric,
    load_origin_metadata,
    profile_cohort_comparison,
    recommend_fold_configuration,
    resolve_validation_output_dir,
    split_valid_coordinates,
    write_validation_diagnostics,
)
from geospatial.utils.logging import setup_geospatial_logging

#: The two Phase 8.1 profiles, kept independent; spatial column diagnostics are
#: produced once per profile from that profile's own eligible cohort.
PROFILES: tuple[str, ...] = (PROFILE_DIMENSION, PROFILE_INDICATOR)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate Phase 8.3 spatial block / fold designs over the Phase 8.1 "
            "origin coordinates and write design diagnostics (no model is trained)."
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
        help="Output directory (defaults to data/processed/ml/phase8_3).",
    )
    parser.add_argument(
        "--spatial-gap-m",
        type=float,
        default=DEFAULT_SPATIAL_CONFIG.spatial_gap_min_m,
        help=(
            "Minimum train/validation spatial gap in metres (Phase 8.3.1). "
            "0 (default) disables the gap and preserves the legacy diagnostics; "
            ">0 enforces it by EXCLUDING training origins within the gap of a "
            "held-out fold (no origin is ever moved or imputed). Documented "
            "candidate values: "
            + ", ".join(str(v) for v in SPATIAL_GAP_CANDIDATES_M)
            + ". No single value is authoritative — see the design doc."
        ),
    )
    parser.add_argument(
        "--min-retained-training-fraction",
        type=float,
        default=DEFAULT_SPATIAL_CONFIG.min_retained_training_fraction,
        help=(
            "Minimum fraction of candidate training origins that must survive the "
            "spatial-gap exclusion for a configuration to remain feasible "
            "(consulted only when --spatial-gap-m > 0). Guards against achieving "
            "separation by discarding an unreasonable share of origins."
        ),
    )
    return parser.parse_args()


def display_path(path: Path, root: Path = PROJECT_ROOT) -> str:
    """Return a log-friendly display string for a possibly-relative path.

    ``--output-dir`` may be given as a relative path, in which case the paths
    returned by ``write_validation_diagnostics`` are relative too; calling
    ``Path.relative_to`` with an absolute ``root`` then raises ``ValueError``.
    This helper resolves both sides and returns the project-relative form when
    the path lives under ``root``, otherwise the absolute path. It never raises
    for paths outside the project root. It only formats output for logging and
    never suppresses file-writing errors.
    """
    resolved = Path(path).resolve()
    try:
        return str(resolved.relative_to(Path(root).resolve()))
    except ValueError:
        return str(resolved)


def main() -> int:
    args = parse_args()
    log_path = PROJECT_ROOT / "data" / "reports" / "phase8" / "phase8_3_spatial_validation.log"
    logger = setup_geospatial_logging(name="geospatial.phase8.3", log_file=log_path)

    config = replace(
        DEFAULT_SPATIAL_CONFIG,
        spatial_gap_min_m=args.spatial_gap_m,
        min_retained_training_fraction=args.min_retained_training_fraction,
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

    out_dir = Path(args.output_dir) if args.output_dir else resolve_validation_output_dir(PROJECT_ROOT)
    out_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Phase 8.3 spatial validation design for areas: %s", selected)
    logger.info(
        "Spatial gap: %s m (min_retained_training_fraction=%.3f); candidate gaps %s",
        config.spatial_gap_min_m,
        config.min_retained_training_fraction,
        list(SPATIAL_GAP_CANDIDATES_M),
    )

    for area in selected:
        metadata = load_origin_metadata(area, PROJECT_ROOT)
        comparison = profile_cohort_comparison(metadata)
        logger.info(
            "[%s] cohort: eligible=%d dimension_included=%d indicator_included=%d "
            "identical_profile_ids=%s",
            area,
            comparison["eligible_origins"],
            comparison["dimension_level_included"],
            comparison["indicator_level_included"],
            comparison["profiles_have_identical_origin_ids"],
        )

        sections: dict[str, dict] = {}
        for profile in PROFILES:
            coords_metric, accounting = load_origin_cohort_metric(
                area, profile, PROJECT_ROOT, config
            )
            _, excluded = split_valid_coordinates(coords_metric)
            evaluation = evaluate_block_size_candidates(coords_metric, config)
            recommendation = recommend_fold_configuration(evaluation, config)
            sections[profile] = build_profile_section(
                profile=profile,
                cohort=accounting,
                excluded_missing_coordinates=int(len(excluded)),
                evaluation=evaluation,
                recommendation=recommendation,
                spatial_gap_min_m=config.spatial_gap_min_m,
                min_retained_training_fraction=config.min_retained_training_fraction,
            )

            blocks = evaluation["evaluations"]
            feasible = [b for b in blocks if b["max_feasible_folds"] is not None]
            recommended = recommendation["recommended"]
            logger.info(
                "[%s][%s] total=%d eligible=%d included=%d excluded=%d "
                "excluded_missing_coords=%d block_sizes_feasible=%d/%d",
                area,
                PROFILE_LABELS[profile],
                accounting["total_origins"],
                accounting["eligible_origins"],
                accounting["included_in_profile"],
                accounting["excluded_origins"],
                len(excluded),
                len(feasible),
                len(blocks),
            )
            if recommended is None:
                logger.warning(
                    "[%s][%s] no feasible fold configuration: %s",
                    area,
                    PROFILE_LABELS[profile],
                    recommendation["rationale"],
                )
            else:
                logger.info(
                    "[%s][%s] recommended block_size_m=%s n_folds=%s n_blocks=%s "
                    "gap_min_m=%s meets_gap=%s min_retained_fraction=%s",
                    area,
                    PROFILE_LABELS[profile],
                    recommended["block_size_m"],
                    recommended["n_folds"],
                    recommended["n_blocks"],
                    recommended.get("gap_min_m"),
                    recommended.get("meets_spatial_gap_min"),
                    recommended.get("min_retained_training_fraction"),
                )

        written = write_validation_diagnostics(
            area_id=area,
            profile_sections=sections,
            cohort_comparison=comparison,
            spatial_gap_min_m=config.spatial_gap_min_m,
            min_retained_training_fraction=config.min_retained_training_fraction,
            out_dir=out_dir,
        )
        logger.info("[%s] wrote diagnostics -> %s", area, display_path(written["diagnostics"]))

    dependency_path = out_dir / "phase8_3_feature_dependency_report.json"
    dependency_path.write_text(
        json.dumps(build_dependency_report(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    logger.info("Wrote feature dependency audit -> %s", display_path(dependency_path))

    logger.info("Phase 8.3 spatial validation design completed. No model was trained.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
