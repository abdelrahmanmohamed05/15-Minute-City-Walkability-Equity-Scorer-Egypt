"""Prepare filtered, travel-time-weighted pedestrian graphs from Phase 2 networks."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import networkx as nx
import osmnx as ox

from geospatial.config.loader import AccessibilityConfig, StudyAreaConfig, get_project_root
from geospatial.network_analysis.network_validator import validate_pedestrian_network
from geospatial.network_analysis.network_weights import apply_travel_time_weights
from geospatial.network_analysis.pedestrian_filter import classify_edge_pedestrian_access

logger = logging.getLogger(__name__)


def build_pedestrian_graph(
    source_graph: nx.MultiDiGraph,
    acc_cfg: AccessibilityConfig,
    metric_crs: str = "EPSG:32636",
    speed_kmh: float | None = None,
) -> tuple[nx.MultiDiGraph, dict[str, Any]]:
    """Filter non-pedestrian edges, annotate access metadata, and compute travel-time weights."""
    ped_graph = source_graph.copy()
    edges_to_remove: list[tuple[Any, Any, Any]] = []

    for u, v, k, data in ped_graph.edges(keys=True, data=True):
        cls = classify_edge_pedestrian_access(data, acc_cfg.pedestrian_access)
        if not cls.eligible:
            edges_to_remove.append((u, v, k))
        else:
            data["ped_access_class"] = cls.access_class
            data["ped_access_reason"] = cls.reason
            data["ped_is_uncertain"] = cls.is_uncertain
            data["ped_is_steps"] = cls.is_steps

    ped_graph.remove_edges_from(edges_to_remove)

    # Remove isolated nodes created by edge filtering (logged in metadata)
    isolated_nodes = [n for n, deg in ped_graph.degree() if deg == 0]
    ped_graph.remove_nodes_from(isolated_nodes)

    target_speed = speed_kmh if speed_kmh is not None else acc_cfg.baseline_speed_kmh
    weighted_graph = apply_travel_time_weights(
        ped_graph,
        speed_kmh=target_speed,
        metric_crs=metric_crs,
    )

    meta = {
        "input_nodes": source_graph.number_of_nodes(),
        "input_edges": source_graph.number_of_edges(),
        "output_nodes": weighted_graph.number_of_nodes(),
        "output_edges": weighted_graph.number_of_edges(),
        "excluded_edges": len(edges_to_remove),
        "isolated_nodes_removed": len(isolated_nodes),
        "walking_speed_kmh": target_speed,
        "walking_speed_m_per_min": weighted_graph.graph["walking_speed_m_per_min"],
    }
    return weighted_graph, meta


def prepare_study_area_pedestrian_network(
    area: StudyAreaConfig,
    acc_cfg: AccessibilityConfig,
    root: Path | None = None,
) -> tuple[nx.MultiDiGraph, dict[str, Any]]:
    """Validate Phase 2 graph, build weighted pedestrian graph, and save outputs."""
    base = root or get_project_root()
    source_graph, val_report = validate_pedestrian_network(area, acc_cfg, root=base)
    ped_graph, prep_meta = build_pedestrian_graph(
        source_graph,
        acc_cfg,
        metric_crs=area.crs.metric,
    )

    out_dir = base / "data" / "processed" / "pedestrian_networks"
    out_dir.mkdir(parents=True, exist_ok=True)
    graphml_path = out_dir / f"{area.id}_pedestrian.graphml"
    ox.save_graphml(ped_graph, filepath=graphml_path)

    full_meta = {
        "study_area_id": area.id,
        "graphml_file": str(graphml_path.relative_to(base)).replace("\\", "/"),
        "validation_summary": {
            "included_pedestrian_edges": val_report.included_pedestrian_edges,
            "excluded_edges": val_report.excluded_edges,
            "uncertain_edges": val_report.uncertain_edges,
            "steps_edges": val_report.steps_edges,
        },
        **prep_meta,
    }
    meta_path = out_dir / f"{area.id}_pedestrian_meta.json"
    meta_path.write_text(json.dumps(full_meta, indent=2, ensure_ascii=False), encoding="utf-8")

    logger.info(
        "[%s] Prepared pedestrian graph saved: %d nodes, %d edges (%.1f km/h)",
        area.id,
        prep_meta["output_nodes"],
        prep_meta["output_edges"],
        prep_meta["walking_speed_kmh"],
    )
    return ped_graph, full_meta
