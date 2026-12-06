"""Data Quality & Confidence assessment for Phase 4 Walkability Scoring."""

from __future__ import annotations

from typing import Any

import pandas as pd


def build_area_data_quality(
    area_id: str,
    scores_df: pd.DataFrame,
    snap_summary: dict[str, Any],
    acc_summary: dict[str, Any],
    iso_summary: dict[str, Any],
    infra_diag: dict[str, Any],
) -> dict[str, Any]:
    """Build a separate Data Quality & Confidence report for a study area."""
    by_cat = snap_summary.get("by_category", {})
    total_cats = 5
    cats_with_pois = sum(1 for st in by_cat.values() if st.get("total", 0) > 0)
    total_pois = int(snap_summary.get("total_pois", 0))
    snapped_pois = int(snap_summary.get("snapped_pois", 0))
    unsnapped_pois = int(snap_summary.get("unsnapped_pois", 0))

    total_origins = int(len(scores_df))
    complete_origins = int((scores_df["score_completeness"] == "complete").sum()) if total_origins else 0
    valid_origins = int(acc_summary.get("valid_origins", complete_origins))

    warnings: list[str] = []
    if total_pois < 50 or cats_with_pois < total_cats:
        warnings.append(
            f"Low OSM POI coverage in '{area_id}': {total_pois} mapped POIs across {cats_with_pois}/{total_cats} categories. "
            "Accessibility and Service Diversity scores may under-represent real-world facilities."
        )
    if infra_diag.get("sidewalk_observed_pct", 0.0) < infra_diag.get("min_coverage_threshold_pct", 50.0):
        warnings.append(
            f"Pedestrian infrastructure excluded from composite score: sidewalk observed on {infra_diag.get('sidewalk_observed_pct', 0.0)}% "
            f"and surface on {infra_diag.get('surface_observed_pct', 0.0)}% of physical edges."
        )
    if iso_summary.get("was_sampled"):
        warnings.append(
            f"Phase 3 isochrone polygons for '{area_id}' are based on a deterministic spatial sample of "
            f"{iso_summary.get('origins_processed')} of {iso_summary.get('total_valid_origins')} valid origins."
        )
    if unsnapped_pois > 0:
        warnings.append(f"{unsnapped_pois} POIs could not be snapped within max distance and were excluded from routing.")

    confidence_level = "Moderate"
    if total_pois < 50 or cats_with_pois < 4:
        confidence_level = "Low (Sparse OSM POIs)"
    elif cats_with_pois == total_cats and (100.0 * snapped_pois / max(total_pois, 1)) >= 95.0:
        confidence_level = "Moderate-High (Subject to OSM sidewalk/attribute gaps)"

    return {
        "study_area_id": area_id,
        "confidence_level": confidence_level,
        "poi_category_coverage": f"{cats_with_pois}/{total_cats}",
        "total_mapped_pois": total_pois,
        "snapped_pois": snapped_pois,
        "snapped_pois_pct": round(100.0 * snapped_pois / total_pois, 2) if total_pois else 0.0,
        "unsnapped_pois": unsnapped_pois,
        "total_origins": total_origins,
        "valid_network_origins": valid_origins,
        "complete_score_origins": complete_origins,
        "score_completeness_pct": round(100.0 * complete_origins / total_origins, 2) if total_origins else 0.0,
        "sidewalk_observed_pct": infra_diag.get("sidewalk_observed_pct", 0.0),
        "surface_observed_pct": infra_diag.get("surface_observed_pct", 0.0),
        "phase3_isochrone_sampled": bool(iso_summary.get("was_sampled", False)),
        "warnings": warnings,
    }
