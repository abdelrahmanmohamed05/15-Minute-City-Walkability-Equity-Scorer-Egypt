"""Spatially defensible population allocation to Phase 3/4 origin grids."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import Voronoi
from shapely.geometry import Polygon
from shapely.strtree import STRtree

from geospatial.config.loader import EquityConfig, StudyAreaConfig, get_project_root

logger = logging.getLogger(__name__)


def _clipped_voronoi_polygons(
    points_m: list[Any],
    boundary_geom_m: Any,
) -> list[Any]:
    """Compute bounded Voronoi polygons clipped to `boundary_geom_m` in metric CRS."""
    if len(points_m) == 1:
        return [boundary_geom_m]

    minx, miny, maxx, maxy = boundary_geom_m.bounds
    pad = max(maxx - minx, maxy - miny, 1000.0) * 2.0
    # Add 4 far bounding-box mirror points so all interior Voronoi regions are finite
    far_pts = [
        [minx - pad, miny - pad],
        [maxx + pad, miny - pad],
        [maxx + pad, maxy + pad],
        [minx - pad, maxy + pad],
    ]
    coords = np.array([[p.x, p.y] for p in points_m] + far_pts)
    vor = Voronoi(coords)

    clipped_polys = []
    for i in range(len(points_m)):
        reg_idx = vor.point_region[i]
        vert_indices = vor.regions[reg_idx]
        if not vert_indices or -1 in vert_indices:
            clipped_polys.append(Polygon())
            continue
        poly = Polygon([vor.vertices[v] for v in vert_indices])
        if not poly.is_valid:
            poly = poly.buffer(0)
        clipped_polys.append(poly.intersection(boundary_geom_m))
    return clipped_polys


def allocate_population_voronoi(
    pop_cells_gdf: gpd.GeoDataFrame,
    origins_gdf: gpd.GeoDataFrame,
    boundary_gdf: gpd.GeoDataFrame,
    metric_crs: str = "EPSG:32636",
    storage_crs: str = "EPSG:4326",
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Allocate population cells to origin Voronoi catchments clipped to boundary.

    Includes ALL origins (valid + unsnapped) in the Voronoi tessellation so population
    falling in unsnapped catchments is preserved as `unassigned_population` rather than
    being forced onto distant valid origins.
    """
    b_geom_m = boundary_gdf.to_crs(metric_crs).geometry.union_all()
    pop_m = pop_cells_gdf.to_crs(metric_crs).copy()
    orig_m = origins_gdf.to_crs(metric_crs).copy().reset_index(drop=True)

    # Use original grid coordinates (`orig_lon`, `orig_lat`) if available, else origin geometry
    if "orig_lon" in orig_m.columns and "orig_lat" in orig_m.columns:
        orig_pts_wgs = gpd.GeoSeries(
            [gpd.points_from_xy([r["orig_lon"]], [r["orig_lat"]])[0] for _, r in orig_m.iterrows()],
            crs=storage_crs,
        )
        vor_pts_m = orig_pts_wgs.to_crs(metric_crs).to_list()
    else:
        vor_pts_m = orig_m.geometry.to_list()

    vor_polys_m = _clipped_voronoi_polygons(vor_pts_m, b_geom_m)
    vor_gdf = gpd.GeoDataFrame(
        {
            "origin_id": orig_m["origin_id"],
            "origin_status": orig_m["origin_status"] if "origin_status" in orig_m.columns else orig_m["status"],
        },
        geometry=vor_polys_m,
        crs=metric_crs,
    )

    vor_tree = STRtree(vor_gdf.geometry.to_list())
    pop_by_origin: dict[str, float] = {oid: 0.0 for oid in orig_m["origin_id"]}
    unassigned_pop = 0.0
    total_input_pop = float(pop_m["population"].sum())

    for _, cell in pop_m.iterrows():
        c_geom = cell.geometry
        c_pop = float(cell["population"])
        if c_pop <= 0 or c_geom.is_empty or c_geom.area <= 0:
            continue
        cand_indices = vor_tree.query(c_geom, predicate="intersects")
        matched_area = 0.0
        for vi in cand_indices:
            v_geom = vor_gdf.geometry.iloc[int(vi)]
            inter = c_geom.intersection(v_geom)
            if inter.is_empty or inter.area <= 0:
                continue
            share = float(inter.area / c_geom.area)
            oid = str(vor_gdf["origin_id"].iloc[int(vi)])
            pop_by_origin[oid] += c_pop * share
            matched_area += inter.area

        # Any tiny sliver outside all Voronoi polygons (e.g., boundary numerical gap)
        unmatched_share = max(0.0, 1.0 - (matched_area / c_geom.area))
        if unmatched_share > 1e-6:
            unassigned_pop += c_pop * unmatched_share

    out_gdf = origins_gdf.copy()
    out_gdf["allocated_population"] = [round(pop_by_origin[str(oid)], 4) for oid in out_gdf["origin_id"]]

    status_col = "origin_status" if "origin_status" in out_gdf.columns else "status"
    valid_mask = out_gdf[status_col] == "valid"
    allocated_valid = float(out_gdf.loc[valid_mask, "allocated_population"].sum())
    allocated_invalid_origins = float(out_gdf.loc[~valid_mask, "allocated_population"].sum())
    total_unassigned = unassigned_pop + allocated_invalid_origins
    reconciled_total = allocated_valid + total_unassigned
    error_pct = abs(reconciled_total - total_input_pop) / total_input_pop * 100.0 if total_input_pop > 0 else 0.0

    summary = {
        "method": "voronoi_area_weighted",
        "total_boundary_population": round(total_input_pop, 2),
        "allocated_to_valid_origins": round(allocated_valid, 2),
        "unassigned_population": round(total_unassigned, 2),
        "unassigned_pct": round(100.0 * total_unassigned / total_input_pop, 2) if total_input_pop > 0 else 0.0,
        "reconciliation_error_pct": round(error_pct, 5),
        "valid_origins_with_pop": int((out_gdf.loc[valid_mask, "allocated_population"] > 0).sum()),
    }
    return out_gdf, summary


