"""Reproducible CLI runner for Phase 3: Pedestrian Network & Accessibility Analysis."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geospatial.accessibility.accessibility_metrics import run_accessibility_for_area
from geospatial.accessibility.origin_generation import run_origin_generation_for_area
from geospatial.accessibility.poi_snapping import run_poi_snapping_for_area
from geospatial.config.loader import load_accessibility_config, load_osm_tags, load_study_areas
from geospatial.isochrones.isochrones import generate_isochrones_for_area
from geospatial.network_analysis.network_preparation import prepare_study_area_pedestrian_network
from geospatial.network_analysis.network_validator import validate_pedestrian_network
from geospatial.utils.logging import setup_geospatial_logging
from geospatial.visualization.accessibility_reports import generate_phase3_area_report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Phase 3 pedestrian network preparation and accessibility analysis."
    )
    parser.add_argument(
        "--step",
        choices=[
            "validate_network",
            "prepare_network",
            "snap_pois",
            "generate_origins",
            "accessibility",
            "isochrones",
            "report",
            "all",
        ],
        default="all",
        help="Phase 3 pipeline stage to execute (default: all).",
    )
    parser.add_argument(
        "--area",
        default="all",
        help="Study area ID (nasr_city, heliopolis, obour_city) or 'all'.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    log_path = PROJECT_ROOT / "data" / "reports" / "accessibility" / "pipeline.log"
    logger = setup_geospatial_logging(name="geospatial.phase3", log_file=log_path)

    _, study_areas = load_study_areas()
    tag_cfg = load_osm_tags()
    acc_cfg = load_accessibility_config()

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

    for area in selected_areas:
        logger.info("=== Phase 3 Processing: %s (step=%s) ===", area.id, args.step)
        if args.step == "validate_network":
            validate_pedestrian_network(area, acc_cfg, root=PROJECT_ROOT)
        if args.step in {"prepare_network", "all"}:
            prepare_study_area_pedestrian_network(area, acc_cfg, root=PROJECT_ROOT)
        if args.step in {"snap_pois", "all"}:
            run_poi_snapping_for_area(area, acc_cfg, root=PROJECT_ROOT)
        if args.step in {"generate_origins", "all"}:
            run_origin_generation_for_area(area, acc_cfg, root=PROJECT_ROOT)
        if args.step in {"accessibility", "all"}:
            run_accessibility_for_area(area, acc_cfg, tag_cfg, root=PROJECT_ROOT)
        if args.step in {"isochrones", "all"}:
            generate_isochrones_for_area(area, acc_cfg, root=PROJECT_ROOT)
        if args.step in {"report", "all"}:
            generate_phase3_area_report(area, root=PROJECT_ROOT)

    logger.info("Phase 3 pipeline completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
