"""Phase 3 accessibility & isochrone reporting."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from geospatial.config.loader import StudyAreaConfig, get_project_root

logger = logging.getLogger(__name__)


def generate_phase3_area_report(
    area: StudyAreaConfig,
    root: Path | None = None,
) -> Path:
    """Combine network, POI snapping, accessibility, and isochrone summaries into a Phase 3 report."""
    base = root or get_project_root()
    rep_dir = base / "data" / "reports" / "accessibility"
    rep_dir.mkdir(parents=True, exist_ok=True)

    net_val_path = rep_dir / f"{area.id}_network_validation.json"
    snap_path = rep_dir / f"{area.id}_snapping_report.json"
    acc_path = base / "data" / "processed" / "accessibility" / f"{area.id}_accessibility_summary.json"
    iso_path = base / "data" / "processed" / "isochrones" / f"{area.id}_isochrone_summary.json"

    net_val = json.loads(net_val_path.read_text(encoding="utf-8")) if net_val_path.exists() else {}
    snap = json.loads(snap_path.read_text(encoding="utf-8")) if snap_path.exists() else {}
    acc = json.loads(acc_path.read_text(encoding="utf-8")) if acc_path.exists() else {}
    iso = json.loads(iso_path.read_text(encoding="utf-8")) if iso_path.exists() else {}

    conn = net_val.get("connectivity", {})
    lines = [
        f"# Phase 3 Accessibility & Isochrone Report: {area.name} (`{area.id}`)",
        "",
        f"- **Governorate**: {area.governorate}",
        f"- **Admin Definition**: {area.admin_definition}",
        "",
        "## 1. Pedestrian Network Summary",
        f"- **Nodes**: {net_val.get('total_nodes', 'N/A'):,}",
        f"- **Input Directed Edges**: {net_val.get('total_directed_edges', 'N/A'):,}",
        f"- **Eligible Pedestrian Edges**: {net_val.get('included_pedestrian_edges', 'N/A'):,}",
        f"- **Excluded Edges**: {net_val.get('excluded_edges', 'N/A'):,}",
        f"- **Uncertain / Conditional Edges (Preserved)**: {net_val.get('uncertain_edges', 'N/A'):,}",
        f"- **Weakly Connected Components**: {conn.get('weakly_connected_components', 'N/A')} (largest: {conn.get('largest_wcc_pct', 'N/A')}%)",
        f"- **Isolated Nodes**: {conn.get('isolated_nodes', 'N/A')}",
        "",
        "## 2. POI Snapping Summary",
        f"- **Total POIs**: {snap.get('total_pois', 'N/A'):,}",
        f"- **Successfully Snapped**: {snap.get('snapped_pois', 'N/A'):,}",
        f"- **Unsnapped (Retained)**: {snap.get('unsnapped_pois', 'N/A'):,}",
        f"- **Suspicious Snaps**: {snap.get('suspicious_snaps', 'N/A'):,}",
        f"- **Snap Distance (mean / median / max m)**: {snap.get('mean_snap_distance_m')} / {snap.get('median_snap_distance_m')} / {snap.get('max_snap_distance_m')}",
        "",
        "## 3. Network Accessibility Summary",
        f"- **Walking Speed Assumption**: {acc.get('walking_speed_kmh', 'N/A')} km/h (modeling assumption)",
        f"- **Valid Origins**: {acc.get('valid_origins', 'N/A'):,} / {acc.get('total_origins', 'N/A'):,}",
        f"- **Origins with Zero Reachable Services (15m)**: {acc.get('origins_with_no_reachable_services', 'N/A'):,}",
        f"- **Average Reachable POIs (5 / 10 / 15 min)**: {acc.get('avg_reachable_pois', {})}",
        "",
        "| Category | Origins with >=1 Access (15m) | Median Nearest Time (min) | Mean Reachable (15m) |",
        "| --- | ---: | ---: | ---: |",
    ]
    for cat, st in acc.get("by_category", {}).items():
        lines.append(
            f"| {cat} | {st.get('pct_origins_with_access', 0.0)}% | "
            f"{st.get('median_nearest_time_min')} | {st.get('mean_reachable_15m')} |"
        )

    if "sensitivity_excluding_duplicate_candidates" in acc:
        sens = acc["sensitivity_excluding_duplicate_candidates"]
        lines.extend(
            [
                "",
                f"- **Sensitivity (excluding {sens.get('pois_excluded_as_candidates')} `duplicate_candidate` POIs)**: "
                f"avg reachable (5/10/15m) = {sens.get('avg_reachable_pois')}",
            ]
        )

    lines.extend(
        [
            "",
            "## 4. Isochrone Summary",
            f"- **Method**: `{iso.get('method', 'N/A')}` (edge buffer: {iso.get('edge_buffer_m', 'N/A')} m)",
            f"- **Origins Processed**: {iso.get('origins_processed', 'N/A')} / {iso.get('total_valid_origins', 'N/A')} (sampled={iso.get('was_sampled')})",
            f"- **Polygons Generated**: {iso.get('polygons_generated', 'N/A')}",
            f"- **Invalid Geometries Repaired**: {iso.get('invalid_geometries_repaired', 'N/A')}",
            f"- **Disconnected MultiPolygons**: {iso.get('disconnected_multipolygons', 'N/A')}",
            f"- **Generation Failures**: {iso.get('generation_failures', 'N/A')}",
            "",
            "| Threshold | Polygon Count | Mean Area (km²) | Median Area (km²) | Max Area (km²) |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for t_key, t_st in iso.get("area_by_threshold", {}).items():
        lines.append(
            f"| {t_key} | {t_st.get('count', 0)} | {t_st.get('mean_area_sqkm', 0.0)} | "
            f"{t_st.get('median_area_sqkm', 0.0)} | {t_st.get('max_area_sqkm', 0.0)} |"
        )

    lines.extend(
        [
            "",
            "## 5. Limitations & Caveats",
            "- **OSM Coverage**: Mapping completeness varies by district (e.g., Obour City `EG1413` has only 19 mapped POIs and 0 mapped schools/transit stops). Absence in OSM does not prove real-world absence.",
            "- **Sidewalk & Surface Tags**: Over 98.5% of edges lack `sidewalk*` tags; missing tags are never treated as `sidewalk=no` or penalized.",
            "- **Travel-Speed Assumption**: Baseline 4.8 km/h (80 m/min) is a modeling assumption, not a measured Egyptian pedestrian walking speed; heat, crossings, and sidewalk quality are not penalized.",
            "- **Origin & Isochrone Approximation**: 250 m grid centroids snapped to the network represent spatial samples, and edge-buffered network isochrones (`35 m` corridor) approximate street-frontage reachability rather than parcel-level door-to-door access.",
            "- **Barrier-Free Access Not Guaranteed**: Euclidean POI snapping up to `100 m` does not detect physical barriers (fences, compound walls, highways, canals) and does not guarantee unobstructed pedestrian access to every snapped facility.",
            "- **Population & Equity**: No population weighting, composite walkability score, or equity comparison is computed in Phase 3.",
            "",
        ]
    )

    out_md = rep_dir / f"{area.id}_accessibility_report.md"
    out_md.write_text("\n".join(lines), encoding="utf-8")
    logger.info("[%s] Phase 3 report written to %s", area.id, out_md)
    return out_md
