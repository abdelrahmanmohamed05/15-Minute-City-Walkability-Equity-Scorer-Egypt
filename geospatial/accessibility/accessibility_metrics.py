"""Origin-level accessibility metrics for 5, 10, and 15-minute walking thresholds."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd

from geospatial.accessibility.shortest_paths import (
    build_node_str_lookup,
    compute_reachable_travel_times,
)
from geospatial.config.loader import AccessibilityConfig, OSMTagConfig, StudyAreaConfig, get_project_root

logger = logging.getLogger(__name__)


def _compute_origin_row(
    origin_row: pd.Series,
    times_by_node: dict[Any, float],
    poi_records: list[dict[str, Any]],
    categories: list[str],
    thresholds: list[int],
    speed_m_per_min: float,
) -> dict[str, Any]:
    """Aggregate reachable POI counts and nearest-facility metrics for one origin."""
    res: dict[str, Any] = {
        "origin_id": origin_row["origin_id"],
        "snapped_node_id": origin_row["snapped_node_id"],
        "origin_status": origin_row["status"],
    }

    # Pre-initialize threshold & category columns
    for t in thresholds:
        res[f"reachable_total_{t}m"] = 0
        for cat in categories:
            res[f"reachable_{cat}_{t}m"] = 0

    nearest_time: dict[str, float | None] = {cat: None for cat in categories}

    if times_by_node:
        for poi in poi_records:
            pnode = poi["graph_node"]
            t_min = times_by_node.get(pnode)
            if t_min is None:
                continue
            cat = poi["category"]
            for t in thresholds:
                if t_min <= t:
                    res[f"reachable_total_{t}m"] += 1
                    if cat in nearest_time:
                        res[f"reachable_{cat}_{t}m"] += 1
            if cat in nearest_time:
                if nearest_time[cat] is None or t_min < nearest_time[cat]:  # type: ignore[operator]
                    nearest_time[cat] = t_min

    for cat in categories:
        nt = nearest_time[cat]
        res[f"nearest_{cat}_time_min"] = round(float(nt), 3) if nt is not None else None
        res[f"nearest_{cat}_dist_m"] = round(float(nt * speed_m_per_min), 2) if nt is not None else None

    return res


def compute_accessibility_metrics(
    origins_gdf: gpd.GeoDataFrame,
    snapped_pois_gdf: gpd.GeoDataFrame,
    aug_graph: nx.MultiDiGraph,
    acc_cfg: AccessibilityConfig,
    tag_cfg: OSMTagConfig,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Compute network shortest-path accessibility metrics for all valid origins."""
    thresholds = list(acc_cfg.travel_time_thresholds_min)
    cutoff = float(acc_cfg.dijkstra_cutoff_min)
    batch_size = int(acc_cfg.shortest_paths.get("batch_size", 200))
    categories = list(tag_cfg.poi_categories.keys())
    speed_m_per_min = float(
        aug_graph.graph.get("walking_speed_m_per_min", acc_cfg.baseline_speed_m_per_min)
    )

    node_lookup = build_node_str_lookup(aug_graph)

    # Filter to snapped POIs with valid graph node
    snapped_valid = snapped_pois_gdf[
        snapped_pois_gdf["snap_status"].isin({"snapped_to_node", "snapped_to_edge_virtual_node"})
    ].copy()

    poi_records_all: list[dict[str, Any]] = []
    poi_records_no_cand: list[dict[str, Any]] = []
    for _, prow in snapped_valid.iterrows():
        gnode = node_lookup.get(str(prow["snapped_node_id"]))
        if gnode is None:
            continue
        rec = {
            "osm_uid": prow.get("osm_uid"),
            "category": str(prow.get("category")),
            "subcategory": str(prow.get("subcategory")),
            "graph_node": gnode,
            "is_candidate": bool(prow.get("duplicate_candidate", False)),
        }
        poi_records_all.append(rec)
        if not rec["is_candidate"]:
            poi_records_no_cand.append(rec)

    valid_origins = origins_gdf[origins_gdf["status"] == "valid"].copy()
    invalid_origins = origins_gdf[origins_gdf["status"] != "valid"].copy()

    rows_all: list[dict[str, Any]] = []
    rows_no_cand: list[dict[str, Any]] = []
    compute_sens = bool(acc_cfg.shortest_paths.get("compute_sensitivity_without_candidates", True))

    # Process valid origins in batches, caching Dijkstra by snapped_node_id
    dijkstra_cache: dict[Any, dict[Any, float]] = {}
    origin_indices = list(valid_origins.index)
    for start in range(0, len(origin_indices), batch_size):
        batch_idx = origin_indices[start : start + batch_size]
        for idx in batch_idx:
            orow = valid_origins.loc[idx]
            gnode = node_lookup.get(str(orow["snapped_node_id"]))
            if gnode is None:
                times: dict[Any, float] = {}
            elif gnode in dijkstra_cache:
                times = dijkstra_cache[gnode]
            else:
                times = compute_reachable_travel_times(aug_graph, gnode, cutoff_min=cutoff)
                dijkstra_cache[gnode] = times

            rows_all.append(
                _compute_origin_row(orow, times, poi_records_all, categories, thresholds, speed_m_per_min)
            )
            if compute_sens:
                rows_no_cand.append(
                    _compute_origin_row(orow, times, poi_records_no_cand, categories, thresholds, speed_m_per_min)
                )

    for _, orow in invalid_origins.iterrows():
        rows_all.append(
            _compute_origin_row(orow, {}, poi_records_all, categories, thresholds, speed_m_per_min)
        )

    acc_df = pd.DataFrame(rows_all)
    merged = origins_gdf[["origin_id", "orig_lon", "orig_lat", "geometry"]].merge(
        acc_df, on="origin_id", how="right"
    )
    acc_gdf = gpd.GeoDataFrame(merged, geometry="geometry", crs=origins_gdf.crs)

    # Build summary statistics on valid origins
    valid_df = acc_df[acc_df["origin_status"] == "valid"]
    max_t = max(thresholds)
    no_service_count = int((valid_df[f"reachable_total_{max_t}m"] == 0).sum()) if not valid_df.empty else 0

    cat_summary: dict[str, Any] = {}
    for cat in categories:
        if valid_df.empty:
            cat_summary[cat] = {"pct_origins_with_access": 0.0, "median_nearest_time_min": None}
        else:
            has_acc = valid_df[f"reachable_{cat}_{max_t}m"] > 0
            times_col = valid_df[f"nearest_{cat}_time_min"].dropna()
            cat_summary[cat] = {
                "pct_origins_with_access": round(100.0 * float(has_acc.mean()), 2),
                "median_nearest_time_min": round(float(times_col.median()), 2) if not times_col.empty else None,
                "mean_reachable_15m": round(float(valid_df[f"reachable_{cat}_{max_t}m"].mean()), 2),
            }

    summary: dict[str, Any] = {
        "total_origins": int(len(origins_gdf)),
        "valid_origins": int(len(valid_df)),
        "origins_with_no_reachable_services": no_service_count,
        "walking_speed_kmh": round(speed_m_per_min * 60.0 / 1000.0, 2),
        "thresholds_min": thresholds,
        "avg_reachable_pois": {
            f"{t}m": round(float(valid_df[f"reachable_total_{t}m"].mean()), 2) if not valid_df.empty else 0.0
            for t in thresholds
        },
        "by_category": cat_summary,
    }

    if compute_sens and rows_no_cand:
        sens_df = pd.DataFrame(rows_no_cand)
        summary["sensitivity_excluding_duplicate_candidates"] = {
            "pois_included": len(poi_records_no_cand),
            "pois_excluded_as_candidates": len(poi_records_all) - len(poi_records_no_cand),
            "avg_reachable_pois": {
                f"{t}m": round(float(sens_df[f"reachable_total_{t}m"].mean()), 2) if not sens_df.empty else 0.0
                for t in thresholds
            },
        }

    return acc_gdf, summary


