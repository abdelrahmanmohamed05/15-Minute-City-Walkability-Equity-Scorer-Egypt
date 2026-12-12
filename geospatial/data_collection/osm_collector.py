"""OpenStreetMap pedestrian road network and POI collection pipeline."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

import geopandas as gpd
import networkx as nx
import osmnx as ox
import pandas as pd
import requests

from geospatial.config.loader import OSMTagConfig, StudyAreaConfig, get_project_root
from geospatial.preprocessing.validation import (
    ValidationReport,
    check_network_connectivity,
    compute_physical_road_metrics,
    compute_tag_completeness,
    deduplicate_pois_by_osm_id,
    deduplicate_pois_spatially,
    validate_and_clean_geometries,
)

logger = logging.getLogger(__name__)


def _stringify_list_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Convert list/dict cell values to JSON/pipe strings for GeoPackage compatibility."""
    out = df.copy()
    for col in out.columns:
        if col == "geometry":
            continue
        if out[col].dtype == object:
            out[col] = out[col].apply(
                lambda v: "|".join(map(str, v))
                if isinstance(v, (list, tuple, set))
                else (json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v)
            )
    return out


def classify_poi_row(
    row: pd.Series,
    poi_categories: dict[str, dict[str, Any]],
) -> tuple[str | None, str | None]:
    """Match an OSM feature row to the first configured (category, subcategory)."""
    for cat_name, cat_cfg in poi_categories.items():
        for sub_name, tag_rules in cat_cfg.get("subcategories", {}).items():
            for osm_key, allowed_vals in tag_rules.items():
                val = row.get(osm_key)
                if val is None or (isinstance(val, float) and pd.isna(val)):
                    continue
                val_str = str(val).strip().lower()
                # Handle semicolon-delimited multi-values in OSM
                parts = {p.strip() for p in val_str.split(";")}
                if parts & {v.lower() for v in allowed_vals}:
                    return cat_name, sub_name
    return None, None


T = TypeVar("T")


OVERPASS_ENDPOINTS = [
    "https://z.overpass-api.de/api",
    "https://overpass-api.de/api",
    "https://lz4.overpass-api.de/api",
]


def _retry_overpass(fn: Callable[[], T], label: str, attempts: int = 3, delay_s: float = 3.0) -> T:
    """Retry transient Overpass HTTP/chunked/timeout errors across mirrors while preserving cache."""
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        ox.settings.overpass_url = OVERPASS_ENDPOINTS[(attempt - 1) % len(OVERPASS_ENDPOINTS)]
        try:
            return fn()
        except ox._errors.InsufficientResponseError as exc:
            if "runtime error" not in str(exc).lower():
                raise
            last_exc = exc
            logger.warning("%s runtime error on %s (attempt %d/%d): %s", label, ox.settings.overpass_url, attempt, attempts, exc)
            if attempt < attempts:
                time.sleep(delay_s * attempt)
        except (requests.exceptions.RequestException, TimeoutError, ox._errors.ResponseStatusCodeError) as exc:
            last_exc = exc
            logger.warning("%s failed on %s (attempt %d/%d): %s", label, ox.settings.overpass_url, attempt, attempts, exc)
            if attempt < attempts:
                time.sleep(delay_s * attempt)
    assert last_exc is not None
    raise last_exc


def _overpass_query_polygon(boundary_geom: Any) -> Any:
    """Return a vertex-reduced outer polygon for Overpass to avoid HTTP 413 errors."""
    # Buffer slightly (~20m) before simplifying (~10m) so no boundary-edge features are lost,
    # then clip results strictly to the exact verified boundary_geom afterward.
    return boundary_geom.buffer(0.0002).simplify(0.0001, preserve_topology=True)


def configure_osmnx_tags(tag_cfg: OSMTagConfig) -> None:
    """Register useful_edge_tags and useful_node_tags from config without dropping OSMnx defaults."""
    net_cfg = tag_cfg.pedestrian_network
    way_tags = list(ox.settings.useful_tags_way)
    for t in net_cfg.get("useful_edge_tags", []):
        if t not in way_tags:
            way_tags.append(t)
    node_tags = list(ox.settings.useful_tags_node)
    for t in net_cfg.get("useful_node_tags", []):
        if t not in node_tags:
            node_tags.append(t)
    ox.settings.useful_tags_way = way_tags
    ox.settings.useful_tags_node = node_tags


