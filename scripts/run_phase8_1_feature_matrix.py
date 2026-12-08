"""Reproducible CLI runner for Phase 8.1: ML feature matrix construction."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geospatial.clustering.feature_matrix import (
    ALLOWED_STUDY_AREAS,
    FeatureMatrixError,
    assert_allowed_area,
    build_area_from_disk,
    write_area_outputs,
    write_cross_area_summary,
)
from geospatial.config.loader import load_study_areas
from geospatial.utils.logging import setup_geospatial_logging


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Build validated Phase 8.1 ML feature matrices (dimension-level and "
            "indicator-level) for all verified study areas."
        )
    )
    parser.add_argument(
        "--area",
        default="all",
        help="Study area ID (nasr_city, heliopolis, obour_city) or 'all'.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(PROJECT_ROOT / "data" / "processed" / "ml"),
        help="Output directory for the ML feature artifacts.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    log_path = PROJECT_ROOT / "data" / "reports" / "phase8" / "phase8_1_feature_matrix.log"
    logger = setup_geospatial_logging(name="geospatial.phase8.1", log_file=log_path)

    _, study_areas = load_study_areas()
    out_dir = Path(args.output_dir)

    if args.area == "all":
        selected_areas = [study_areas[a] for a in ALLOWED_STUDY_AREAS if a in study_areas]
        skipped = [a for a in study_areas if a not in ALLOWED_STUDY_AREAS]
        if skipped:
            logger.info("Skipping study areas outside the Phase 8.1 allowlist: %s", skipped)
    else:
        try:
            assert_allowed_area(args.area)
        except FeatureMatrixError as exc:
            logger.error("%s", exc)
            return 1
        selected_areas = [study_areas[args.area]]

    results = []
    for area in selected_areas:
        logger.info("=== Phase 8.1 Feature Matrix: %s ===", area.id)
        result = build_area_from_disk(area.id, root=PROJECT_ROOT)
        paths = write_area_outputs(result, out_dir)
        oc = result.quality["origin_counts"]
        logger.info(
            "[%s] eligible=%d excluded=%d dimension_rows=%d indicator_rows=%d",
            area.id,
            oc["eligible_origins"],
            oc["excluded_origins"],
            oc["dimension_feature_rows"],
            oc["indicator_feature_rows"],
        )
        for key, path in paths.items():
            logger.info("[%s] wrote %s -> %s", area.id, key, path.relative_to(PROJECT_ROOT))
        results.append(result)

    if results:
        json_path, md_path = write_cross_area_summary(results, out_dir)
        logger.info("Wrote cross-area summary: %s", json_path.relative_to(PROJECT_ROOT))
        logger.info("Wrote cross-area summary: %s", md_path.relative_to(PROJECT_ROOT))

    logger.info("Phase 8.1 feature-matrix pipeline completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