def run_accessibility_for_area(
    area: StudyAreaConfig,
    acc_cfg: AccessibilityConfig,
    tag_cfg: OSMTagConfig,
    root: Path | None = None,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Run shortest-path accessibility analysis and save GPKG, CSV, and summary JSON."""
    base = root or get_project_root()
    origins_path = base / "data" / "processed" / "origins" / f"{area.id}_origins.gpkg"
    pois_path = base / "data" / "processed" / "snapped_pois" / f"{area.id}_snapped_pois.gpkg"
    graph_path = base / "data" / "processed" / "pedestrian_networks" / f"{area.id}_pedestrian_snapped.graphml"

    for p in (origins_path, pois_path, graph_path):
        if not p.exists():
            raise FileNotFoundError(f"Required input missing for {area.id}: {p}")

    origins_gdf = gpd.read_file(origins_path)
    snapped_pois_gdf = gpd.read_file(pois_path)
    aug_graph = ox.load_graphml(
        graph_path,
        edge_dtypes={"travel_time_min": float, "length_m": float},
    )

    acc_gdf, summary = compute_accessibility_metrics(
        origins_gdf=origins_gdf,
        snapped_pois_gdf=snapped_pois_gdf,
        aug_graph=aug_graph,
        acc_cfg=acc_cfg,
        tag_cfg=tag_cfg,
    )
    summary["study_area_id"] = area.id

    out_dir = base / "data" / "processed" / "accessibility"
    out_dir.mkdir(parents=True, exist_ok=True)
    acc_gdf.to_file(out_dir / f"{area.id}_accessibility.gpkg", driver="GPKG")
    acc_gdf.drop(columns=["geometry"]).to_csv(out_dir / f"{area.id}_accessibility.csv", index=False)
    (out_dir / f"{area.id}_accessibility_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    logger.info(
        "[%s] Accessibility complete: %d valid origins | avg reachable (5/10/15m) = %s",
        area.id,
        summary["valid_origins"],
        summary["avg_reachable_pois"],
    )
    return acc_gdf, summary
