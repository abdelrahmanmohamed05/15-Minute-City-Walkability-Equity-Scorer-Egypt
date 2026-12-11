"""Robust POI snapping to pedestrian network nodes and edges with virtual-node splitting."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import geopandas as gpd
import networkx as nx
import pandas as pd
from pyproj import Transformer
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

from geospatial.config.loader import AccessibilityConfig, StudyAreaConfig, get_project_root
import osmnx as ox

logger = logging.getLogger(__name__)


def _find_matching_reciprocal_key(
    graph: nx.MultiDiGraph,
    u: Any,
    v: Any,
    data: dict[str, Any],
) -> Any | None:
    """Return the edge key of a matching reciprocal edge (v, u, k_rev) if one exists."""
    if not graph.has_edge(v, u):
        return None
    target_osmid = str(data.get("osmid", ""))
    target_len = float(data.get("length_m", data.get("length", 0.0)))
    for k_rev, rev_data in graph[v][u].items():
        if str(rev_data.get("osmid", "")) == target_osmid:
            rev_len = float(rev_data.get("length_m", rev_data.get("length", 0.0)))
            if abs(rev_len - target_len) <= max(1.0, 0.05 * target_len):
                return k_rev
    return None


def _split_edge_chain(
    graph: nx.MultiDiGraph,
    u: Any,
    v: Any,
    k: Any,
    splits: list[tuple[float, int, float, float]],
    edge_geom_wgs84: LineString,
    rev_k: Any | None = None,
) -> None:
    """Split edge (u, v, k) at sorted fractions `splits=[(frac, vnode_id, lon, lat), ...]`.

    If `rev_k` is provided, also splits the matching reciprocal edge (v, u, rev_k)
    through the exact same virtual nodes in reverse order, preserving two-way routing,
    total physical length, and total travel time.
    """
    data = dict(graph[u][v][k])
    total_len = float(data.get("length_m", data.get("length", 0.0)))
    total_time = float(data.get("travel_time_min", 0.0))

    rev_data: dict[str, Any] | None = None
    if rev_k is not None and graph.has_edge(v, u, key=rev_k):
        rev_data = dict(graph[v][u][rev_k])
        rev_total_len = float(rev_data.get("length_m", rev_data.get("length", total_len)))
        rev_total_time = float(rev_data.get("travel_time_min", total_time))
        graph.remove_edge(v, u, key=rev_k)

    graph.remove_edge(u, v, key=k)

    # Add virtual nodes
    for _, vnode_id, v_lon, v_lat in splits:
        if vnode_id not in graph:
            graph.add_node(vnode_id, x=v_lon, y=v_lat, is_virtual_poi_node=True)

    coords = list(edge_geom_wgs84.coords)
    waypoints: list[tuple[Any, float, tuple[float, float]]] = [(u, 0.0, (coords[0][0], coords[0][1]))]
    for frac, vnode_id, v_lon, v_lat in splits:
        pt = edge_geom_wgs84.interpolate(edge_geom_wgs84.length * frac)
        waypoints.append((vnode_id, frac, (pt.x, pt.y)))
    waypoints.append((v, 1.0, (coords[-1][0], coords[-1][1])))

    # Forward segments: u -> vnode_1 -> ... -> vnode_m -> v
    for idx in range(len(waypoints) - 1):
        n_a, f_a, xy_a = waypoints[idx]
        n_b, f_b, xy_b = waypoints[idx + 1]
        df = f_b - f_a
        seg_data = dict(data)
        seg_data["length_m"] = round(max(total_len * df, 1e-3), 4)
        seg_data["length"] = seg_data["length_m"]
        seg_data["travel_time_min"] = round(max(total_time * df, 1e-5), 6)
        seg_data["geometry"] = LineString([xy_a, xy_b])
        graph.add_edge(n_a, n_b, **seg_data)

    # Reciprocal segments (if two-way): v -> vnode_m -> ... -> vnode_1 -> u
    if rev_data is not None:
        for idx in range(len(waypoints) - 1, 0, -1):
            n_b, f_b, xy_b = waypoints[idx]
            n_a, f_a, xy_a = waypoints[idx - 1]
            df = f_b - f_a
            rseg = dict(rev_data)
            rseg["length_m"] = round(max(rev_total_len * df, 1e-3), 4)
            rseg["length"] = rseg["length_m"]
            rseg["travel_time_min"] = round(max(rev_total_time * df, 1e-5), 6)
            rseg["geometry"] = LineString([xy_b, xy_a])
            graph.add_edge(n_b, n_a, **rseg)


def snap_pois_to_network(
    pois_gdf: gpd.GeoDataFrame,
    ped_graph: nx.MultiDiGraph,
    acc_cfg: AccessibilityConfig,
    metric_crs: str = "EPSG:32636",
    storage_crs: str = "EPSG:4326",
) -> tuple[gpd.GeoDataFrame, nx.MultiDiGraph, dict[str, Any]]:
    """Snap POIs to nearest eligible pedestrian node or edge, retaining unsnapped POIs.

    Uses an original-edge segment registry so multiple POIs targeting the same original
    edge (or its reciprocal) are cleanly split in sorted order without falling back to
    distant nodes, and validates `max_snap_distance_m` BEFORE any graph mutation.
    """
    snap_cfg = acc_cfg.poi_snapping
    max_dist_m = float(snap_cfg.get("max_snap_distance_m", 100.0))
    suspicious_dist_m = float(snap_cfg.get("suspicious_snap_distance_m", 60.0))
    snap_to_edges = bool(snap_cfg.get("snap_to_edges", True))
    node_tol_m = float(snap_cfg.get("node_snap_tolerance_m", 5.0))

    augmented_graph = ped_graph.copy()

    if pois_gdf.empty:
        out = pois_gdf.copy()
        for col in [
            "orig_lon", "orig_lat", "snapped_lon", "snapped_lat",
            "snapped_node_id", "snapped_edge_id", "snap_distance_m",
            "snap_status", "is_suspicious_snap",
        ]:
            out[col] = pd.Series(dtype=object)
        return out, augmented_graph, {"total_pois": 0, "by_category": {}}

    # Build metric node index
    node_ids = list(augmented_graph.nodes())
    nodes_wgs = gpd.GeoDataFrame(
        {"node_id": node_ids},
        geometry=[Point(float(augmented_graph.nodes[n]["x"]), float(augmented_graph.nodes[n]["y"])) for n in node_ids],
        crs=storage_crs,
    )
    nodes_metric = nodes_wgs.to_crs(metric_crs)
    node_tree = STRtree(nodes_metric.geometry.to_list())
    node_geoms = nodes_metric.geometry.to_list()

    # Build metric edge index and canonical reciprocal mapping
    edge_keys: list[tuple[Any, Any, Any]] = []
    edge_geoms_wgs: list[LineString] = []
    canonical_map: dict[tuple[Any, Any, Any], tuple[tuple[Any, Any, Any], bool]] = {}
    reciprocal_of: dict[tuple[Any, Any, Any], Any] = {}

    for u, v, k, data in augmented_graph.edges(keys=True, data=True):
        geom = data.get("geometry")
        if geom is None:
            geom = LineString([
                (float(augmented_graph.nodes[u]["x"]), float(augmented_graph.nodes[u]["y"])),
                (float(augmented_graph.nodes[v]["x"]), float(augmented_graph.nodes[v]["y"])),
            ])
        ek = (u, v, k)
        edge_keys.append(ek)
        edge_geoms_wgs.append(geom)

        if ek not in canonical_map:
            rev_k = None if u == v else _find_matching_reciprocal_key(augmented_graph, u, v, data)
            if rev_k is not None and (v, u, rev_k) not in canonical_map:
                canonical_map[ek] = (ek, False)
                canonical_map[(v, u, rev_k)] = (ek, True)
                reciprocal_of[ek] = rev_k
            else:
                canonical_map[ek] = (ek, False)

    edge_idx_by_key = {ek: idx for idx, ek in enumerate(edge_keys)}
    edges_metric = gpd.GeoSeries(edge_geoms_wgs, crs=storage_crs).to_crs(metric_crs).to_list()
    edge_tree = STRtree(edges_metric) if edges_metric else None
    to_wgs = Transformer.from_crs(metric_crs, storage_crs, always_xy=True)

    work = pois_gdf.to_crs(storage_crs).copy()
    work_metric = work.to_crs(metric_crs)

    records: dict[Any, dict[str, Any]] = {}
    # Registry: canonical_edge_key -> list of (poi_idx, frac, vnode_id, v_lon, v_lat, chosen_dist, orig_lon, orig_lat, orig_edge_str)
    edge_splits_registry: dict[tuple[Any, Any, Any], list[dict[str, Any]]] = {}
    vnode_counter = 1

    # Phase 1: Determine best snap target & validate max_snap_distance_m BEFORE mutating graph
    for idx, row in work.iterrows():
        geom_wgs = row.geometry
        geom_m = work_metric.loc[idx].geometry

        if geom_wgs is None or geom_wgs.is_empty or not geom_wgs.is_valid:
            records[idx] = {
                "orig_lon": None,
                "orig_lat": None,
                "snapped_lon": None,
                "snapped_lat": None,
                "snapped_node_id": None,
                "snapped_edge_id": None,
                "snap_distance_m": None,
                "snap_status": "failed_invalid_geometry",
                "is_suspicious_snap": False,
            }
            continue

        orig_pt_wgs = geom_wgs.centroid if geom_wgs.geom_type != "Point" else geom_wgs
        orig_pt_m = geom_m.centroid if geom_m.geom_type != "Point" else geom_m

        nearest_n_idx = int(node_tree.nearest(orig_pt_m))
        nearest_n_id = node_ids[nearest_n_idx]
        nearest_n_dist = float(orig_pt_m.distance(node_geoms[nearest_n_idx]))

        chosen_dist = nearest_n_dist
        chosen_node_id: Any = nearest_n_id
        snapped_lon = float(augmented_graph.nodes[nearest_n_id]["x"])
        snapped_lat = float(augmented_graph.nodes[nearest_n_id]["y"])
        use_edge_split = False
        chosen_edge_key: tuple[Any, Any, Any] | None = None

        if snap_to_edges and edge_tree is not None and nearest_n_dist > node_tol_m:
            nearest_e_idx = int(edge_tree.nearest(orig_pt_m))
            e_key = edge_keys[nearest_e_idx]
            e_geom_m = edges_metric[nearest_e_idx]
            nearest_e_dist = float(orig_pt_m.distance(e_geom_m))

            if nearest_e_dist + 1.0 < nearest_n_dist:
                chosen_dist = nearest_e_dist
                use_edge_split = True
                chosen_edge_key = e_key

        # CRITICAL: Check max_snap_distance_m BEFORE creating any virtual node or splitting any edge
        if chosen_dist > max_dist_m:
            records[idx] = {
                "orig_lon": round(float(orig_pt_wgs.x), 7),
                "orig_lat": round(float(orig_pt_wgs.y), 7),
                "snapped_lon": None,
                "snapped_lat": None,
                "snapped_node_id": None,
                "snapped_edge_id": None,
                "snap_distance_m": round(chosen_dist, 2),
                "snap_status": "unsnapped_beyond_max_distance",
                "is_suspicious_snap": True,
            }
            continue

        if use_edge_split and chosen_edge_key is not None:
            canon_key, is_reversed = canonical_map[chosen_edge_key]
            canon_geom_m = edges_metric[edge_idx_by_key[canon_key]]
            frac = float(canon_geom_m.project(orig_pt_m, normalized=True))
            frac = min(max(frac, 0.02), 0.98)

            # Reuse existing virtual node on same canonical edge if within 0.5m to prevent zero-length segments
            existing = edge_splits_registry.setdefault(canon_key, [])
            reused_vnode = None
            for item in existing:
                if abs(item["frac"] - frac) * canon_geom_m.length < 0.5:
                    reused_vnode = item
                    break

            if reused_vnode is not None:
                vnode_id = reused_vnode["vnode_id"]
                v_lon = reused_vnode["v_lon"]
                v_lat = reused_vnode["v_lat"]
            else:
                proj_m = canon_geom_m.interpolate(canon_geom_m.length * frac)
                v_lon, v_lat = to_wgs.transform(proj_m.x, proj_m.y)
                vnode_id = -(1_000_000 + vnode_counter)
                vnode_counter += 1
                existing.append(
                    {
                        "frac": frac,
                        "vnode_id": vnode_id,
                        "v_lon": float(v_lon),
                        "v_lat": float(v_lat),
                    }
                )

            u, v, k = chosen_edge_key
            records[idx] = {
                "orig_lon": round(float(orig_pt_wgs.x), 7),
                "orig_lat": round(float(orig_pt_wgs.y), 7),
                "snapped_lon": round(float(v_lon), 7),
                "snapped_lat": round(float(v_lat), 7),
                "snapped_node_id": str(vnode_id),
                "snapped_edge_id": f"{u}->{v}:{k}",
                "snap_distance_m": round(chosen_dist, 2),
                "snap_status": "snapped_to_edge_virtual_node",
                "is_suspicious_snap": chosen_dist > suspicious_dist_m,
            }
        else:
            records[idx] = {
                "orig_lon": round(float(orig_pt_wgs.x), 7),
                "orig_lat": round(float(orig_pt_wgs.y), 7),
                "snapped_lon": round(snapped_lon, 7),
                "snapped_lat": round(snapped_lat, 7),
                "snapped_node_id": str(chosen_node_id),
                "snapped_edge_id": None,
                "snap_distance_m": round(chosen_dist, 2),
                "snap_status": "snapped_to_node",
                "is_suspicious_snap": chosen_dist > suspicious_dist_m,
            }

    # Phase 2: Execute deterministic sorted edge splits for every canonical edge
    for canon_key, split_items in edge_splits_registry.items():
        sorted_splits = sorted(split_items, key=lambda d: d["frac"])
        splits_tuples = [
            (item["frac"], item["vnode_id"], item["v_lon"], item["v_lat"])
            for item in sorted_splits
        ]
        u, v, k = canon_key
        _split_edge_chain(
            augmented_graph,
            u=u,
            v=v,
            k=k,
            splits=splits_tuples,
            edge_geom_wgs84=edge_geoms_wgs[edge_idx_by_key[canon_key]],
            rev_k=reciprocal_of.get(canon_key),
        )

    rec_df = pd.DataFrame.from_dict(records, orient="index").reindex(work.index)
    for col in rec_df.columns:
        work[col] = rec_df[col]

    # Build summary statistics by category
    snapped_mask = work["snap_status"].isin({"snapped_to_node", "snapped_to_edge_virtual_node"})
    by_cat: dict[str, Any] = {}
    for cat, grp in work.groupby("category", dropna=False):
        s_grp = grp[grp["snap_status"].isin({"snapped_to_node", "snapped_to_edge_virtual_node"})]
        dists = s_grp["snap_distance_m"].dropna().astype(float)
        by_cat[str(cat)] = {
            "total": int(len(grp)),
            "snapped": int(len(s_grp)),
            "unsnapped": int(len(grp) - len(s_grp)),
            "suspicious_snaps": int(grp["is_suspicious_snap"].sum()),
            "mean_snap_distance_m": round(float(dists.mean()), 2) if not dists.empty else None,
            "median_snap_distance_m": round(float(dists.median()), 2) if not dists.empty else None,
            "max_snap_distance_m": round(float(dists.max()), 2) if not dists.empty else None,
        }

    all_dists = work.loc[snapped_mask, "snap_distance_m"].dropna().astype(float)
    summary = {
        "total_pois": int(len(work)),
        "snapped_pois": int(snapped_mask.sum()),
        "unsnapped_pois": int((~snapped_mask).sum()),
        "suspicious_snaps": int(work["is_suspicious_snap"].sum()),
        "virtual_nodes_created": vnode_counter - 1,
        "edges_split_count": len(edge_splits_registry),
        "max_snap_distance_threshold_m": max_dist_m,
        "suspicious_snap_threshold_m": suspicious_dist_m,
        "mean_snap_distance_m": round(float(all_dists.mean()), 2) if not all_dists.empty else None,
        "median_snap_distance_m": round(float(all_dists.median()), 2) if not all_dists.empty else None,
        "max_snap_distance_m": round(float(all_dists.max()), 2) if not all_dists.empty else None,
        "barrier_limitation_note": (
            "Euclidean snapping up to max_snap_distance_m does not check for physical barriers "
            "(fences, walls, highways, canals) and does not guarantee unobstructed pedestrian access."
        ),
        "by_category": by_cat,
    }
    return work, augmented_graph, summary


def run_poi_snapping_for_area(
    area: StudyAreaConfig,
    acc_cfg: AccessibilityConfig,
    root: Path | None = None,
) -> tuple[gpd.GeoDataFrame, nx.MultiDiGraph, dict[str, Any]]:
    """Load processed POIs and pedestrian graph, snap POIs, and save outputs & reports."""
    base = root or get_project_root()
    pois_path = base / "data" / "processed" / "pois" / f"{area.id}_pois.gpkg"
    graph_path = base / "data" / "processed" / "pedestrian_networks" / f"{area.id}_pedestrian.graphml"
    if not pois_path.exists():
        raise FileNotFoundError(f"Processed POIs not found for {area.id}: {pois_path}")
    if not graph_path.exists():
        raise FileNotFoundError(f"Prepared pedestrian graph not found for {area.id}: {graph_path}")

    pois_gdf = gpd.read_file(pois_path)
    ped_graph = ox.load_graphml(
        graph_path,
        edge_dtypes={"travel_time_min": float, "length_m": float},
    )

    snapped_gdf, aug_graph, summary = snap_pois_to_network(
        pois_gdf,
        ped_graph,
        acc_cfg,
        metric_crs=area.crs.metric,
        storage_crs=area.crs.storage,
    )
    summary["study_area_id"] = area.id

    out_pois_dir = base / "data" / "processed" / "snapped_pois"
    out_pois_dir.mkdir(parents=True, exist_ok=True)
    snapped_gpkg = out_pois_dir / f"{area.id}_snapped_pois.gpkg"
    snapped_gdf.to_file(snapped_gpkg, driver="GPKG")

    aug_graph_path = base / "data" / "processed" / "pedestrian_networks" / f"{area.id}_pedestrian_snapped.graphml"
    ox.save_graphml(aug_graph, filepath=aug_graph_path)

    rep_dir = base / "data" / "reports" / "accessibility"
    rep_dir.mkdir(parents=True, exist_ok=True)
    (rep_dir / f"{area.id}_snapping_report.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    md_lines = [
        f"# POI Network Snapping Report: `{area.id}`",
        "",
        f"- **Total POIs**: {summary['total_pois']:,}",
        f"- **Successfully Snapped POIs**: {summary['snapped_pois']:,}",
        f"- **Unsnapped POIs (retained)**: {summary['unsnapped_pois']:,}",
        f"- **Suspicious Snaps (>{summary['suspicious_snap_threshold_m']}m)**: {summary['suspicious_snaps']:,}",
        f"- **Virtual Edge-Split Nodes Created**: {summary['virtual_nodes_created']:,} (across {summary['edges_split_count']:,} original edges)",
        f"- **Mean / Median / Max Snap Distance (m)**: {summary['mean_snap_distance_m']} / {summary['median_snap_distance_m']} / {summary['max_snap_distance_m']}",
        "",
        f"> **Limitation**: {summary['barrier_limitation_note']}",
        "",
        "## Snapping Statistics by Category",
        "",
        "| Category | Total | Snapped | Unsnapped | Suspicious | Mean (m) | Median (m) | Max (m) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cat, st in summary["by_category"].items():
        md_lines.append(
            f"| {cat} | {st['total']} | {st['snapped']} | {st['unsnapped']} | "
            f"{st['suspicious_snaps']} | {st['mean_snap_distance_m']} | {st['median_snap_distance_m']} | {st['max_snap_distance_m']} |"
        )
    md_lines.append("")
    (rep_dir / f"{area.id}_snapping_report.md").write_text("\n".join(md_lines), encoding="utf-8")

    logger.info(
        "[%s] POI snapping complete: %d/%d snapped (%d virtual nodes, %d unsnapped)",
        area.id,
        summary["snapped_pois"],
        summary["total_pois"],
        summary["virtual_nodes_created"],
        summary["unsnapped_pois"],
    )
    return snapped_gdf, aug_graph, summary
