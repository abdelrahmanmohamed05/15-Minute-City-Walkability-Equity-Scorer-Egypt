"""Reproducible CLI runner for Phase 2: Geospatial Data Collection & Exploration."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geospatial.config.loader import load_osm_tags, load_study_areas
from geospatial.data_collection.boundaries import verify_and_process_boundary
from geospatial.data_collection.osm_collector import collect_study_area_osm
from geospatial.utils.logging import setup_geospatial_logging
from geospatial.visualization.eda import generate_area_eda, generate_cross_area_comparison


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Phase 2 geospatial data collection, validation, and EDA pipeline."
    )
    parser.add_argument(
        "--step",
        choices=["boundaries", "osm", "eda", "all"],
        default="all",
        help="Pipeline stage to run (default: all).",
    )
    parser.add_argument(
        "--area",
        default="all",
        help="Study area ID (e.g. nasr_city, heliopolis, obour_city) or 'all'.",
    )
    parser.add_argument(
        "--skip-osm-boundary-check",
        action="store_true",
        help="Skip Nominatim OSM administrative boundary cross-check.",
    )
    parser.add_argument(
        "--rebuild-roads-from-cache",
        action="store_true",
        help="Rebuild processed road networks from cached Overpass responses with updated OSMnx tag settings.",
    )
    parser.add_argument(
        "--reprocess-pois-from-raw",
        action="store_true",
        help="Reprocess POIs from preserved raw GeoPackages without re-downloading.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    log_path = PROJECT_ROOT / "data" / "reports" / "logs" / "data_preparation.log"
    logger = setup_geospatial_logging(log_file=log_path)

    _, study_areas = load_study_areas()
    tag_cfg = load_osm_tags()

    if args.area == "all":
        selected_areas = [
            a for a in study_areas.values() if a.collection_status != "pending_boundary"
        ]
        pending_areas = [
            a.id for a in study_areas.values() if a.collection_status == "pending_boundary"
        ]
        if pending_areas:
            logger.info("Skipping areas with pending_boundary status: %s", pending_areas)
    else:
        if args.area not in study_areas:
            logger.error("Unknown study area '%s'. Available: %s", args.area, list(study_areas.keys()))
            return 1
        if study_areas[args.area].collection_status == "pending_boundary":
            logger.error("Study area '%s' has collection_status='pending_boundary'; cannot run pipeline until boundary is verified.", args.area)
            return 1
        selected_areas = [study_areas[args.area]]

    if args.step in {"boundaries", "all"}:
        logger.info("=== STEP 1: Administrative Boundary Verification ===")
        for area in selected_areas:
            res = verify_and_process_boundary(
                area,
                root=PROJECT_ROOT,
                check_osm=not args.skip_osm_boundary_check,
            )
            logger.info("Boundary summary [%s]: %.2f km2 | notes=%s", area.id, res.area_sqkm, res.notes)

    if args.step in {"osm", "all"}:
        logger.info("=== STEP 2: OSM Network & POI Collection ===")
        for area in selected_areas:
            meta = collect_study_area_osm(
                area,
                tag_cfg,
                root=PROJECT_ROOT,
                rebuild_roads_from_cache=args.rebuild_roads_from_cache,
                reprocess_pois_from_raw=args.reprocess_pois_from_raw,
            )
            logger.info("OSM summary [%s]: %s", area.id, json.dumps(meta))

    if args.step in {"eda", "all"}:
        logger.info("=== STEP 3: Exploratory Data Analysis & Cross-Area Comparison ===")
        all_stats = []
        for area in selected_areas:
            stats = generate_area_eda(area, root=PROJECT_ROOT)
            all_stats.append(stats)
        if len(all_stats) > 1:
            comp_path = generate_cross_area_comparison(all_stats, root=PROJECT_ROOT)
            logger.info("Comparison report generated: %s", comp_path)

    logger.info("Phase 2 pipeline completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
