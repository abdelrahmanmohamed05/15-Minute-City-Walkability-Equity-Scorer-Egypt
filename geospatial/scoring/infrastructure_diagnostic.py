"""Separate Pedestrian Infrastructure Diagnostic (excluded from composite when coverage < threshold)."""

from __future__ import annotations

from typing import Any

import networkx as nx
import osmnx as ox


def compute_infrastructure_diagnostic(
    ped_graph: nx.MultiDiGraph,
    min_coverage_threshold_pct: float = 50.0,
) -> dict[str, Any]:
    """Summarize observed vs. explicit negative vs. missing pedestrian infrastructure tags.

    Missing tags are NEVER treated as negative (e.g., missing `sidewalk` != `sidewalk=no`).
    """
    undir = ox.convert.to_undirected(ped_graph)
    n_edges = undir.number_of_edges()
    if n_edges == 0:
        return {
            "physical_edges": 0,
            "included_in_composite": False,
            "min_coverage_threshold_pct": min_coverage_threshold_pct,
            "reason": "No edges in graph.",
        }

    sw_observed = sw_explicit_no = 0
    surf_observed = lit_observed = lit_explicit_no = foot_observed = 0

    for _, _, _, data in undir.edges(keys=True, data=True):
        sw_vals = [
            str(data.get(c, "")).strip().lower()
            for c in ("sidewalk", "sidewalk:left", "sidewalk:right", "sidewalk:both")
        ]
        sw_non_empty = [v for v in sw_vals if v and v != "nan"]
        if sw_non_empty:
            sw_observed += 1
            if str(data.get("sidewalk", "")).strip().lower() in {"no", "none"}:
                sw_explicit_no += 1

        surf = str(data.get("surface", "")).strip().lower()
        if surf and surf != "nan":
            surf_observed += 1

        lit = str(data.get("lit", "")).strip().lower()
        if lit and lit != "nan":
            lit_observed += 1
            if lit in {"no", "none"}:
                lit_explicit_no += 1

        foot = str(data.get("foot", "")).strip().lower()
        if foot and foot != "nan":
            foot_observed += 1

    sw_pct = round(100.0 * sw_observed / n_edges, 2)
    surf_pct = round(100.0 * surf_observed / n_edges, 2)
    lit_pct = round(100.0 * lit_observed / n_edges, 2)
    foot_pct = round(100.0 * foot_observed / n_edges, 2)
    meets_threshold = sw_pct >= min_coverage_threshold_pct and surf_pct >= min_coverage_threshold_pct

    return {
        "physical_edges": n_edges,
        "sidewalk_observed_pct": sw_pct,
        "sidewalk_explicit_no_pct": round(100.0 * sw_explicit_no / n_edges, 2),
        "sidewalk_missing_pct": round(100.0 - sw_pct, 2),
        "surface_observed_pct": surf_pct,
        "surface_missing_pct": round(100.0 - surf_pct, 2),
        "lit_observed_pct": lit_pct,
        "lit_explicit_no_pct": round(100.0 * lit_explicit_no / n_edges, 2),
        "foot_observed_pct": foot_pct,
        "min_coverage_threshold_pct": min_coverage_threshold_pct,
        "meets_minimum_coverage_threshold": meets_threshold,
        "included_in_composite": False,
        "exclusion_reason": (
            f"Observed sidewalk ({sw_pct}%) and/or surface ({surf_pct}%) coverage is below "
            f"minimum threshold ({min_coverage_threshold_pct}%). Missing tags are not imputed as negative."
        ),
    }
