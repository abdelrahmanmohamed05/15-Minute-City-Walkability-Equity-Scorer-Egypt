"""Reproducible CLI runner for Phase 5: Spatial Equity Analysis."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geospatial.config.loader import load_equity_config, load_osm_tags, load_study_areas
from geospatial.equity.equity_analysis import (
    generate_phase5_cross_area_reports,
    run_equity_for_area,
)
from geospatial.utils.logging import setup_geospatial_logging


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Phase 5 population validation, allocation, and spatial equity analysis."
    )
    parser.add_argument(
        "--area",
        default="all",
        help="Study area ID (nasr_city, heliopolis, obour_city) or 'all'.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    log_path = PROJECT_ROOT / "data" / "reports" / "phase5" / "phase5_pipeline.log"
    logger = setup_geospatial_logging(name="geospatial.phase5", log_file=log_path)

    _, study_areas = load_study_areas()
    eq_cfg = load_equity_config()
    tag_cfg = load_osm_tags()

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
        logger.info("=== Phase 5 Equity Analysis: %s ===", area.id)
        summaries.append(run_equity_for_area(area, eq_cfg, tag_cfg, root=PROJECT_ROOT))

    if len(summaries) > 1:
        generate_phase5_cross_area_reports(summaries, root=PROJECT_ROOT)

    logger.info("Phase 5 pipeline completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
