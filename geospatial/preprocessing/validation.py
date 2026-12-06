"""Reusable geospatial preprocessing and validation functions."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from shapely.validation import make_valid

logger = logging.getLogger(__name__)


@dataclass
class RemovalRecord:
    """Audit record for any geometry or feature removed during preprocessing."""

    dataset: str
    record_id: str
    reason: str
    details: str = ""


@dataclass
class ValidationReport:
    """Structured validation report for a study area's boundary, roads, and POIs."""

    study_area_id: str
    boundary_checks: dict[str, Any] = field(default_factory=dict)
    road_network_checks: dict[str, Any] = field(default_factory=dict)
    poi_checks: dict[str, Any] = field(default_factory=dict)
    removals: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def save(self, json_path: Path, md_path: Path | None = None) -> None:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        with json_path.open("w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)
        if md_path is not None:
            md_path.parent.mkdir(parents=True, exist_ok=True)
            md_path.write_text(self.to_markdown(), encoding="utf-8")

    def to_markdown(self) -> str:
        lines = [
            f"# Validation Report: `{self.study_area_id}`",
            "",
            "## 1. Boundary Checks",
        ]
        for k, v in self.boundary_checks.items():
            lines.append(f"- **{k}**: {v}")
        lines.extend(["", "## 2. Pedestrian Road Network Checks"])
        for k, v in self.road_network_checks.items():
            lines.append(f"- **{k}**: {v}")
        lines.extend(["", "## 3. POI Checks"])
        for k, v in self.poi_checks.items():
            lines.append(f"- **{k}**: {v}")
        lines.extend(["", f"## 4. Logged Removals ({len(self.removals)})"])
        if not self.removals:
            lines.append("- None.")
        else:
            for item in self.removals[:50]:
                lines.append(
                    f"- `{item['dataset']}` | id=`{item['record_id']}` | "
                    f"reason=`{item['reason']}` | {item['details']}"
                )
            if len(self.removals) > 50:
                lines.append(f"- ... and {len(self.removals) - 50} more (see JSON report).")
        lines.extend(["", f"## 5. Warnings ({len(self.warnings)})"])
        if not self.warnings:
            lines.append("- None.")
        else:
            for w in self.warnings:
                lines.append(f"- {w}")
        lines.append("")
        return "\n".join(lines)


def validate_and_clean_geometries(
    gdf: gpd.GeoDataFrame,
    dataset_name: str,
    expected_geom_types: set[str],
    expected_crs: str,
    id_column: str | None = None,
) -> tuple[gpd.GeoDataFrame, dict[str, Any], list[RemovalRecord]]:
    """Validate CRS, empty/null/invalid geometries, coordinates, and geometry types."""
    removals: list[RemovalRecord] = []
    if gdf.empty:
        return gdf.copy(), {
            "input_count": 0,
            "output_count": 0,
            "crs_consistent": gdf.crs is not None,
            "empty_or_null_removed": 0,
            "invalid_repaired": 0,
            "invalid_removed": 0,
            "unexpected_geom_type_removed": 0,
            "non_finite_coords_removed": 0,
        }, removals

    work = gdf.copy()
    crs_consistent = work.crs is not None and str(work.crs).upper() == expected_crs.upper()
    if work.crs is None:
        work = work.set_crs(expected_crs)
    elif not crs_consistent:
        work = work.to_crs(expected_crs)

    input_count = len(work)
    empty_removed = 0
    invalid_repaired = 0
    invalid_removed = 0
    unexpected_type_removed = 0
    non_finite_removed = 0

    keep_indices = []
    repaired_geoms: dict[Any, Any] = {}

    for idx, row in work.iterrows():
        rec_id = str(row[id_column]) if id_column and id_column in work.columns else str(idx)
        geom = row.geometry

        if geom is None or geom.is_empty:
            empty_removed += 1
            removals.append(
                RemovalRecord(dataset_name, rec_id, "empty_or_null_geometry", "Geometry is None or empty.")
            )
            continue

        # Check finite coordinates via bounds
        bounds = geom.bounds
        if any(not np.isfinite(b) for b in bounds):
            non_finite_removed += 1
            removals.append(
                RemovalRecord(dataset_name, rec_id, "non_finite_coordinates", f"Bounds={bounds}")
            )
            continue

        if not geom.is_valid:
            repaired = make_valid(geom)
            if repaired is None or repaired.is_empty or not repaired.is_valid:
                invalid_removed += 1
                removals.append(
                    RemovalRecord(dataset_name, rec_id, "unrepairable_invalid_geometry", f"Type={geom.geom_type}")
                )
                continue
            geom = repaired
            repaired_geoms[idx] = geom
            invalid_repaired += 1

        if geom.geom_type not in expected_geom_types:
            unexpected_type_removed += 1
            removals.append(
                RemovalRecord(
                    dataset_name,
                    rec_id,
                    "unexpected_geometry_type",
                    f"Got {geom.geom_type}, expected {sorted(expected_geom_types)}",
                )
            )
            continue

        keep_indices.append(idx)

    cleaned = work.loc[keep_indices].copy()
    for idx, geom in repaired_geoms.items():
        if idx in cleaned.index:
            cleaned.at[idx, "geometry"] = geom

    stats = {
        "input_count": input_count,
        "output_count": len(cleaned),
        "crs": str(cleaned.crs),
        "crs_consistent": crs_consistent,
        "empty_or_null_removed": empty_removed,
        "invalid_repaired": invalid_repaired,
        "invalid_removed": invalid_removed,
        "unexpected_geom_type_removed": unexpected_type_removed,
        "non_finite_coords_removed": non_finite_removed,
    }
    return cleaned, stats, removals


def deduplicate_pois_by_osm_id(
    pois_gdf: gpd.GeoDataFrame,
    id_col: str = "osm_uid",
) -> tuple[gpd.GeoDataFrame, int, list[RemovalRecord]]:
    """Remove duplicate OSM element identifiers while logging every removal."""
    if pois_gdf.empty or id_col not in pois_gdf.columns:
        return pois_gdf.copy(), 0, []

    removals: list[RemovalRecord] = []
    dup_mask = pois_gdf.duplicated(subset=[id_col], keep="first")
    for idx, row in pois_gdf[dup_mask].iterrows():
        removals.append(
            RemovalRecord(
                dataset="pois",
                record_id=str(row.get(id_col, idx)),
                reason="duplicate_osm_id",
                details=f"category={row.get('category')}, name={row.get('name')}",
            )
        )
    deduped = pois_gdf.loc[~dup_mask].copy()
    return deduped, int(dup_mask.sum()), removals


def deduplicate_pois_spatially(
    pois_gdf: gpd.GeoDataFrame,
    metric_crs: str,
    category_distances_m: dict[str, float] | None = None,
    default_distance_m: float = 30.0,
) -> tuple[gpd.GeoDataFrame, int, list[RemovalRecord], list[dict[str, Any]]]:
    """Deduplicate POIs conservatively while preserving uncertain candidates.

    Approved remediation rules:
    - Same-name facilities in the same (category, subcategory) within `dedup_distance_m`
      are merged (keeping the richer/polygon representation).
    - Both unnamed: NEVER merge automatically based on proximity; flag as duplicate_candidate
      if within 0.5 * `dedup_distance_m`.
    - One named and one unnamed: NEVER merge automatically based on proximity; flag as
      duplicate_candidate if within 0.5 * `dedup_distance_m`.
    """
    if pois_gdf.empty:
        out = pois_gdf.copy()
        out["duplicate_candidate"] = pd.Series(dtype=bool)
        out["duplicate_candidate_of"] = pd.Series(dtype=object)
        return out, 0, [], []

    work = pois_gdf.copy()
    work["duplicate_candidate"] = False
    work["duplicate_candidate_of"] = None

    metric = work.to_crs(metric_crs)
    centroids = metric.geometry.centroid
    work["_cx"] = centroids.x
    work["_cy"] = centroids.y
    work["_norm_name"] = (
        work.get("name", pd.Series("", index=work.index))
        .fillna("")
        .astype(str)
        .str.strip()
        .str.lower()
    )
    geom_rank = work.get("source_geom_type", pd.Series("Point", index=work.index)).map(
        lambda g: 2 if "Polygon" in str(g) else (1 if "Line" in str(g) else 0)
    )
    work["_priority"] = (work["_norm_name"] != "").astype(int) * 10 + geom_rank
    work = work.sort_values(by="_priority", ascending=False)

    distances = category_distances_m or {}
    dropped_indices: set[Any] = set()
    removals: list[RemovalRecord] = []
    candidates: list[dict[str, Any]] = []

    for (cat, subcat), group in work.groupby(["category", "subcategory"], dropna=False):
        if len(group) < 2:
            continue
        thresh = float(distances.get(str(cat), default_distance_m))
        indices = list(group.index)
        coords = group[["_cx", "_cy"]].to_numpy()
        names = group["_norm_name"].to_list()
        uids = group.get("osm_uid", pd.Series(indices, index=group.index)).to_list()

        for i in range(len(indices)):
            idx_i = indices[i]
            if idx_i in dropped_indices:
                continue
            for j in range(i + 1, len(indices)):
                idx_j = indices[j]
                if idx_j in dropped_indices:
                    continue
                dist = float(np.hypot(coords[i, 0] - coords[j, 0], coords[i, 1] - coords[j, 1]))
                if dist > thresh:
                    continue
                name_i, name_j = names[i], names[j]
                both_named = bool(name_i and name_j)
                same_name = bool(
                    both_named and (name_i == name_j or name_i in name_j or name_j in name_i)
                )
                if same_name:
                    dropped_indices.add(idx_j)
                    removals.append(
                        RemovalRecord(
                            dataset="pois",
                            record_id=str(uids[j]),
                            reason="confirmed_same_name_duplicate",
                            details=(
                                f"Merged into {uids[i]} ({cat}/{subcat}, "
                                f"dist={dist:.1f}m, name_kept='{name_i}', name_dropped='{name_j}')"
                            ),
                        )
                    )
                elif (not name_i or not name_j) and dist <= (thresh * 0.5):
                    # Preserve uncertain record and flag for manual review
                    work.at[idx_j, "duplicate_candidate"] = True
                    work.at[idx_j, "duplicate_candidate_of"] = str(uids[i])
                    candidates.append(
                        {
                            "candidate_id": str(uids[j]),
                            "reference_id": str(uids[i]),
                            "category": str(cat),
                            "subcategory": str(subcat),
                            "distance_m": round(dist, 2),
                            "candidate_name": name_j,
                            "reference_name": name_i,
                            "candidate_type": "both_unnamed" if (not name_i and not name_j) else "one_unnamed",
                        }
                    )

    cleaned = work.drop(index=list(dropped_indices)).drop(
        columns=["_cx", "_cy", "_norm_name", "_priority"], errors="ignore"
    )
    return cleaned, len(dropped_indices), removals, candidates


def check_network_connectivity(graph: nx.MultiDiGraph) -> dict[str, Any]:
    """Compute connectivity and topology indicators for a pedestrian road graph."""
    n_nodes = graph.number_of_nodes()
    n_edges = graph.number_of_edges()
    if n_nodes == 0:
        return {
            "nodes": 0,
            "edges": 0,
            "weakly_connected_components": 0,
            "largest_component_nodes": 0,
            "largest_component_node_pct": 0.0,
            "isolated_nodes": 0,
            "dead_end_nodes": 0,
        }

    undirected = graph.to_undirected(as_view=True)
    components = list(nx.connected_components(undirected))
    largest_size = max(len(c) for c in components) if components else 0
    degrees = dict(undirected.degree())
    isolated = sum(1 for d in degrees.values() if d == 0)
    dead_ends = sum(1 for d in degrees.values() if d == 1)

    return {
        "nodes": n_nodes,
        "edges": n_edges,
        "weakly_connected_components": len(components),
        "largest_component_nodes": largest_size,
        "largest_component_node_pct": round(100.0 * largest_size / n_nodes, 2),
        "isolated_nodes": isolated,
        "dead_end_nodes": dead_ends,
    }


def compute_physical_road_metrics(
    graph: nx.MultiDiGraph,
    area_sqkm: float,
    metric_crs: str,
) -> dict[str, Any]:
    """Compute unique physical road length/density alongside directed graph diagnostics.

    Deduplication logic:
    - `ox.convert.to_undirected(graph)` collapses reciprocal directed edges `(u, v)` and
      `(v, u)` representing the same two-way physical street into a single undirected edge,
      while preserving legitimate one-way streets and distinct parallel road segments.
    - Physical length is measured by projecting the undirected edge geometries to `metric_crs`.
    """
    n_dir_edges = graph.number_of_edges()
    if n_dir_edges == 0:
        return {
            "physical_segment_count": 0,
            "physical_length_km": 0.0,
            "physical_density_km_per_sqkm": 0.0,
            "directed_edge_count": 0,
            "directed_length_km": 0.0,
            "directed_density_km_per_sqkm": 0.0,
            "reciprocal_edges_collapsed": 0,
        }

    dir_edges_gdf = ox.graph_to_gdfs(graph, nodes=False, edges=True)
    dir_length_km = float(dir_edges_gdf.to_crs(metric_crs).geometry.length.sum() / 1000.0)

    undir_graph = ox.convert.to_undirected(graph)
    undir_edges_gdf = ox.graph_to_gdfs(undir_graph, nodes=False, edges=True)
    phys_length_km = float(undir_edges_gdf.to_crs(metric_crs).geometry.length.sum() / 1000.0)

    phys_count = len(undir_edges_gdf)
    return {
        "physical_segment_count": phys_count,
        "physical_length_km": round(phys_length_km, 3),
        "physical_density_km_per_sqkm": round(phys_length_km / area_sqkm, 3) if area_sqkm > 0 else 0.0,
        "directed_edge_count": n_dir_edges,
        "directed_length_km": round(dir_length_km, 3),
        "directed_density_km_per_sqkm": round(dir_length_km / area_sqkm, 3) if area_sqkm > 0 else 0.0,
        "reciprocal_edges_collapsed": n_dir_edges - phys_count,
    }


def _present_mask(df: pd.DataFrame, col: str) -> pd.Series:
    """Return boolean mask of rows where `col` has a non-null, non-empty value."""
    if col not in df.columns or df.empty:
        return pd.Series(False, index=df.index)
    return df[col].notna() & (df[col].astype(str).str.strip() != "")


def compute_tag_completeness(
    edges_gdf: gpd.GeoDataFrame,
    pois_gdf: gpd.GeoDataFrame,
    nodes_gdf: gpd.GeoDataFrame | None = None,
) -> dict[str, Any]:
    """Summarize OSM tag coverage, distinguishing missing tags from negative values."""
    n_edges = len(edges_gdf)
    road_completeness: dict[str, Any] = {}

    # Any sidewalk-related tag on edges
    sw_cols = [c for c in ["sidewalk", "sidewalk:left", "sidewalk:right", "sidewalk:both"] if c in edges_gdf.columns]
    if sw_cols and n_edges > 0:
        sw_any = pd.Series(False, index=edges_gdf.index)
        for c in sw_cols:
            sw_any = sw_any | _present_mask(edges_gdf, c)
        sw_no = (
            edges_gdf["sidewalk"].astype(str).str.strip().str.lower().isin({"no", "none"})
            if "sidewalk" in edges_gdf.columns
            else pd.Series(False, index=edges_gdf.index)
        )
        road_completeness["road_sidewalk_any_pct"] = round(100.0 * float(sw_any.mean()), 2)
        road_completeness["road_sidewalk_explicit_no_pct"] = round(100.0 * float(sw_no.mean()), 2)
        road_completeness["road_sidewalk_missing_pct"] = round(100.0 * float((~sw_any).mean()), 2)
    else:
        road_completeness["road_sidewalk_any_pct"] = 0.0
        road_completeness["road_sidewalk_explicit_no_pct"] = 0.0
        road_completeness["road_sidewalk_missing_pct"] = 100.0

    for col in ["highway", "name", "foot", "footway", "surface", "smoothness", "lit", "access", "crossing", "width", "incline", "service"]:
        if n_edges > 0 and col in edges_gdf.columns:
            present = _present_mask(edges_gdf, col)
            road_completeness[f"road_{col}_pct"] = round(100.0 * float(present.mean()), 2)
            if col in {"foot", "lit", "access"}:
                neg = edges_gdf[col].astype(str).str.strip().str.lower().isin({"no", "none", "private"})
                road_completeness[f"road_{col}_explicit_no_pct"] = round(100.0 * float(neg.mean()), 2)
        else:
            road_completeness[f"road_{col}_pct"] = 0.0

    node_completeness: dict[str, Any] = {}
    if nodes_gdf is not None and len(nodes_gdf) > 0:
        for col in ["crossing", "highway", "traffic_signals", "kerb", "tactile_paving"]:
            if col in nodes_gdf.columns:
                present = _present_mask(nodes_gdf, col)
                node_completeness[f"node_{col}_count"] = int(present.sum())
                node_completeness[f"node_{col}_pct"] = round(100.0 * float(present.mean()), 2)
            else:
                node_completeness[f"node_{col}_count"] = 0
                node_completeness[f"node_{col}_pct"] = 0.0

    poi_cols = ["name", "name:ar", "name:en", "addr:street", "opening_hours"]
    poi_completeness = {}
    for col in poi_cols:
        if col in pois_gdf.columns and len(pois_gdf) > 0:
            non_null = _present_mask(pois_gdf, col)
            poi_completeness[f"poi_{col}_pct"] = round(100.0 * float(non_null.mean()), 2)
        else:
            poi_completeness[f"poi_{col}_pct"] = 0.0

    return {"roads": road_completeness, "nodes": node_completeness, "pois": poi_completeness}
