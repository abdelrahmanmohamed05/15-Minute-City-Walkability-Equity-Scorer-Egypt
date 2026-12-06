"""NetworkX shortest-path travel-time computation on directed pedestrian graphs."""

from __future__ import annotations

from typing import Any

import networkx as nx


def build_node_str_lookup(graph: nx.MultiDiGraph) -> dict[str, Any]:
    """Map stringified node IDs to actual graph node keys."""
    return {str(n): n for n in graph.nodes()}


def compute_reachable_travel_times(
    graph: nx.MultiDiGraph,
    source_node: Any,
    cutoff_min: float = 15.0,
    weight: str = "travel_time_min",
) -> dict[Any, float]:
    """Compute shortest walking travel time (min) from `source_node` within `cutoff_min`.

    Respects edge directionality and parallel edges (NetworkX MultiDiGraph Dijkstra
    automatically selects the minimum-weight parallel edge between any u -> v).
    """
    if source_node not in graph:
        return {}
    return dict(
        nx.single_source_dijkstra_path_length(
            graph,
            source=source_node,
            cutoff=cutoff_min,
            weight=weight,
        )
    )
