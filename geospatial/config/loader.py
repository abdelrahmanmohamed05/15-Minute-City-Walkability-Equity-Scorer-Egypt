"""Configuration dataclasses and YAML loaders for geospatial pipelines."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


def get_project_root() -> Path:
    """Return the repository root directory."""
    return Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class CRSConfig:
    """Coordinate reference system settings."""

    storage: str = "EPSG:4326"
    metric: str = "EPSG:32636"


@dataclass(frozen=True)
class StudyAreaConfig:
    """Configuration for a single pilot study area."""

    id: str
    name: str
    arabic_name: str
    governorate: str
    country: str
    admin_level: str
    admin_definition: str
    boundary_source: str
    source_file: str
    source_shape_names: list[str]
    source_pcodes: list[str]
    osm_place_queries: list[str]
    boundary_file_raw: str
    boundary_file_processed: str
    crs: CRSConfig = field(default_factory=CRSConfig)
    collection_status: str = "pending"

    def resolve_path(self, rel_path: str, root: Path | None = None) -> Path:
        """Resolve a project-relative path against the repository root."""
        base = root or get_project_root()
        return base / rel_path


@dataclass(frozen=True)
class OSMTagConfig:
    """Configuration for OSM pedestrian network and POI extraction."""

    pedestrian_network: dict[str, Any]
    poi_categories: dict[str, dict[str, Any]]

    def flat_osmnx_tags(self) -> dict[str, list[str]]:
        """Build a merged OSM tag dictionary suitable for `osmnx.features_from_polygon`."""
        merged: dict[str, set[str]] = {}
        for cat_cfg in self.poi_categories.values():
            for sub_tags in cat_cfg.get("subcategories", {}).values():
                for key, values in sub_tags.items():
                    merged.setdefault(key, set()).update(values)
        return {k: sorted(v) for k, v in merged.items()}


def load_study_areas(
    config_path: Path | None = None,
) -> tuple[dict[str, Any], dict[str, StudyAreaConfig]]:
    """Load default settings and all configured study areas from YAML."""
    path = config_path or (Path(__file__).resolve().parent / "study_areas.yaml")
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    defaults = raw.get("defaults", {})
    areas: dict[str, StudyAreaConfig] = {}
    for area_id, item in raw.get("study_areas", {}).items():
        crs_raw = item.get("crs", defaults.get("crs", {}))
        crs = CRSConfig(
            storage=crs_raw.get("storage", "EPSG:4326"),
            metric=crs_raw.get("metric", "EPSG:32636"),
        )
        areas[area_id] = StudyAreaConfig(
            id=item["id"],
            name=item["name"],
            arabic_name=item.get("arabic_name", ""),
            governorate=item["governorate"],
            country=item.get("country", defaults.get("country", "Egypt")),
            admin_level=item["admin_level"],
            admin_definition=item.get("admin_definition", ""),
            boundary_source=item["boundary_source"],
            source_file=item.get("source_file", ""),
            source_shape_names=list(item.get("source_shape_names", [])),
            source_pcodes=list(item.get("source_pcodes", [])),
            osm_place_queries=list(item.get("osm_place_queries", [])),
            boundary_file_raw=item["boundary_file_raw"],
            boundary_file_processed=item["boundary_file_processed"],
            crs=crs,
            collection_status=item.get("collection_status", "pending"),
        )
    return defaults, areas


@dataclass(frozen=True)
class AccessibilityConfig:
    """Validated Phase 3 pedestrian network, snapping, origin, and isochrone settings."""

    walking_speeds_kmh: dict[str, float]
    default_speed_scenario: str
    travel_time_thresholds_min: list[int]
    dijkstra_cutoff_min: float
    pedestrian_access: dict[str, Any]
    poi_snapping: dict[str, Any]
    origins: dict[str, Any]
    shortest_paths: dict[str, Any]
    isochrones: dict[str, Any]

    @property
    def baseline_speed_kmh(self) -> float:
        return float(self.walking_speeds_kmh[self.default_speed_scenario])

    @property
    def baseline_speed_m_per_min(self) -> float:
        return (self.baseline_speed_kmh * 1000.0) / 60.0


def load_accessibility_config(config_path: Path | None = None) -> AccessibilityConfig:
    """Load and validate Phase 3 accessibility configuration from YAML."""
    path = config_path or (Path(__file__).resolve().parent / "accessibility.yaml")
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    speeds = {k: float(v) for k, v in raw.get("walking_speeds_kmh", {}).items()}
    scenario = str(raw.get("default_speed_scenario", "baseline"))
    if scenario not in speeds or speeds[scenario] <= 0:
        raise ValueError(f"Invalid default_speed_scenario '{scenario}' or non-positive speed in {path}")
    thresholds = sorted(int(t) for t in raw.get("travel_time_thresholds_min", [5, 10, 15]))
    if not thresholds or any(t <= 0 for t in thresholds):
        raise ValueError("travel_time_thresholds_min must contain positive integers")
    cutoff = float(raw.get("dijkstra_cutoff_min", max(thresholds)))
    if cutoff < max(thresholds):
        raise ValueError("dijkstra_cutoff_min must be >= max(travel_time_thresholds_min)")

    return AccessibilityConfig(
        walking_speeds_kmh=speeds,
        default_speed_scenario=scenario,
        travel_time_thresholds_min=thresholds,
        dijkstra_cutoff_min=cutoff,
        pedestrian_access=raw.get("pedestrian_access", {}),
        poi_snapping=raw.get("poi_snapping", {}),
        origins=raw.get("origins", {}),
        shortest_paths=raw.get("shortest_paths", {}),
        isochrones=raw.get("isochrones", {}),
    )


def load_osm_tags(config_path: Path | None = None) -> OSMTagConfig:
    """Load OSM pedestrian filter and POI tag rules from YAML."""
    path = config_path or (Path(__file__).resolve().parent / "osm_tags.yaml")
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return OSMTagConfig(
        pedestrian_network=raw.get("pedestrian_network", {}),
        poi_categories=raw.get("poi_categories", {}),
    )