def _rebuild_graph_from_local_cache(
    boundary_geom: Any,
    cache_dir: Path,
    simplify: bool = True,
    truncate_by_edge: bool = True,
) -> nx.MultiDiGraph | None:
    """Reconstruct a study-area pedestrian graph offline from cached Overpass JSON files."""
    if not cache_dir.exists():
        return None
    road_jsons: list[dict[str, Any]] = []
    for f in sorted(cache_dir.glob("*.json"), key=lambda p: p.stat().st_size, reverse=True):
        if f.stat().st_size < 50_000:
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        els = data.get("elements", [])
        if any(e.get("type") == "way" and "highway" in e.get("tags", {}) for e in els):
            road_jsons.append(data)
    if not road_jsons:
        return None

    # Create graph from all cached highway Overpass responses, then simplify & clip to exact boundary
    graph = ox.graph._create_graph(road_jsons, bidirectional=True)
    if simplify:
        graph = ox.simplify_graph(graph)
    graph = ox.truncate.truncate_graph_polygon(graph, boundary_geom, truncate_by_edge=truncate_by_edge)
    return graph


def collect_pedestrian_network(
    area: StudyAreaConfig,
    boundary_geom: Any,
    tag_cfg: OSMTagConfig,
    root: Path,
    report: ValidationReport,
    rebuild_from_cache: bool = False,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, gpd.GeoDataFrame, dict[str, Any]]:
    """Download (or rebuild from cache), validate, and save pedestrian road network."""
    net_cfg = tag_cfg.pedestrian_network
    configure_osmnx_tags(tag_cfg)
    ox.settings.use_cache = True
    ox.settings.log_console = False
    ox.settings.overpass_rate_limit = False
    ox.settings.requests_timeout = 180
    ox.settings.max_query_area_size = 50_000_000  # 50 km2 per sub-tile (matches cached Overpass queries)

    raw_dir = root / "data" / "raw" / "osm" / area.id / "roads"
    raw_dir.mkdir(parents=True, exist_ok=True)
    proc_dir = root / "data" / "processed" / "roads"
    proc_dir.mkdir(parents=True, exist_ok=True)
    proc_gpkg = proc_dir / f"{area.id}_roads.gpkg"
    proc_graphml = proc_dir / f"{area.id}_walk.graphml"

    if not rebuild_from_cache and proc_gpkg.exists() and proc_graphml.exists():
        logger.info("[%s] Reusing existing processed pedestrian network at %s", area.id, proc_gpkg)
        nodes_clean = gpd.read_file(proc_gpkg, layer="nodes")
        edges_clean = gpd.read_file(proc_gpkg, layer="edges")
        graph = ox.load_graphml(proc_graphml)
        b_area = float(gpd.GeoSeries([boundary_geom], crs=area.crs.storage).to_crs(area.crs.metric).area.iloc[0] / 1e6)
        phys_metrics = compute_physical_road_metrics(graph, b_area, area.crs.metric)
        conn_stats = check_network_connectivity(graph)
        report.road_network_checks = {
            "nodes_validation": {"input_count": len(nodes_clean), "output_count": len(nodes_clean), "reused_existing": True},
            "edges_validation": {"input_count": len(edges_clean), "output_count": len(edges_clean), "reused_existing": True},
            "connectivity": conn_stats,
            "physical_metrics": phys_metrics,
            "custom_filter": net_cfg.get("custom_filter"),
        }
        meta = {
            "nodes_count": len(nodes_clean),
            "edges_count": len(edges_clean),
            **phys_metrics,
            "raw_gpkg": str((raw_dir / f"{area.id}_roads_raw.gpkg").relative_to(root)).replace("\\", "/"),
            "processed_gpkg": str(proc_gpkg.relative_to(root)).replace("\\", "/"),
        }
        return nodes_clean, edges_clean, meta

    query_poly = _overpass_query_polygon(boundary_geom)
    logger.info("[%s] Building pedestrian network (use_cache=True, registered useful_tags_way/node)...", area.id)

    graph = None
    if rebuild_from_cache:
        graph = _rebuild_graph_from_local_cache(
            boundary_geom=boundary_geom,
            cache_dir=root / "cache",
            simplify=net_cfg.get("simplify", True),
            truncate_by_edge=net_cfg.get("truncate_by_edge", True),
        )
        if graph is not None and graph.number_of_edges() > 0:
            logger.info(
                "[%s] Rebuilt pedestrian network offline from local cache (%d nodes, %d edges)",
                area.id,
                graph.number_of_nodes(),
                graph.number_of_edges(),
            )
        else:
            graph = None

    if graph is None and rebuild_from_cache:
        # No Overpass JSON cache: rebuild from the raw GraphML preserved in data/raw.
        # It is the same graph the processed artifacts were derived from, so this
        # regenerates identical node/edge sets without touching the network itself.
        preserved = raw_dir / f"{area.id}_walk_raw.graphml"
        if preserved.exists():
            graph = ox.load_graphml(preserved)
            logger.info(
                "[%s] Rebuilt pedestrian network offline from preserved raw GraphML (%d nodes, %d edges)",
                area.id,
                graph.number_of_nodes(),
                graph.number_of_edges(),
            )

    if graph is None:
        graph = _retry_overpass(
            lambda: ox.graph_from_polygon(
                query_poly,
                network_type=net_cfg.get("network_type", "walk"),
                simplify=net_cfg.get("simplify", True),
                retain_all=net_cfg.get("retain_all", True),
                truncate_by_edge=net_cfg.get("truncate_by_edge", True),
                custom_filter=net_cfg.get("custom_filter"),
            ),
            label=f"[{area.id}] Pedestrian network Overpass query",
        )
    graph = ox.truncate.truncate_graph_polygon(
        graph,
        boundary_geom,
        truncate_by_edge=net_cfg.get("truncate_by_edge", True),
    )

    # Preserve original raw files untouched if they already exist
    raw_graphml = raw_dir / f"{area.id}_walk_raw.graphml"
    raw_gpkg = raw_dir / f"{area.id}_roads_raw.gpkg"
    if not raw_graphml.exists():
        ox.save_graphml(graph, filepath=raw_graphml)

    nodes_gdf, edges_gdf = ox.graph_to_gdfs(graph, nodes=True, edges=True)
    nodes_gdf = nodes_gdf.reset_index()
    edges_gdf = edges_gdf.reset_index()

    nodes_gdf_raw = _stringify_list_columns(nodes_gdf)
    edges_gdf_raw = _stringify_list_columns(edges_gdf)
    if not raw_gpkg.exists():
        nodes_gdf_raw.to_file(raw_gpkg, layer="nodes", driver="GPKG")
        edges_gdf_raw.to_file(raw_gpkg, layer="edges", driver="GPKG")

    # Validate & clean geometries
    nodes_clean, node_stats, node_removals = validate_and_clean_geometries(
        nodes_gdf_raw,
        dataset_name="road_nodes",
        expected_geom_types={"Point"},
        expected_crs=area.crs.storage,
        id_column="osmid",
    )
    edges_clean, edge_stats, edge_removals = validate_and_clean_geometries(
        edges_gdf_raw,
        dataset_name="road_edges",
        expected_geom_types={"LineString", "MultiLineString"},
        expected_crs=area.crs.storage,
        id_column="osmid",
    )

    # Compute metric length in meters
    edges_clean["length_m"] = edges_clean.to_crs(area.crs.metric).geometry.length.round(3)

    # Connectivity and physical road metrics
    b_area = float(gpd.GeoSeries([boundary_geom], crs=area.crs.storage).to_crs(area.crs.metric).area.iloc[0] / 1e6)
    phys_metrics = compute_physical_road_metrics(graph, b_area, area.crs.metric)
    conn_stats = check_network_connectivity(graph)
    if conn_stats["weakly_connected_components"] > 1:
        report.warnings.append(
            f"Road network has {conn_stats['weakly_connected_components']} connected components "
            f"(largest covers {conn_stats['largest_component_node_pct']}% of nodes)."
        )

    report.road_network_checks = {
        "nodes_validation": node_stats,
        "edges_validation": edge_stats,
        "connectivity": conn_stats,
        "physical_metrics": phys_metrics,
        "custom_filter": net_cfg.get("custom_filter"),
    }
    report.removals.extend(
        {"dataset": r.dataset, "record_id": r.record_id, "reason": r.reason, "details": r.details}
        for r in (node_removals + edge_removals)
    )

    # Save processed network (MultiDiGraph preserved for routing)
    nodes_clean.to_file(proc_gpkg, layer="nodes", driver="GPKG")
    edges_clean.to_file(proc_gpkg, layer="edges", driver="GPKG")
    ox.save_graphml(graph, filepath=proc_graphml)

    meta = {
        "nodes_count": len(nodes_clean),
        "edges_count": len(edges_clean),
        **phys_metrics,
        "raw_gpkg": str(raw_gpkg.relative_to(root)).replace("\\", "/"),
        "processed_gpkg": str(proc_gpkg.relative_to(root)).replace("\\", "/"),
    }
    logger.info(
        "[%s] Pedestrian network saved: %d nodes, %d directed edges, %d physical segments (%.2f km physical)",
        area.id,
        meta["nodes_count"],
        meta["edges_count"],
        meta["physical_segment_count"],
        meta["physical_length_km"],
    )
    return nodes_clean, edges_clean, meta


