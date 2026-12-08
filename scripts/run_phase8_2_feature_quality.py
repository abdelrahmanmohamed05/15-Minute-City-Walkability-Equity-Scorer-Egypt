"""Reproducible CLI runner for Phase 8.2: feature quality analysis."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from geospatial.clustering.feature_quality import (
    ACTIVE_STUDY_AREAS,
    DEFAULT_CONFIG,
    FeatureQualityError,
    assert_allowed_area,
    resolve_output_dir,
    resolve_report_path,
    run_phase8_2,
)
from geospatial.utils.logging import setup_geospatial_logging


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the descriptive Phase 8.2 feature-quality analysis "
            "(distribution, variability, outliers, correlation, cross-area) "
            "over the Phase 8.1 feature matrices."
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
        help="Output directory (defaults to data/processed/ml/phase8_2).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    log_path = PROJECT_ROOT / "data" / "reports" / "phase8" / "phase8_2_feature_quality.log"
    logger = setup_geospatial_logging(name="geospatial.phase8.2", log_file=log_path)

    if args.area == "all":
        selected = list(ACTIVE_STUDY_AREAS)
    else:
        try:
            assert_allowed_area(args.area)
        except FeatureQualityError as exc:
            logger.error("%s", exc)
            return 1
        selected = [args.area]

    out_dir = Path(args.output_dir) if args.output_dir else resolve_output_dir(PROJECT_ROOT)
    report_path = resolve_report_path(PROJECT_ROOT)

    logger.info("Phase 8.2 feature quality analysis for areas: %s", selected)
    result = run_phase8_2(
        areas=tuple(selected),
        root=PROJECT_ROOT,
        config=DEFAULT_CONFIG,
        output_dir=out_dir,
        report_path=report_path,
    )

    summary = result["summary"]
    for area in result["area_results"]:
        for pq in area.profiles.values():
            flagged = [f for f, v in pq.variability.items() if v["flags"]]
            logger.info(
                "[%s/%s] n=%d features=%d flagged_variability=%d high_corr_pairs=%d",
                area.area_id,
                pq.profile_label,
                pq.n_rows,
                len(pq.features),
                len(flagged),
                len(pq.correlation.get("high_correlation_pairs", [])),
            )

    produced = [n for n in result["figure_notes"] if n["produced"]]
    skipped = [n for n in result["figure_notes"] if not n["produced"]]
    logger.info("Figures produced=%d skipped=%d", len(produced), len(skipped))
    for note in skipped:
        logger.warning("Figure not produced: %s (%s)", note["figure"], note["reason"])

    logger.info("Wrote JSON summary -> %s", result["summary_path"].relative_to(PROJECT_ROOT))
    logger.info("Wrote Markdown report -> %s", result["report_path"].relative_to(PROJECT_ROOT))
    _ = summary
    logger.info("Phase 8.2 feature-quality pipeline completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