def allocate_population_nearest_origin(
    pop_cells_gdf: gpd.GeoDataFrame,
    origins_gdf: gpd.GeoDataFrame,
    max_dist_m: float = 300.0,
    metric_crs: str = "EPSG:32636",
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Alternative allocation: assign each cell centroid to nearest valid origin within `max_dist_m`."""
    pop_m = pop_cells_gdf.to_crs(metric_crs).copy()
    status_col = "origin_status" if "origin_status" in origins_gdf.columns else "status"
    valid_orig = origins_gdf[origins_gdf[status_col] == "valid"].to_crs(metric_crs).reset_index(drop=True)

    pop_by_origin: dict[str, float] = {str(oid): 0.0 for oid in origins_gdf["origin_id"]}
    unassigned = 0.0
    total_pop = float(pop_m["population"].sum())

    if valid_orig.empty:
        unassigned = total_pop
    else:
        tree = STRtree(valid_orig.geometry.to_list())
        for _, cell in pop_m.iterrows():
            c_pop = float(cell["population"])
            if c_pop <= 0:
                continue
            pt = cell.geometry.centroid
            ni = int(tree.nearest(pt))
            dist = float(pt.distance(valid_orig.geometry.iloc[ni]))
            if dist <= max_dist_m:
                oid = str(valid_orig["origin_id"].iloc[ni])
                pop_by_origin[oid] += c_pop
            else:
                unassigned += c_pop

    out_gdf = origins_gdf.copy()
    out_gdf["allocated_population"] = [round(pop_by_origin[str(oid)], 4) for oid in out_gdf["origin_id"]]
    allocated_valid = float(out_gdf.loc[out_gdf[status_col] == "valid", "allocated_population"].sum())
    summary = {
        "method": f"nearest_valid_origin_{int(max_dist_m)}m",
        "total_boundary_population": round(total_pop, 2),
        "allocated_to_valid_origins": round(allocated_valid, 2),
        "unassigned_population": round(unassigned, 2),
        "unassigned_pct": round(100.0 * unassigned / total_pop, 2) if total_pop > 0 else 0.0,
    }
    return out_gdf, summary