def _save_poi_dedup_audit(
    area_id: str,
    raw_count: int,
    unclassified_count: int,
    dup_id_count: int,
    dup_spatial_count: int,
    gdf_dedup: gpd.GeoDataFrame,
    removals: list[Any],
    candidates: list[dict[str, Any]],
    reports_dir: Path,
) -> None:
    """Write detailed JSON and Markdown POI deduplication audit reports."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    audit = {
        "study_area_id": area_id,
        "original_raw_count": raw_count,
        "unclassified_removed": unclassified_count,
        "duplicate_osm_id_removed": dup_id_count,
        "confirmed_same_name_duplicates_removed": dup_spatial_count,
        "retained_count": len(gdf_dedup),
        "duplicate_candidates_flagged": len(candidates),
        "retained_by_category": gdf_dedup["category"].value_counts().to_dict() if not gdf_dedup.empty else {},
        "removals": [
            {"record_id": r.record_id, "reason": r.reason, "details": r.details}
            for r in removals
        ],
        "candidates": candidates,
    }
    json_path = reports_dir / f"{area_id}_poi_dedup_audit.json"
    json_path.write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        f"# POI Deduplication Audit: `{area_id}`",
        "",
        f"- **Original Raw Records**: {raw_count:,}",
        f"- **Unclassified Removed**: {unclassified_count:,}",
        f"- **Duplicate OSM IDs Removed**: {dup_id_count:,}",
        f"- **Confirmed Same-Name Duplicates Removed**: {dup_spatial_count:,}",
        f"- **Retained Records**: {len(gdf_dedup):,}",
        f"- **Potential Duplicate Candidates Flagged (Preserved)**: {len(candidates):,}",
        "",
        "## Retained Counts by Category",
    ]
    for cat, cnt in audit["retained_by_category"].items():
        lines.append(f"- **{cat}**: {cnt:,}")
    lines.extend(["", f"## Confirmed Removals ({len(removals)})"])
    if not removals:
        lines.append("- None.")
    else:
        for r in removals:
            lines.append(f"- `{r.record_id}` | `{r.reason}` | {r.details}")
    lines.extend(["", f"## Flagged Duplicate Candidates ({len(candidates)})"])
    if not candidates:
        lines.append("- None.")
    else:
        for c in candidates[:50]:
            lines.append(
                f"- `{c['candidate_id']}` vs `{c['reference_id']}` "
                f"({c['category']}/{c['subcategory']}, {c['distance_m']} m, {c['candidate_type']})"
            )
        if len(candidates) > 50:
            lines.append(f"- ... and {len(candidates) - 50} more (see JSON audit).")
    lines.append("")
    (reports_dir / f"{area_id}_poi_dedup_audit.md").write_text("\n".join(lines), encoding="utf-8")


BOUNDARY_RULE_ID = "poi_centroid_inside_verified_boundary"


def _apply_official_boundary_rule(
    df: pd.DataFrame,
    area: StudyAreaConfig,
    root: Path,
    report: ValidationReport | None = None,
    boundary_geom: Any | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Keep only POIs whose centroid falls inside the verified boundary polygon.

    Official boundary rule: a feature that merely straddles the edge (for example a
    large school whose centroid sits a few tens of metres outside the district) is
    excluded from the official result. Every exclusion is recorded with its
    footprint geometry so the decision stays auditable and can be re-included in a
    documented sensitivity run. Centroids and distances are measured in the area's
    metric CRS, so no geographic-CRS centroid is computed.
    """
    if df.empty:
        return df, {
            "boundary_rule": BOUNDARY_RULE_ID,
            "boundary_rule_excluded_count": 0,
            "boundary_rule_excluded": [],
        }

    if boundary_geom is None:
        boundary_path = area.resolve_path(area.boundary_file_processed, root)
        boundary_geom = (
            gpd.read_file(boundary_path).to_crs(area.crs.storage).geometry.union_all()
        )

    geoms_m = gpd.GeoSeries(df.geometry.values, index=df.index, crs=area.crs.storage).to_crs(
        area.crs.metric
    )
    boundary_m = gpd.GeoSeries([boundary_geom], crs=area.crs.storage).to_crs(
        area.crs.metric
    ).iloc[0]
    centroids_m = geoms_m.centroid
    inside = centroids_m.within(boundary_m).to_numpy()

    excluded: list[dict[str, Any]] = []
    for idx in df.index[~inside]:
        geom_m = geoms_m.loc[idx]
        is_polygon = geom_m.geom_type in {"Polygon", "MultiPolygon"}
        footprint_sqm = float(geom_m.area) if is_polygon else None
        inside_pct = None
        if footprint_sqm:
            overlap = geom_m.intersection(boundary_m)
            inside_pct = round(100.0 * float(overlap.area) / footprint_sqm, 1)
        record = {
            "osm_uid": str(df.at[idx, "osm_uid"]),
            "element_type": str(df.at[idx, "element_type"]),
            "osmid": str(df.at[idx, "osmid"]),
            "name": None if pd.isna(df.at[idx, "name"]) else str(df.at[idx, "name"]),
            "centroid_distance_outside_m": round(float(centroids_m.loc[idx].distance(boundary_m)), 1),
            "footprint_area_sqm": round(footprint_sqm, 1) if footprint_sqm else None,
            "footprint_inside_pct": inside_pct,
        }
        excluded.append(record)
        if report is not None:
            report.removals.append(
                {
                    "dataset": "pois",
                    "record_id": record["osm_uid"],
                    "reason": "outside_boundary_centroid",
                    "details": (
                        f"name={record['name']}; centroid {record['centroid_distance_outside_m']} m "
                        f"outside boundary; {record['footprint_inside_pct']}% of footprint inside"
                    ),
                }
            )

    diagnostics = {
        "boundary_rule": BOUNDARY_RULE_ID,
        "boundary_rule_description": (
            "A POI is included when its centroid falls inside the verified boundary "
            "polygon. Edge-straddling footprints with an outside centroid are excluded "
            "from the official result and listed under boundary_rule_excluded."
        ),
        "boundary_rule_excluded_count": len(excluded),
        "boundary_rule_excluded": excluded,
    }
    if excluded:
        logger.info(
            "[%s] Boundary rule excluded %d straddling POI(s): %s",
            area.id,
            len(excluded),
            ", ".join(f"{e['osm_uid']} ({e['name']})" for e in excluded),
        )
    return df[inside].copy(), diagnostics


