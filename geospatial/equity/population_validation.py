"""Population raster validation and area-weighted boundary clipping."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.mask import mask
from shapely.geometry import box

from geospatial.config.loader import EquityConfig, StudyAreaConfig, get_project_root

logger = logging.getLogger(__name__)


def validate_and_clip_population(
    area: StudyAreaConfig,
    eq_cfg: EquityConfig,
    root: Path | None = None,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Validate WorldPop raster, clip with area-weighted partial cells, and save grids."""
    base = root or get_project_root()
    pop_src = eq_cfg.population_source
    raster_path = base / pop_src["raster_path"]
    if not raster_path.exists():
        raise FileNotFoundError(f"Population raster not found: {raster_path}")

    boundary_path = area.resolve_path(area.boundary_file_processed, base)
    if not boundary_path.exists():
        raise FileNotFoundError(f"Processed boundary not found for {area.id}: {boundary_path}")

    boundary_gdf = gpd.read_file(boundary_path)
    units = str(pop_src.get("units", "counts")).lower()
    if units != "counts":
        raise ValueError(f"Expected 'counts' (people per pixel) in population_source.units, got '{units}'")

    with rasterio.open(raster_path) as src:
        raster_crs = str(src.crs)
        nodata = src.nodata
        res_x, res_y = src.res
        b_in_raster = boundary_gdf.to_crs(src.crs)
        b_geom_raster = b_in_raster.geometry.union_all()

        # Clip with all_touched=True so partial boundary cells are captured for area-weighting
        arr, out_transform = mask(src, [b_geom_raster], crop=True, all_touched=True, filled=True)
        band_data = arr[int(pop_src.get("band", 1)) - 1]

    rows_n, cols_n = band_data.shape
    total_crop_cells = rows_n * cols_n
    nodata_mask = (band_data == nodata) | (~np.isfinite(band_data))
    negative_count = int(((~nodata_mask) & (band_data < 0)).sum())
    if negative_count > 0:
        raise ValueError(f"[{area.id}] Population raster contains {negative_count} negative values")

    # Vectorize valid non-nodata cells
    cell_geoms = []
    cell_ids = []
    raw_pops = []
    for r in range(rows_n):
        for c in range(cols_n):
            val = float(band_data[r, c])
            if nodata is not None and val == nodata:
                continue
            if not np.isfinite(val):
                continue
            x0, y0 = rasterio.transform.xy(out_transform, r, c, offset="ul")
            x1, y1 = rasterio.transform.xy(out_transform, r, c, offset="lr")
            cell_geoms.append(box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))
            cell_ids.append(f"{area.id}_cell_{r}_{c}")
            raw_pops.append(val)

    cells_gdf = gpd.GeoDataFrame(
        {"cell_id": cell_ids, "raw_cell_pop": raw_pops},
        geometry=cell_geoms,
        crs=raster_crs,
    )

    # Project to metric CRS for exact area-weighted partial-cell boundary clipping
    cells_m = cells_gdf.to_crs(area.crs.metric)
    b_geom_m = boundary_gdf.to_crs(area.crs.metric).geometry.union_all()
    full_areas_sqm = cells_m.geometry.area

    inter_geoms = []
    area_fracs = []
    clipped_pops = []
    keep_idx = []

    for idx, geom_m in enumerate(cells_m.geometry):
        inter = geom_m.intersection(b_geom_m)
        if inter.is_empty or inter.area <= 0:
            continue
        frac = min(max(float(inter.area / full_areas_sqm.iloc[idx]), 0.0), 1.0)
        keep_idx.append(idx)
        inter_geoms.append(inter)
        area_fracs.append(round(frac, 6))
        clipped_pops.append(float(cells_m["raw_cell_pop"].iloc[idx]) * frac)

    clipped_m = gpd.GeoDataFrame(
        {
            "cell_id": [cells_m["cell_id"].iloc[i] for i in keep_idx],
            "raw_cell_pop": [round(float(cells_m["raw_cell_pop"].iloc[i]), 4) for i in keep_idx],
            "area_fraction": area_fracs,
            "population": [round(p, 4) for p in clipped_pops],
            "cell_area_sqkm": [round(float(g.area / 1e6), 6) for g in inter_geoms],
        },
        geometry=inter_geoms,
        crs=area.crs.metric,
    )
    clipped_m["pop_density_per_sqkm"] = (
        clipped_m["population"] / clipped_m["cell_area_sqkm"].replace(0, np.nan)
    ).round(2)

    clipped_wgs = clipped_m.to_crs(area.crs.storage)

    # Save interim and processed population grids
    interim_dir = base / "data" / "interim" / "population"
    interim_dir.mkdir(parents=True, exist_ok=True)
    clipped_wgs.to_file(interim_dir / f"{area.id}_population_clipped.gpkg", driver="GPKG")

    proc_dir = base / "data" / "processed" / "population"
    proc_dir.mkdir(parents=True, exist_ok=True)
    clipped_wgs.to_file(proc_dir / f"{area.id}_population_grid.gpkg", driver="GPKG")

    partial_cells = int((clipped_m["area_fraction"] < 0.999).sum())
    total_pop = float(clipped_m["population"].sum())
    summary = {
        "study_area_id": area.id,
        "source_id": pop_src.get("id"),
        "reference_year": pop_src.get("reference_year"),
        "raster_crs": raster_crs,
        "raster_resolution_deg": [float(res_x), float(res_y)],
        "crop_cells_total": total_crop_cells,
        "valid_cells_inside_boundary": int(len(clipped_m)),
        "partial_boundary_cells": partial_cells,
        "nodata_cells_in_crop": int(nodata_mask.sum()),
        "nodata_pct_of_crop": round(100.0 * float(nodata_mask.sum()) / max(total_crop_cells, 1), 2),
        "negative_values_found": negative_count,
        "total_population_area_weighted": round(total_pop, 2),
        "total_population_unweighted_raw": round(float(clipped_m["raw_cell_pop"].sum()), 2),
        "mean_cell_population": round(float(clipped_m["population"].mean()), 2) if not clipped_m.empty else 0.0,
        "max_cell_population": round(float(clipped_m["population"].max()), 2) if not clipped_m.empty else 0.0,
        "mean_pop_density_per_sqkm": round(float(clipped_m["pop_density_per_sqkm"].mean()), 2) if not clipped_m.empty else 0.0,
    }
    logger.info(
        "[%s] Validated population: %.0f people across %d valid cells (%d partial cells)",
        area.id,
        total_pop,
        len(clipped_m),
        partial_cells,
    )
    return clipped_wgs, summary
