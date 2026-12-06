"""Travel-time weighting for prepared pedestrian networks."""

from __future__ import annotations

import logging
from typing import Any

import geopandas as gpd
import networkx as nx

logger = logging.getLogger(__name__)


def kmh_to_m_per_min(speed_kmh: float) -> float:
    """Convert walking speed from km/h to meters per minute."""
    if speed_kmh <= 0:
        raise ValueError(f"Walking speed must be positive, got {speed_kmh}")
    return (speed_kmh * 1000.0) / 60.0


def apply_travel_time_weights(
    graph: nx.MultiDiGraph,
    speed_kmh: float,
    metric_crs: str = "EPSG:32636",
) -> nx.MultiDiGraph:
    """Assign `length_m` and `travel_time_min` edge weights on a pedestrian graph.

    Works on a copy of the graph so the source graph is never mutated.
    Preserves existing attributes (`surface`, `smoothness`, `incline`, `lit`, `is_steps`, etc.)
    without introducing unsupported penalties for missing tags.
    """
    speed_m_per_min = kmh_to_m_per_min(speed_kmh)
    weighted = graph.copy()
    weighted.graph["walking_speed_kmh"] = float(speed_kmh)
    weighted.graph["walking_speed_m_per_min"] = round(speed_m_per_min, 4)

    missing_len_edges: list[tuple[Any, Any, Any]] = []
    for u, v, k, data in weighted.edges(keys=True, data=True):
        raw_len = data.get("length_m", data.get("length"))
        length_m: float | None = None
        if raw_len is not None:
            try:
                val = float(raw_len)
                if val > 0 and val == val:  # positive & not NaN
                    length_m = val
            except (TypeError, ValueError):
                length_m = None

        if length_m is None:
            geom = data.get("geometry")
            if geom is not None and not geom.is_empty:
                length_m = float(gpd.GeoSeries([geom], crs="EPSG:4326").to_crs(metric_crs).length.iloc[0])
            else:
                missing_len_edges.append((u, v, k))
                length_m = 0.0

        data["length_m"] = round(length_m, 3)
        data["travel_time_min"] = round(length_m / speed_m_per_min, 4) if length_m > 0 else 0.0

    if missing_len_edges:
        logger.warning("%d edges had missing/invalid length and no geometry; set length_m=0.0", len(missing_len_edges))

    return weighted