def _process_raw_pois_dataframe(
    df: pd.DataFrame,
    area: StudyAreaConfig,
    tag_cfg: OSMTagConfig,
    root: Path,
    report: ValidationReport,
    boundary_geom: Any | None = None,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Categorize, validate, conservatively deduplicate, and save POIs from a raw DataFrame."""
    if "element" in df.columns and "id" in df.columns:
        df = df.rename(columns={"element": "element_type", "id": "osmid"})
    df["osm_uid"] = df["element_type"].astype(str) + "/" + df["osmid"].astype(str)
    df["source_geom_type"] = df.geometry.geom_type

    raw_feature_count = int(len(df))
    df, boundary_rule_meta = _apply_official_boundary_rule(
        df, area, root, report=report, boundary_geom=boundary_geom
    )

    cats, subcats = [], []
    for _, row in df.iterrows():
        c, sc = classify_poi_row(row, tag_cfg.poi_categories)
        cats.append(c)
        subcats.append(sc)
    df["category"] = cats
    df["subcategory"] = subcats

    unclassified_mask = df["category"].isna()
    unclassified_count = int(unclassified_mask.sum())
    if unclassified_count > 0:
        for _, row in df[unclassified_mask].iterrows():
            report.removals.append(
                {
                    "dataset": "pois",
                    "record_id": str(row.get("osm_uid")),
                    "reason": "unmatched_poi_category",
                    "details": f"name={row.get('name')}",
                }
            )
    df = df[~unclassified_mask].copy()

    preserve_cols = [
        "osm_uid", "element_type", "osmid", "category", "subcategory", "source_geom_type",
        "name", "name:ar", "name:en", "amenity", "healthcare", "shop", "leisure",
        "highway", "public_transport", "railway", "addr:street", "opening_hours", "geometry",
    ]
    for col in preserve_cols:
        if col not in df.columns:
            df[col] = None

    gdf = gpd.GeoDataFrame(df[preserve_cols], geometry="geometry", crs=area.crs.storage)
    gdf = _stringify_list_columns(gdf)

    gdf_valid, geom_stats, geom_removals = validate_and_clean_geometries(
        gdf,
        dataset_name="pois",
        expected_geom_types={"Point", "Polygon", "MultiPolygon", "LineString", "MultiLineString"},
        expected_crs=area.crs.storage,
        id_column="osm_uid",
    )

    metric_geom = gdf_valid.to_crs(area.crs.metric).geometry
    gdf_valid["footprint_area_sqm"] = [
        round(float(g.area), 2) if g.geom_type in {"Polygon", "MultiPolygon"} else None
        for g in metric_geom
    ]
    gdf_points = gdf_valid.copy()
    gdf_points["geometry"] = gdf_valid.to_crs(area.crs.metric).geometry.centroid.to_crs(area.crs.storage)

    gdf_no_dup_id, dup_id_count, dup_id_removals = deduplicate_pois_by_osm_id(gdf_points, id_col="osm_uid")
    cat_distances = {
        k: float(v.get("dedup_distance_m", 30.0))
        for k, v in tag_cfg.poi_categories.items()
    }
    gdf_dedup, dup_spatial_count, dup_spatial_removals, candidates = deduplicate_pois_spatially(
        gdf_no_dup_id,
        metric_crs=area.crs.metric,
        category_distances_m=cat_distances,
    )
    gdf_dedup["study_area_id"] = area.id

    all_removals = geom_removals + dup_id_removals + dup_spatial_removals
    report.removals.extend(
        {"dataset": r.dataset, "record_id": r.record_id, "reason": r.reason, "details": r.details}
        for r in all_removals
    )
    report.poi_checks = {
        "raw_feature_count": len(df) + unclassified_count,
        "unclassified_removed": unclassified_count,
        "geometry_validation": geom_stats,
        "duplicate_osm_id_removed": dup_id_count,
        "confirmed_same_name_duplicates_removed": dup_spatial_count,
        "duplicate_candidates_flagged": len(candidates),
        "final_poi_count": len(gdf_dedup),
        "counts_by_category": gdf_dedup["category"].value_counts().to_dict(),
    }

    _save_poi_dedup_audit(
        area_id=area.id,
        raw_count=len(df) + unclassified_count,
        unclassified_count=unclassified_count,
        dup_id_count=dup_id_count,
        dup_spatial_count=dup_spatial_count,
        gdf_dedup=gdf_dedup,
        removals=all_removals,
        candidates=candidates,
        reports_dir=root / "data" / "reports" / "quality",
    )

    proc_dir = root / "data" / "processed" / "pois"
    proc_dir.mkdir(parents=True, exist_ok=True)
    proc_gpkg = proc_dir / f"{area.id}_pois.gpkg"
    gdf_dedup.to_file(proc_gpkg, driver="GPKG")
    gdf_dedup.to_file(proc_gpkg.with_suffix(".geojson"), driver="GeoJSON")

    raw_pois_gpkg = root / "data" / "raw" / "osm" / area.id / "pois" / f"{area.id}_pois_raw.gpkg"
    meta = {
        "total_raw": len(df) + unclassified_count,
        "total_raw_boundary_intersecting": raw_feature_count,
        **boundary_rule_meta,
        "total_processed": len(gdf_dedup),
        "duplicate_candidates_flagged": len(candidates),
        "raw_gpkg": str(raw_pois_gpkg.relative_to(root)).replace("\\", "/"),
        "processed_gpkg": str(proc_gpkg.relative_to(root)).replace("\\", "/"),
    }
    logger.info(
        "[%s] POIs saved: %d processed (from %d raw, %d confirmed dups removed, %d candidates flagged)",
        area.id,
        meta["total_processed"],
        meta["total_raw"],
        dup_spatial_count,
        len(candidates),
    )
    return gdf_dedup, meta


def collect_pois(
    area: StudyAreaConfig,
    boundary_geom: Any,
    tag_cfg: OSMTagConfig,
    root: Path,
    report: ValidationReport,
    reprocess_from_raw: bool = False,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Download (or reprocess from existing raw GPKG), categorize, deduplicate, and save POIs."""
    raw_dir = root / "data" / "raw" / "osm" / area.id / "pois"
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_pois_gpkg = raw_dir / f"{area.id}_pois_raw.gpkg"

    if reprocess_from_raw and raw_pois_gpkg.exists():
        logger.info("[%s] Reprocessing POIs from preserved raw file %s", area.id, raw_pois_gpkg)
        df = gpd.read_file(raw_pois_gpkg)
        return _process_raw_pois_dataframe(df, area, tag_cfg, root, report)

    bbox = boundary_geom.bounds  # (west, south, east, north) for OSMnx >= 2.0
    category_frames: list[pd.DataFrame] = []

    for cat_name, cat_cfg in tag_cfg.poi_categories.items():
        cat_tags: dict[str, set[str]] = {}
        for sub_tags in cat_cfg.get("subcategories", {}).values():
            for key, values in sub_tags.items():
                cat_tags.setdefault(key, set()).update(values)
        tag_dict = {k: sorted(v) for k, v in cat_tags.items()}
        logger.info("[%s] Downloading POIs for category '%s'...", area.id, cat_name)
        try:
            part = _retry_overpass(
                lambda td=tag_dict: ox.features_from_bbox(bbox=bbox, tags=td),
                label=f"[{area.id}] POI query '{cat_name}'",
            )
            if not part.empty:
                # Bounding-box results are clipped to the boundary footprint here; the
                # official centroid-inside rule is applied once, on the raw archive, in
                # ``_process_raw_pois_dataframe`` so that edge-straddling features stay
                # retrievable for sensitivity analysis.
                part = part[part.geometry.intersects(boundary_geom)].copy()
                if not part.empty:
                    category_frames.append(part.reset_index())
        except Exception as exc:  # noqa: BLE001
            logger.warning("[%s] Category '%s' returned no features or error: %s", area.id, cat_name, exc)

    if not category_frames:
        logger.warning("[%s] No POI features returned from OSM.", area.id)
        empty_gdf = gpd.GeoDataFrame(
            columns=["osm_uid", "element_type", "osmid", "category", "subcategory", "name", "geometry"],
            crs=area.crs.storage,
        )
        return empty_gdf, {"total_raw": 0, "total_processed": 0}

    df = pd.concat(category_frames, ignore_index=True)
    if "element" in df.columns and "id" in df.columns:
        df = df.rename(columns={"element": "element_type", "id": "osmid"})
    df = gpd.GeoDataFrame(df, geometry="geometry", crs=area.crs.storage)
    # The raw archive keeps every boundary-intersecting feature (including
    # edge-straddling footprints the official rule drops) so a re-processing run and a
    # documented sensitivity variant remain reproducible from this file alone.
    _stringify_list_columns(df).to_file(raw_pois_gpkg, driver="GPKG")

    return _process_raw_pois_dataframe(
        df, area, tag_cfg, root, report, boundary_geom=boundary_geom
    )


def _probe_overpass_vintage(overpass_url: str) -> dict[str, Any]:
    """Record which Overpass mirror served the collection and its OSM data vintage."""
    interpreter = overpass_url.rstrip("/") + "/interpreter"
    probe = "[out:json][timeout:25];\nnode(1);\nout count;"
    try:
        resp = requests.post(
            interpreter,
            data={"data": probe},
            headers={"User-Agent": "15-minute-city-walkability-egypt/1.0 (academic research)"},
            timeout=120,
        )
        payload = resp.json()
        return {
            "endpoint": overpass_url,
            "interpreter": interpreter,
            "timestamp_osm_base": (payload.get("osm3s") or {}).get("timestamp_osm_base"),
        }
    except Exception as exc:  # noqa: BLE001
        return {"endpoint": overpass_url, "interpreter": interpreter, "error": f"{type(exc).__name__}: {exc}"[:200]}


def collect_study_area_osm(
    area: StudyAreaConfig,
    tag_cfg: OSMTagConfig,
    root: Path | None = None,
    rebuild_roads_from_cache: bool = False,
    reprocess_pois_from_raw: bool = False,
) -> dict[str, Any]:
    """Run full OSM collection and validation for a single verified study area."""
    base = root or get_project_root()
    boundary_path = area.resolve_path(area.boundary_file_processed, base)
    if not boundary_path.exists():
        raise FileNotFoundError(
            f"Processed boundary not found for {area.id}: {boundary_path}. Run boundary verification first."
        )

    boundary_gdf = gpd.read_file(boundary_path)
    report = ValidationReport(study_area_id=area.id)

    boundary_clean, b_stats, b_removals = validate_and_clean_geometries(
        boundary_gdf,
        dataset_name="boundary",
        expected_geom_types={"Polygon", "MultiPolygon"},
        expected_crs=area.crs.storage,
        id_column="study_area_id",
    )
    report.boundary_checks = {
        **b_stats,
        "area_sqkm": float(boundary_clean.to_crs(area.crs.metric).geometry.area.sum() / 1e6),
    }
    report.removals.extend(
        {"dataset": r.dataset, "record_id": r.record_id, "reason": r.reason, "details": r.details}
        for r in b_removals
    )

    boundary_geom = boundary_clean.geometry.iloc[0]
    nodes_clean, edges_clean, road_meta = collect_pedestrian_network(
        area, boundary_geom, tag_cfg, base, report, rebuild_from_cache=rebuild_roads_from_cache
    )
    pois_clean, poi_meta = collect_pois(
        area, boundary_geom, tag_cfg, base, report, reprocess_from_raw=reprocess_pois_from_raw
    )

    report.poi_checks["tag_completeness"] = compute_tag_completeness(
        edges_clean, pois_clean, nodes_gdf=nodes_clean
    )

    # Save validation report
    reports_dir = base / "data" / "reports" / "validation"
    reports_dir.mkdir(parents=True, exist_ok=True)
    report.save(
        json_path=reports_dir / f"{area.id}_validation.json",
        md_path=reports_dir / f"{area.id}_validation.md",
    )

    # Save download metadata
    download_meta = {
        "study_area_id": area.id,
        "retrieval_date_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "osmnx_version": ox.__version__,
        "osm_attribution": "© OpenStreetMap contributors (ODbL 1.0)",
        "overpass": _probe_overpass_vintage(ox.settings.overpass_url),
        "roads": road_meta,
        "pois": poi_meta,
    }
    meta_path = base / "data" / "raw" / "osm" / area.id / "download_metadata.json"
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    with meta_path.open("w", encoding="utf-8") as f:
        json.dump(download_meta, f, indent=2, ensure_ascii=False)

    return download_meta
