"""Administrative boundary extraction, verification, and preprocessing."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import osmnx as ox
import pandas as pd
from shapely.validation import make_valid

from geospatial.config.loader import StudyAreaConfig, get_project_root

logger = logging.getLogger(__name__)


@dataclass
class BoundaryVerificationResult:
    """Summary of boundary extraction and verification for a study area."""

    study_area_id: str
    name: str
    status: str
    admin_level: str
    admin_definition: str
    boundary_source: str
    retrieval_date_utc: str
    storage_crs: str
    metric_crs: str
    area_sqkm: float
    hdxcod_reference_area_sqkm: float | None
    osm_comparison_area_sqkm: float | None
    osm_iou_with_geoboundaries: float | None
    geometry_valid: bool
    geometry_repaired: bool
    raw_file: str
    processed_file: str
    notes: list[str]


def _load_hdx_adm2_reference(root: Path) -> pd.DataFrame | None:
    """Load HDX/CAPMAS ADM2 reference table if present."""
    xlsx_path = root / "data" / "external" / "egy_admin_boundaries.xlsx"
    if not xlsx_path.exists():
        logger.warning("HDX reference Excel not found at %s", xlsx_path)
        return None
    return pd.read_excel(xlsx_path, sheet_name="egy_admin2")


def _query_osm_boundary(
    queries: list[str],
    storage_crs: str,
    metric_crs: str,
) -> tuple[gpd.GeoDataFrame | None, str | None]:
    """Query Nominatim via OSMnx for administrative boundary comparison."""
    for query in queries:
        try:
            gdf = ox.geocode_to_gdf(query)
            if not gdf.empty and gdf.geometry.iloc[0].geom_type in {"Polygon", "MultiPolygon"}:
                gdf = gdf.to_crs(storage_crs)
                area_km2 = float(gdf.to_crs(metric_crs).geometry.area.sum() / 1e6)
                logger.info("OSM boundary '%s' matched (%s, %.2f km2)", query, gdf.geometry.iloc[0].geom_type, area_km2)
                return gdf, query
        except Exception as exc:  # noqa: BLE001
            logger.debug("OSM geocode query '%s' failed: %s", query, exc)
    return None, None


def verify_and_process_boundary(
    area: StudyAreaConfig,
    root: Path | None = None,
    check_osm: bool = True,
) -> BoundaryVerificationResult:
    """Extract, validate, compare, and save raw and processed boundaries for a study area."""
    base = root or get_project_root()
    source_path = area.resolve_path(area.source_file, base)
    if not source_path.exists():
        raise FileNotFoundError(f"Boundary source file not found: {source_path}")

    notes: list[str] = []
    gdf_all = gpd.read_file(source_path)
    if gdf_all.crs is None:
        gdf_all = gdf_all.set_crs(area.crs.storage)
    else:
        gdf_all = gdf_all.to_crs(area.crs.storage)

    matched = gdf_all[gdf_all["shapeName"].isin(area.source_shape_names)].copy()
    if matched.empty:
        raise ValueError(
            f"No polygons matched {area.source_shape_names} in {source_path}"
        )

    missing_names = set(area.source_shape_names) - set(matched["shapeName"])
    if missing_names:
        raise ValueError(f"Missing expected shapeNames for {area.id}: {sorted(missing_names)}")

    # Cross-reference HDX/CAPMAS ADM2 table
    hdx_ref_area: float | None = None
    hdx_df = _load_hdx_adm2_reference(base)
    if hdx_df is not None and area.source_pcodes:
        hdx_sub = hdx_df[hdx_df["adm2_pcode"].isin(area.source_pcodes)]
        if not hdx_sub.empty:
            hdx_ref_area = float(hdx_sub["area_sqkm"].sum())
            notes.append(
                f"Matched HDX/CAPMAS ADM2 P-codes {area.source_pcodes} "
                f"(reference area: {hdx_ref_area:.2f} km2)."
            )
        else:
            notes.append(f"P-codes {area.source_pcodes} not found in HDX reference.")

    # Save raw extracted polygons
    raw_gpkg = area.resolve_path(area.boundary_file_raw, base)
    raw_gpkg.parent.mkdir(parents=True, exist_ok=True)
    matched["study_area_id"] = area.id
    matched.to_file(raw_gpkg, driver="GPKG")

    # Validate and repair geometries if necessary
    repaired = False
    fixed_geoms = []
    for geom in matched.geometry:
        if geom is None or geom.is_empty:
            raise ValueError(f"Empty geometry encountered in raw boundary for {area.id}")
        if not geom.is_valid:
            logger.warning("Invalid geometry in %s; applying make_valid()", area.id)
            geom = make_valid(geom)
            repaired = True
        fixed_geoms.append(geom)
    matched["geometry"] = fixed_geoms

    # Dissolve into a single study area boundary
    dissolved_geom = matched.geometry.union_all()
    if not dissolved_geom.is_valid:
        dissolved_geom = make_valid(dissolved_geom)
        repaired = True

    processed_gdf = gpd.GeoDataFrame(
        [
            {
                "study_area_id": area.id,
                "name": area.name,
                "arabic_name": area.arabic_name,
                "governorate": area.governorate,
                "country": area.country,
                "admin_level": area.admin_level,
                "admin_definition": area.admin_definition,
                "boundary_source": area.boundary_source,
                "source_pcodes": ",".join(area.source_pcodes),
                "geometry": dissolved_geom,
            }
        ],
        crs=area.crs.storage,
    )

    area_sqkm = float(processed_gdf.to_crs(area.crs.metric).geometry.area.iloc[0] / 1e6)
    processed_gdf["area_sqkm"] = round(area_sqkm, 4)

    # Optional OSM administrative boundary cross-check
    osm_area_sqkm: float | None = None
    osm_iou: float | None = None
    if check_osm and area.osm_place_queries:
        osm_gdf, matched_query = _query_osm_boundary(
            area.osm_place_queries, area.crs.storage, area.crs.metric
        )
        if osm_gdf is not None:
            osm_metric = osm_gdf.to_crs(area.crs.metric).geometry.iloc[0]
            gb_metric = processed_gdf.to_crs(area.crs.metric).geometry.iloc[0]
            osm_area_sqkm = float(osm_metric.area / 1e6)
            inter = gb_metric.intersection(osm_metric).area
            union = gb_metric.union(osm_metric).area
            osm_iou = float(inter / union) if union > 0 else 0.0
            notes.append(
                f"OSM comparison ('{matched_query}'): {osm_area_sqkm:.2f} km2, "
                f"IoU={osm_iou:.3f} vs geoBoundaries ({area_sqkm:.2f} km2)."
            )
            # Save OSM comparison boundary in raw/boundaries for transparency
            osm_comp_path = raw_gpkg.parent / f"{area.id}_osm_comparison.geojson"
            osm_gdf.to_file(osm_comp_path, driver="GeoJSON")
        else:
            notes.append("No polygon OSM administrative boundary matched via Nominatim.")

    # Save the processed boundary in the format configured for this area (one canonical
    # file: the tracked GeoJSON), so readers never depend on a duplicate copy.
    proc_path = area.resolve_path(area.boundary_file_processed, base)
    proc_path.parent.mkdir(parents=True, exist_ok=True)
    driver = "GeoJSON" if proc_path.suffix.lower() in {".geojson", ".json"} else "GPKG"
    processed_gdf.to_file(proc_path, driver=driver)

    retrieval_date = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    result = BoundaryVerificationResult(
        study_area_id=area.id,
        name=area.name,
        status="verified",
        admin_level=area.admin_level,
        admin_definition=area.admin_definition,
        boundary_source=area.boundary_source,
        retrieval_date_utc=retrieval_date,
        storage_crs=area.crs.storage,
        metric_crs=area.crs.metric,
        area_sqkm=round(area_sqkm, 4),
        hdxcod_reference_area_sqkm=round(hdx_ref_area, 4) if hdx_ref_area is not None else None,
        osm_comparison_area_sqkm=round(osm_area_sqkm, 4) if osm_area_sqkm is not None else None,
        osm_iou_with_geoboundaries=round(osm_iou, 4) if osm_iou is not None else None,
        geometry_valid=bool(processed_gdf.geometry.is_valid.all()),
        geometry_repaired=repaired,
        raw_file=str(raw_gpkg.relative_to(base)).replace("\\", "/"),
        processed_file=str(proc_path.relative_to(base)).replace("\\", "/"),
        notes=notes,
    )

    meta_path = proc_path.parent / f"{area.id}_metadata.json"
    with meta_path.open("w", encoding="utf-8") as f:
        json.dump(asdict(result), f, indent=2, ensure_ascii=False)

    logger.info(
        "Verified boundary for %s: %.2f km2 (valid=%s, saved=%s)",
        area.id,
        area_sqkm,
        result.geometry_valid,
        proc_path,
    )
    return result
