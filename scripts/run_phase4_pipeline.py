"""Reproducible CLI runner for Phase 4: Walkability Scoring."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geospatial.config.loader import load_study_areas, load_walkability_config
from geospatial.scoring.pipeline import (
    generate_cross_area_walkability_summary,
    score_study_area,
)
from geospatial.utils.logging import setup_geospatial_logging


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Phase 4 walkability scoring, data quality, and sensitivity analysis."
    )
    parser.add_argument(
        "--area",
        default="all",
        help="Study area ID (nasr_city, heliopolis, obour_city) or 'all'.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    log_path = PROJECT_ROOT / "data" / "reports" / "phase4" / "phase4_pipeline.log"
    logger = setup_geospatial_logging(name="geospatial.phase4", log_file=log_path)

    _, study_areas = load_study_areas()
    walk_cfg = load_walkability_config()

    if args.area == "all":
        selected_areas = [
            a for a in study_areas.values() if a.collection_status != "pending_boundary"
        ]
        pending = [a.id for a in study_areas.values() if a.collection_status == "pending_boundary"]
        if pending:
            logger.info("Skipping pending_boundary study areas: %s", pending)
    else:
        if args.area not in study_areas:
            logger.error("Unknown study area '%s'. Available: %s", args.area, list(study_areas.keys()))
            return 1
        if study_areas[args.area].collection_status == "pending_boundary":
            logger.error("Study area '%s' has collection_status='pending_boundary'.", args.area)
            return 1
        selected_areas = [study_areas[args.area]]

    summaries = []
    for area in selected_areas:
        logger.info("=== Phase 4 Scoring: %s ===", area.id)
        summaries.append(score_study_area(area, walk_cfg, root=PROJECT_ROOT))

    if len(summaries) > 1:
        generate_cross_area_walkability_summary(summaries, root=PROJECT_ROOT)

    logger.info("Phase 4 pipeline completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
