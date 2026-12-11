"""Pedestrian road network validation for Phase 3."""

from __future__ import annotations

import json
import logging
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import geopandas as gpd
import networkx as nx
import osmnx as ox
from shapely.geometry import Point

from geospatial.config.loader import AccessibilityConfig, StudyAreaConfig, get_project_root
from geospatial.network_analysis.pedestrian_filter import classify_edge_pedestrian_access

logger = logging.getLogger(__name__)


@dataclass
class NetworkValidationReport:
    """Structured Phase 3 pedestrian network validation report."""

    study_area_id: str
    total_nodes: int
    total_directed_edges: int
    included_pedestrian_edges: int
    excluded_edges: int
    uncertain_edges: int
    steps_edges: int
    exclusion_reasons: dict[str, int] = field(default_factory=dict)
    access_class_counts: dict[str, int] = field(default_factory=dict)
    connectivity: dict[str, Any] = field(default_factory=dict)
    geometry_and_length_checks: dict[str, Any] = field(default_factory=dict)
    boundary_coverage: dict[str, Any] = field(default_factory=dict)
    missing_attribute_coverage_pct: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def save(self, json_path: Path, md_path: Path) -> None:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(self.to_markdown(), encoding="utf-8")

    def to_markdown(self) -> str:
        lines = [
            f"# Phase 3 Pedestrian Network Validation: `{self.study_area_id}`",
            "",
            "## 1. Edge Access Classification Summary",
            f"- **Total Nodes**: {self.total_nodes:,}",
            f"- **Total Directed Edges (Input)**: {self.total_directed_edges:,}",
            f"- **Included Pedestrian Edges**: {self.included_pedestrian_edges:,}",
            f"- **Excluded Edges**: {self.excluded_edges:,}",
            f"- **Uncertain / Conditional Edges (Preserved)**: {self.uncertain_edges:,}",
            f"- **Steps Edges (`highway=steps`)**: {self.steps_edges:,}",
            "",
            "### Exclusion Reasons",
        ]
        if not self.exclusion_reasons:
            lines.append("- None.")
        else:
            for k, v in sorted(self.exclusion_reasons.items(), key=lambda x: -x[1]):
                lines.append(f"- `{k}`: {v:,}")

        lines.extend(["", "## 2. Connectivity (Before Filtering)"])
        for k, v in self.connectivity.items():
            lines.append(f"- **{k}**: {v}")

        lines.extend(["", "## 3. Geometry, Length & Boundary Coverage"])
        for k, v in {**self.geometry_and_length_checks, **self.boundary_coverage}.items():
            lines.append(f"- **{k}**: {v}")

        lines.extend(["", "## 4. Missing Attribute Coverage (%)"])
        for k, v in self.missing_attribute_coverage_pct.items():
            lines.append(f"- `{k}` missing: {v}%")

        lines.extend(["", f"## 5. Warnings ({len(self.warnings)})"])
        if not self.warnings:
            lines.append("- None.")
        else:
            for w in self.warnings:
                lines.append(f"- {w}")
        lines.append("")
        return "\n".join(lines)


