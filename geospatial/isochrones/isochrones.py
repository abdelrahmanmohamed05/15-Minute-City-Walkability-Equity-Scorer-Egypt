"""Network-based walking isochrone generation (5, 10, 15 minutes)."""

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
from shapely.geometry import LineString, Point
from shapely.ops import unary_union
from shapely.validation import make_valid

from geospatial.accessibility.shortest_paths import (
    build_node_str_lookup,
    compute_reachable_travel_times,
)
from geospatial.config.loader import AccessibilityConfig, StudyAreaConfig, get_project_root

logger = logging.getLogger(__name__)


def build_origin_isochrone_polygon(
    graph: nx.MultiDiGraph,
    times_by_node: dict[Any, float],
    edge_geoms_metric: dict[tuple[Any, Any, Any], LineString],
    threshold_min: float,
    edge_buffer_m: float = 35.0,
) -> Any:
    """Construct a network-derived walking isochrone polygon in metric CRS.

    Uses reachable street/path edges and interpolated partial edges (NOT a circular
    buffer around the origin), buffered by street-corridor frontage `edge_buffer_m`.
    Preserves disconnected components and internal holes.
    """
    reachable_lines: list[Any] = []
    for u, t_u in times_by_node.items():
        if t_u > threshold_min:
            continue
        for _, v, k, data in graph.out_edges(u, keys=True, data=True):
            geom_m = edge_geoms_metric.get((u, v, k))
            if geom_m is None or geom_m.is_empty:
                continue
            edge_t = float(data.get("travel_time_min", 0.0))
            t_v = times_by_node.get(v)
            if t_v is not None and t_v <= threshold_min:
                reachable_lines.append(geom_m)
            elif edge_t > 0:
                rem = threshold_min - t_u
                frac = min(max(rem / edge_t, 0.0), 1.0)
                if frac > 0.02:
                    end_pt = geom_m.interpolate(geom_m.length * frac)
                    start_pt = Point(geom_m.coords[0])
                    if start_pt.distance(end_pt) > 0.5:
                        reachable_lines.append(LineString([start_pt, end_pt]))

    if not reachable_lines:
        return None

    buffered = [line.buffer(edge_buffer_m) for line in reachable_lines]
    poly = unary_union(buffered)
    if not poly.is_valid:
        poly = make_valid(poly)
    return poly


def _select_origins_deterministically(
    valid_origins: gpd.GeoDataFrame,
    sample_max: int | None,
) -> tuple[gpd.GeoDataFrame, bool]:
    """Return all valid origins or a deterministic spatial stride sample."""
    if sample_max is None or len(valid_origins) <= sample_max:
        return valid_origins.copy(), False
    sorted_orig = valid_origins.sort_values(by=["orig_lat", "orig_lon"]).reset_index(drop=True)
    idx = np.linspace(0, len(sorted_orig) - 1, num=sample_max, dtype=int)
    return sorted_orig.iloc[idx].copy(), True


