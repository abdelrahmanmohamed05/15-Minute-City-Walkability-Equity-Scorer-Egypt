"""Dimension 1–4 indicator extraction and scoring for Phase 4 Walkability."""

from __future__ import annotations

import math
from typing import Any

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from shapely.geometry import Point
from shapely.strtree import STRtree

from geospatial.scoring.normalization import capped_ratio_score


def compute_accessibility_dimension(
    acc_df: pd.DataFrame,
    acc_cfg: dict[str, Any],
) -> pd.DataFrame:
    """Compute Dimension 1 (Accessibility Score 0–100) from Phase 3 cumulative counts."""
    time_weights = {int(k): float(v) for k, v in acc_cfg.get("time_band_weights", {5: 0.2, 10: 0.3, 15: 0.5}).items()}
    targets = {str(k): float(v) for k, v in acc_cfg.get("category_targets", {}).items()}
    cat_weights = {str(k): float(v) for k, v in acc_cfg.get("category_weights", {}).items()}

    out = pd.DataFrame(index=acc_df.index)
    is_valid = acc_df["origin_status"] == "valid"

    band_scores: dict[int, pd.Series] = {}
    for t in sorted(time_weights):
        weighted_cat = pd.Series(0.0, index=acc_df.index, dtype=float)
        for cat, target in targets.items():
            col = f"reachable_{cat}_{t}m"
            if col not in acc_df.columns:
                raise KeyError(f"Expected Phase 3 accessibility column '{col}' not found")
            cat_score = acc_df[col].apply(lambda v: capped_ratio_score(v, target)).astype(float)
            weighted_cat = weighted_cat + (cat_weights[cat] * cat_score)
        band_scores[t] = weighted_cat.where(is_valid, np.nan)
        out[f"acc_band_{t}m_score"] = band_scores[t].round(4)

    total_acc = pd.Series(0.0, index=acc_df.index, dtype=float)
    for t, w in time_weights.items():
        total_acc = total_acc + (w * band_scores[t])
    out["accessibility_score"] = total_acc.where(is_valid, np.nan).round(4)
    return out


def compute_service_diversity_dimension(
    acc_df: pd.DataFrame,
    div_cfg: dict[str, Any],
) -> pd.DataFrame:
    """Compute Dimension 3 (Normalized Shannon Diversity Index 0–100)."""
    threshold = int(div_cfg.get("threshold_min", 15))
    categories = [str(c) for c in div_cfg.get("eligible_categories", [])]
    k_cats = len(categories)
    is_valid = acc_df["origin_status"] == "valid"

    cols = [f"reachable_{c}_{threshold}m" for c in categories]
    for col in cols:
        if col not in acc_df.columns:
            raise KeyError(f"Expected Phase 3 column '{col}' for diversity calculation")

    div_scores: list[float] = []
    active_cats_list: list[int] = []

    for idx, row in acc_df.iterrows():
        if not bool(is_valid.loc[idx]) or k_cats < 2:
            div_scores.append(np.nan)
            active_cats_list.append(0)
            continue
        counts = [max(0.0, float(row[c])) for c in cols]
        total = sum(counts)
        active = sum(1 for c in counts if c > 0)
        active_cats_list.append(active)
        if total <= 0:
            div_scores.append(0.0)
            continue
        h = 0.0
        for c in counts:
            if c > 0:
                p = c / total
                h -= p * math.log(p)
        h_norm = h / math.log(k_cats)
        div_scores.append(round(min(max(h_norm * 100.0, 0.0), 100.0), 4))

    return pd.DataFrame(
        {
            "active_categories_15m": active_cats_list,
            "service_diversity_score": div_scores,
        },
        index=acc_df.index,
    )