def validate_pedestrian_network(
    area: StudyAreaConfig,
    acc_cfg: AccessibilityConfig,
    root: Path | None = None,
) -> tuple[nx.MultiDiGraph, NetworkValidationReport]:
    """Load Phase 2 walk GraphML, run structural & access validation, and write reports."""
    base = root or get_project_root()
    graph_path = base / "data" / "processed" / "roads" / f"{area.id}_walk.graphml"
    if not graph_path.exists():
        raise FileNotFoundError(f"Phase 2 walk graph not found for {area.id}: {graph_path}")

    boundary_path = area.resolve_path(area.boundary_file_processed, base)
    if not boundary_path.exists():
        raise FileNotFoundError(f"Processed boundary not found for {area.id}: {boundary_path}")

    logger.info("[%s] Validating pedestrian network from %s", area.id, graph_path)
    G = ox.load_graphml(graph_path)
    boundary_gdf = gpd.read_file(boundary_path).to_crs(area.crs.storage)
    boundary_geom = boundary_gdf.geometry.iloc[0]

    # Node & geometry checks
    invalid_node_coords = 0
    nodes_inside_boundary = 0
    for _, ndata in G.nodes(data=True):
        x, y = ndata.get("x"), ndata.get("y")
        if x is None or y is None:
            invalid_node_coords += 1
        else:
            try:
                pt = Point(float(x), float(y))
                if boundary_geom.contains(pt) or boundary_geom.touches(pt):
                    nodes_inside_boundary += 1
            except Exception:  # noqa: BLE001
                invalid_node_coords += 1

    # Edge geometry, length, and pedestrian access classification
    invalid_edge_geom = 0
    missing_or_invalid_len = 0
    included = 0
    excluded = 0
    uncertain = 0
    steps = 0
    excl_reasons: Counter[str] = Counter()
    class_counts: Counter[str] = Counter()
    missing_attr_counts: Counter[str] = Counter()
    inspected_attrs = ["sidewalk", "surface", "smoothness", "lit", "foot", "access", "width", "incline"]

    for _, _, _, edata in G.edges(keys=True, data=True):
        geom = edata.get("geometry")
        if geom is not None and (geom.is_empty or not geom.is_valid):
            invalid_edge_geom += 1

        raw_len = edata.get("length")
        try:
            if raw_len is None or float(raw_len) <= 0 or float(raw_len) != float(raw_len):
                missing_or_invalid_len += 1
        except (TypeError, ValueError):
            missing_or_invalid_len += 1

        for attr in inspected_attrs:
            val = edata.get(attr)
            if val is None or str(val).strip() == "" or str(val).strip().lower() == "nan":
                missing_attr_counts[attr] += 1

        cls = classify_edge_pedestrian_access(edata, acc_cfg.pedestrian_access)
        class_counts[cls.access_class] += 1
        if cls.eligible:
            included += 1
        else:
            excluded += 1
            excl_reasons[cls.reason] += 1
        if cls.is_uncertain:
            uncertain += 1
        if cls.is_steps:
            steps += 1

    # Connectivity diagnostics (weak & strong reported separately; strong not required)
    n_nodes = G.number_of_nodes()
    n_edges = G.number_of_edges()
    undir = G.to_undirected(as_view=True)
    wcc = list(nx.connected_components(undir))
    scc = list(nx.strongly_connected_components(G))
    isolated = sum(1 for _, d in undir.degree() if d == 0)

    connectivity = {
        "weakly_connected_components": len(wcc),
        "largest_wcc_nodes": max((len(c) for c in wcc), default=0),
        "largest_wcc_pct": round(100.0 * max((len(c) for c in wcc), default=0) / n_nodes, 2) if n_nodes else 0.0,
        "strongly_connected_components": len(scc),
        "largest_scc_nodes": max((len(c) for c in scc), default=0),
        "largest_scc_pct": round(100.0 * max((len(c) for c in scc), default=0) / n_nodes, 2) if n_nodes else 0.0,
        "isolated_nodes": isolated,
    }

    warnings: list[str] = []
    if len(wcc) > 1:
        warnings.append(
            f"Graph has {len(wcc)} weakly connected components (largest covers {connectivity['largest_wcc_pct']}% of nodes)."
        )
    if isolated > 0:
        warnings.append(f"Graph contains {isolated} isolated nodes.")
    if uncertain > 0:
        warnings.append(f"{uncertain} edges have uncertain or conditional pedestrian access tags and were preserved.")
    if missing_or_invalid_len > 0:
        warnings.append(f"{missing_or_invalid_len} edges have missing or non-positive `length` values.")

    report = NetworkValidationReport(
        study_area_id=area.id,
        total_nodes=n_nodes,
        total_directed_edges=n_edges,
        included_pedestrian_edges=included,
        excluded_edges=excluded,
        uncertain_edges=uncertain,
        steps_edges=steps,
        exclusion_reasons=dict(excl_reasons),
        access_class_counts=dict(class_counts),
        connectivity=connectivity,
        geometry_and_length_checks={
            "invalid_node_coords": invalid_node_coords,
            "invalid_edge_geometries": invalid_edge_geom,
            "missing_or_invalid_edge_lengths": missing_or_invalid_len,
        },
        boundary_coverage={
            "nodes_inside_boundary": nodes_inside_boundary,
            "nodes_inside_boundary_pct": round(100.0 * nodes_inside_boundary / n_nodes, 2) if n_nodes else 0.0,
        },
        missing_attribute_coverage_pct={
            attr: round(100.0 * missing_attr_counts[attr] / n_edges, 2) if n_edges else 0.0
            for attr in inspected_attrs
        },
        warnings=warnings,
    )

    out_dir = base / "data" / "reports" / "accessibility"
    report.save(
        json_path=out_dir / f"{area.id}_network_validation.json",
        md_path=out_dir / f"{area.id}_network_validation.md",
    )
    logger.info(
        "[%s] Network validation complete: %d/%d edges eligible (%d excluded, %d uncertain, %d steps)",
        area.id,
        included,
        n_edges,
        excluded,
        uncertain,
        steps,
    )
    return G, report