def generate_isochrones_for_area(
    area: StudyAreaConfig,
    acc_cfg: AccessibilityConfig,
    root: Path | None = None,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Generate 5/10/15-minute network walking isochrones for a study area."""
    base = root or get_project_root()
    origins_path = base / "data" / "processed" / "origins" / f"{area.id}_origins.gpkg"
    graph_path = base / "data" / "processed" / "pedestrian_networks" / f"{area.id}_pedestrian.graphml"
    if not origins_path.exists():
        raise FileNotFoundError(f"Origins not found for {area.id}: {origins_path}")
    if not graph_path.exists():
        raise FileNotFoundError(f"Pedestrian graph not found for {area.id}: {graph_path}")

    origins_gdf = gpd.read_file(origins_path)
    ped_graph = ox.load_graphml(
        graph_path,
        edge_dtypes={"travel_time_min": float, "length_m": float},
    )

    iso_cfg = acc_cfg.isochrones
    edge_buffer_m = float(iso_cfg.get("edge_buffer_m", 35.0))
    sample_max = iso_cfg.get("sample_max_origins", 250)
    sample_max_int = int(sample_max) if sample_max is not None else None
    thresholds = list(acc_cfg.travel_time_thresholds_min)
    cutoff = float(max(thresholds))

    # Project all edge geometries to metric CRS once
    edge_keys: list[tuple[Any, Any, Any]] = []
    edge_geoms_wgs: list[LineString] = []
    for u, v, k, data in ped_graph.edges(keys=True, data=True):
        geom = data.get("geometry")
        if geom is None:
            geom = LineString([
                (float(ped_graph.nodes[u]["x"]), float(ped_graph.nodes[u]["y"])),
                (float(ped_graph.nodes[v]["x"]), float(ped_graph.nodes[v]["y"])),
            ])
        edge_keys.append((u, v, k))
        edge_geoms_wgs.append(geom)

    edges_m_list = gpd.GeoSeries(edge_geoms_wgs, crs=area.crs.storage).to_crs(area.crs.metric).to_list()
    edge_geoms_metric = dict(zip(edge_keys, edges_m_list))

    valid_origins = origins_gdf[origins_gdf["status"] == "valid"].copy()
    selected_origins, was_sampled = _select_origins_deterministically(valid_origins, sample_max_int)
    node_lookup = build_node_str_lookup(ped_graph)

    iso_records: list[dict[str, Any]] = []
    failures = 0
    invalid_geoms = 0
    disconnected_polys = 0

    for _, orow in selected_origins.iterrows():
        gnode = node_lookup.get(str(orow["snapped_node_id"]))
        if gnode is None:
            failures += len(thresholds)
            continue
        times = compute_reachable_travel_times(ped_graph, gnode, cutoff_min=cutoff)
        for t in thresholds:
            poly_m = build_origin_isochrone_polygon(
                ped_graph, times, edge_geoms_metric, threshold_min=float(t), edge_buffer_m=edge_buffer_m
            )
            if poly_m is None or poly_m.is_empty:
                failures += 1
                continue
            if not poly_m.is_valid:
                invalid_geoms += 1
                poly_m = make_valid(poly_m)
            if poly_m.geom_type == "MultiPolygon":
                disconnected_polys += 1
            area_sqkm = float(poly_m.area / 1e6)
            iso_records.append(
                {
                    "study_area_id": area.id,
                    "origin_id": orow["origin_id"],
                    "threshold_min": int(t),
                    "area_sqkm": round(area_sqkm, 5),
                    "is_multipolygon": poly_m.geom_type == "MultiPolygon",
                    "geometry": poly_m,
                }
            )

    if iso_records:
        iso_gdf = gpd.GeoDataFrame(iso_records, geometry="geometry", crs=area.crs.metric).to_crs(area.crs.storage)
    else:
        iso_gdf = gpd.GeoDataFrame(
            columns=["study_area_id", "origin_id", "threshold_min", "area_sqkm", "is_multipolygon", "geometry"],
            crs=area.crs.storage,
        )

    out_dir = base / "data" / "processed" / "isochrones"
    out_dir.mkdir(parents=True, exist_ok=True)
    iso_gdf.to_file(out_dir / f"{area.id}_isochrones.gpkg", driver="GPKG")
    iso_gdf.to_file(out_dir / f"{area.id}_isochrones.geojson", driver="GeoJSON")

    area_stats_by_t: dict[str, Any] = {}
    for t in thresholds:
        sub = iso_gdf[iso_gdf["threshold_min"] == t]["area_sqkm"]
        area_stats_by_t[f"{t}m"] = {
            "count": int(len(sub)),
            "mean_area_sqkm": round(float(sub.mean()), 4) if not sub.empty else 0.0,
            "median_area_sqkm": round(float(sub.median()), 4) if not sub.empty else 0.0,
            "max_area_sqkm": round(float(sub.max()), 4) if not sub.empty else 0.0,
        }

    summary = {
        "study_area_id": area.id,
        "method": iso_cfg.get("method", "network_edge_buffer"),
        "edge_buffer_m": edge_buffer_m,
        "total_valid_origins": int(len(valid_origins)),
        "origins_processed": int(len(selected_origins)),
        "was_sampled": was_sampled,
        "polygons_generated": int(len(iso_gdf)),
        "invalid_geometries_repaired": invalid_geoms,
        "disconnected_multipolygons": disconnected_polys,
        "generation_failures": failures,
        "area_by_threshold": area_stats_by_t,
    }
    (out_dir / f"{area.id}_isochrone_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    logger.info(
        "[%s] Isochrones generated: %d polygons across %d origins (sampled=%s)",
        area.id,
        len(iso_gdf),
        len(selected_origins),
        was_sampled,
    )
    return iso_gdf, summary