def compute_local_network_dimensions(
    origins_gdf: gpd.GeoDataFrame,
    ped_graph: nx.MultiDiGraph,
    conn_cfg: dict[str, Any],
    dens_cfg: dict[str, Any],
    metric_crs: str = "EPSG:32636",
    storage_crs: str = "EPSG:4326",
) -> pd.DataFrame:
    """Compute Dimension 2 (Street Connectivity) and Dimension 4 (Network Density) on undirected physical graph."""
    conn_radius_m = float(conn_cfg.get("local_buffer_radius_m", 500.0))
    dens_radius_m = float(dens_cfg.get("local_buffer_radius_m", 500.0))
    conn_area_sqkm = math.pi * (conn_radius_m / 1000.0) ** 2
    dens_area_sqkm = math.pi * (dens_radius_m / 1000.0) ** 2

    conn_thresh = conn_cfg.get("reference_thresholds", {})
    int_dens_ref = float(conn_thresh.get("intersection_density_per_sqkm", 120.0))
    three_way_ref = float(conn_thresh.get("three_way_plus_pct", 85.0))
    non_dead_ref = float(conn_thresh.get("non_dead_end_pct", 90.0))
    conn_w = conn_cfg.get("indicator_weights", {})
    w_int = float(conn_w.get("intersection_density", 0.50))
    w_3way = float(conn_w.get("three_way_plus_pct", 0.30))
    w_ndead = float(conn_w.get("non_dead_end_pct", 0.20))

    dens_ref = float(dens_cfg.get("reference_threshold_km_per_sqkm", 25.0))

    # Build clean undirected physical street graph excluding any virtual POI nodes
    clean_graph = ped_graph.copy()
    virtual_nodes = [
        n for n, d in clean_graph.nodes(data=True)
        if d.get("is_virtual_poi_node") in (True, "True", "true")
    ]
    if virtual_nodes:
        clean_graph.remove_nodes_from(virtual_nodes)

    undir = ox.convert.to_undirected(clean_graph)
    real_nodes = list(undir.nodes())
    if real_nodes:
        nodes_gdf_m = gpd.GeoDataFrame(
            {
                "node_id": real_nodes,
                "deg": [int(undir.degree(n)) for n in real_nodes],
            },
            geometry=[Point(float(undir.nodes[n]["x"]), float(undir.nodes[n]["y"])) for n in real_nodes],
            crs=storage_crs,
        ).to_crs(metric_crs)
        node_geoms_m = nodes_gdf_m.geometry.to_list()
        node_degs = nodes_gdf_m["deg"].to_numpy()
        node_tree = STRtree(node_geoms_m)
    else:
        node_geoms_m = []
        node_degs = np.array([], dtype=int)
        node_tree = None

    if undir.number_of_edges() > 0:
        undir_edges_m = ox.graph_to_gdfs(undir, nodes=False, edges=True).to_crs(metric_crs)
        edge_geoms_m = undir_edges_m.geometry.to_list()
        edge_tree = STRtree(edge_geoms_m)
    else:
        edge_geoms_m = []
        edge_tree = None

    origins_m = origins_gdf.to_crs(metric_crs)
    rows: list[dict[str, Any]] = []

    for idx, orow in origins_gdf.iterrows():
        if orow["origin_status"] != "valid" or node_tree is None or edge_tree is None:
            rows.append(
                {
                    "local_real_nodes": np.nan,
                    "local_intersections_3plus": np.nan,
                    "intersection_density_per_sqkm": np.nan,
                    "three_way_plus_pct": np.nan,
                    "non_dead_end_pct": np.nan,
                    "local_physical_length_km": np.nan,
                    "local_network_density_km_per_sqkm": np.nan,
                    "connectivity_score": np.nan,
                    "network_density_score": np.nan,
                }
            )
            continue

        pt_m = origins_m.loc[idx].geometry
        conn_buf = pt_m.buffer(conn_radius_m)
        dens_buf = conn_buf if dens_radius_m == conn_radius_m else pt_m.buffer(dens_radius_m)

        # Connectivity indicators in conn_buf
        cand_n_idx = node_tree.query(conn_buf, predicate="intersects")
        n_total = len(cand_n_idx)
        if n_total > 0:
            degs_local = node_degs[cand_n_idx]
            n_intersections = int((degs_local >= 3).sum())
            n_dead_ends = int((degs_local == 1).sum())
            int_dens = n_intersections / conn_area_sqkm
            three_way_pct = 100.0 * n_intersections / n_total
            non_dead_pct = 100.0 * (1.0 - n_dead_ends / n_total)

            s_int = capped_ratio_score(int_dens, int_dens_ref) or 0.0
            s_3w = capped_ratio_score(three_way_pct, three_way_ref) or 0.0
            s_nd = capped_ratio_score(non_dead_pct, non_dead_ref) or 0.0
            conn_score = round(w_int * s_int + w_3way * s_3w + w_ndead * s_nd, 4)
        else:
            n_intersections = 0
            int_dens = 0.0
            three_way_pct = 0.0
            non_dead_pct = 0.0
            conn_score = 0.0

        # Physical network density in dens_buf (clipped to buffer)
        cand_e_idx = edge_tree.query(dens_buf, predicate="intersects")
        local_len_m = 0.0
        for e_i in cand_e_idx:
            clipped = edge_geoms_m[int(e_i)].intersection(dens_buf)
            if not clipped.is_empty:
                local_len_m += float(clipped.length)
        local_len_km = local_len_m / 1000.0
        local_dens = local_len_km / dens_area_sqkm
        dens_score = capped_ratio_score(local_dens, dens_ref)

        rows.append(
            {
                "local_real_nodes": n_total,
                "local_intersections_3plus": n_intersections,
                "intersection_density_per_sqkm": round(int_dens, 3),
                "three_way_plus_pct": round(three_way_pct, 2),
                "non_dead_end_pct": round(non_dead_pct, 2),
                "local_physical_length_km": round(local_len_km, 4),
                "local_network_density_km_per_sqkm": round(local_dens, 3),
                "connectivity_score": conn_score,
                "network_density_score": dens_score,
            }
        )

    return pd.DataFrame(rows, index=origins_gdf.index)
