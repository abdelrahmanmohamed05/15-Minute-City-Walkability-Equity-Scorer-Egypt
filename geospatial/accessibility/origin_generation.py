"""Reproducible origin generation for pedestrian accessibility analysis."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from shapely.geometry import Point
from shapely.strtree import STRtree

from geospatial.config.loader import AccessibilityConfig, StudyAreaConfig, get_project_root

logger = logging.getLogger(__name__)


def generate_origins(
    boundary_gdf: gpd.GeoDataFrame,
    ped_graph: nx.MultiDiGraph,
    area_id: str,
    acc_cfg: AccessibilityConfig,
    metric_crs: str = "EPSG:32636",
    storage_crs: str = "EPSG:4326",
) -> gpd.GeoDataFrame:
    """Generate clipped, network-snapped origins using grid or network_nodes method."""
    orig_cfg = acc_cfg.origins
    method = str(orig_cfg.get("method", "grid")).lower()
    spacing_m = float(orig_cfg.get("grid_spacing_m", 250.0))
    max_snap_m = float(orig_cfg.get("max_snap_distance_m", 150.0))
    dedup_same_node = bool(orig_cfg.get("deduplicate_same_node", True))

    b_metric = boundary_gdf.to_crs(metric_crs)
    b_geom_m = b_metric.geometry.union_all()

    # Use real (non-virtual) pedestrian nodes for origin snapping
    real_nodes = [
        n for n, d in ped_graph.nodes(data=True)
        if not d.get("is_virtual_poi_node", False) and ped_graph.degree(n) > 0
    ]
    if not real_nodes:
        return gpd.GeoDataFrame(
            columns=["origin_id", "orig_lon", "orig_lat", "snapped_node_id", "snap_distance_m", "method", "status", "geometry"],
            crs=storage_crs,
        )

    nodes_wgs = gpd.GeoDataFrame(
        {"node_id": real_nodes},
        geometry=[Point(float(ped_graph.nodes[n]["x"]), float(ped_graph.nodes[n]["y"])) for n in real_nodes],
        crs=storage_crs,
    )
    nodes_metric = nodes_wgs.to_crs(metric_crs)

    if method == "network_nodes":
        inside_mask = nodes_metric.geometry.apply(lambda g: b_geom_m.contains(g) or b_geom_m.touches(g))
        selected = nodes_wgs[inside_mask].copy().reset_index(drop=True)
        selected["orig_lon"] = selected.geometry.x.round(7)
        selected["orig_lat"] = selected.geometry.y.round(7)
        selected = selected.sort_values(by=["orig_lat", "orig_lon"]).reset_index(drop=True)
        selected["origin_id"] = [f"{area_id}_node_{i + 1:05d}" for i in range(len(selected))]
        selected["snapped_node_id"] = selected["node_id"].astype(str)
        selected["snap_distance_m"] = 0.0
        selected["method"] = "network_nodes"
        selected["status"] = "valid"
        return selected[["origin_id", "orig_lon", "orig_lat", "snapped_node_id", "snap_distance_m", "method", "status", "geometry"]]

    # Default: regular metric grid clipped to verified boundary
    minx, miny, maxx, maxy = b_geom_m.bounds
    xs = np.arange(minx + spacing_m * 0.5, maxx, spacing_m)
    ys = np.arange(miny + spacing_m * 0.5, maxy, spacing_m)
    candidates_m = [Point(float(x), float(y)) for y in ys for x in xs]
    cand_gdf_m = gpd.GeoDataFrame(geometry=candidates_m, crs=metric_crs)
    cand_gdf_m = cand_gdf_m[cand_gdf_m.geometry.apply(lambda g: b_geom_m.contains(g) or b_geom_m.touches(g))].copy()
    cand_gdf_wgs = cand_gdf_m.to_crs(storage_crs)

    node_geoms_m = nodes_metric.geometry.to_list()
    node_tree = STRtree(node_geoms_m)

    rows: list[dict[str, Any]] = []
    for idx, pt_m in enumerate(cand_gdf_m.geometry):
        pt_wgs = cand_gdf_wgs.geometry.iloc[idx]
        nearest_idx = int(node_tree.nearest(pt_m))
        dist_m = float(pt_m.distance(node_geoms_m[nearest_idx]))
        n_id = real_nodes[nearest_idx]
        n_wgs = nodes_wgs.geometry.iloc[nearest_idx]

        if dist_m > max_snap_m:
            rows.append(
                {
                    "orig_lon": round(float(pt_wgs.x), 7),
                    "orig_lat": round(float(pt_wgs.y), 7),
                    "snapped_node_id": None,
                    "snap_distance_m": round(dist_m, 2),
                    "method": f"grid_{int(spacing_m)}m",
                    "status": "unsnapped_beyond_max_distance",
                    "geometry": pt_wgs,
                }
            )
        else:
            rows.append(
                {
                    "orig_lon": round(float(pt_wgs.x), 7),
                    "orig_lat": round(float(pt_wgs.y), 7),
                    "snapped_node_id": str(n_id),
                    "snap_distance_m": round(dist_m, 2),
                    "method": f"grid_{int(spacing_m)}m",
                    "status": "valid",
                    "geometry": n_wgs,
                }
            )

    out_df = pd.DataFrame(rows)
    if out_df.empty:
        return gpd.GeoDataFrame(
            columns=["origin_id", "orig_lon", "orig_lat", "snapped_node_id", "snap_distance_m", "method", "status", "geometry"],
            crs=storage_crs,
        )

    out_gdf = gpd.GeoDataFrame(out_df, geometry="geometry", crs=storage_crs)

    if dedup_same_node:
        valid_part = out_gdf[out_gdf["status"] == "valid"].sort_values("snap_distance_m")
        dedup_valid = valid_part.drop_duplicates(subset=["snapped_node_id"], keep="first")
        invalid_part = out_gdf[out_gdf["status"] != "valid"]
        out_gdf = pd.concat([dedup_valid, invalid_part], ignore_index=True)

    out_gdf = out_gdf.sort_values(by=["orig_lat", "orig_lon"]).reset_index(drop=True)
    out_gdf.insert(0, "origin_id", [f"{area_id}_orig_{i + 1:05d}" for i in range(len(out_gdf))])
    return out_gdf


def run_origin_generation_for_area(
    area: StudyAreaConfig,
    acc_cfg: AccessibilityConfig,
    root: Path | None = None,
) -> gpd.GeoDataFrame:
    """Generate and save origins for a single study area."""
    base = root or get_project_root()
    boundary_path = area.resolve_path(area.boundary_file_processed, base)
    graph_path = base / "data" / "processed" / "pedestrian_networks" / f"{area.id}_pedestrian.graphml"
    if not boundary_path.exists():
        raise FileNotFoundError(f"Processed boundary not found for {area.id}: {boundary_path}")
    if not graph_path.exists():
        raise FileNotFoundError(f"Prepared pedestrian graph not found for {area.id}: {graph_path}")

    boundary_gdf = gpd.read_file(boundary_path)
    ped_graph = ox.load_graphml(graph_path)
    origins_gdf = generate_origins(
        boundary_gdf=boundary_gdf,
        ped_graph=ped_graph,
        area_id=area.id,
        acc_cfg=acc_cfg,
        metric_crs=area.crs.metric,
        storage_crs=area.crs.storage,
    )

    out_dir = base / "data" / "processed" / "origins"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{area.id}_origins.gpkg"
    origins_gdf.to_file(out_path, driver="GPKG")

    n_valid = int((origins_gdf["status"] == "valid").sum()) if not origins_gdf.empty else 0
    logger.info("[%s] Generated %d origins (%d valid) -> %s", area.id, len(origins_gdf), n_valid, out_path)
    return origins_gdf
