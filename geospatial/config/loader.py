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


@dataclass(frozen=True)
class WalkabilityConfig:
    """Validated Phase 4 walkability scoring configuration."""

    dimension_weights: dict[str, float]
    pedestrian_infrastructure_diagnostic: dict[str, Any]
    accessibility: dict[str, Any]
    connectivity: dict[str, Any]
    service_diversity: dict[str, Any]
    network_density: dict[str, Any]
    missing_data_policy: str
    classifications: list[dict[str, Any]]
    sensitivity_scenarios: dict[str, dict[str, float]]


def _validate_weight_dict(weights: dict[str, float], label: str) -> dict[str, float]:
    """Validate that weights are non-negative and sum to 1.0 (within 1e-6)."""
    if not weights:
        raise ValueError(f"{label} weights must not be empty")
    out = {k: float(v) for k, v in weights.items()}
    if any(v < 0.0 for v in out.values()):
        raise ValueError(f"{label} contains negative weights: {out}")
    total = sum(out.values())
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"{label} weights must sum to 1.0, got {total:.6f}: {out}")
    return out


def load_walkability_config(config_path: Path | None = None) -> WalkabilityConfig:
    """Load and validate Phase 4 walkability scoring configuration from YAML."""
    path = config_path or (Path(__file__).resolve().parent / "walkability.yaml")
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    dim_weights = _validate_weight_dict(raw.get("dimension_weights", {}), "dimension_weights")
    acc = raw.get("accessibility", {})
    _validate_weight_dict({str(k): v for k, v in acc.get("time_band_weights", {}).items()}, "accessibility.time_band_weights")
    _validate_weight_dict(acc.get("category_weights", {}), "accessibility.category_weights")

    conn = raw.get("connectivity", {})
    _validate_weight_dict(conn.get("indicator_weights", {}), "connectivity.indicator_weights")

    scenarios: dict[str, dict[str, float]] = {}
    for s_name, s_weights in raw.get("sensitivity_scenarios", {}).items():
        scenarios[s_name] = _validate_weight_dict(s_weights, f"sensitivity_scenarios.{s_name}")

    return WalkabilityConfig(
        dimension_weights=dim_weights,
        pedestrian_infrastructure_diagnostic=raw.get("pedestrian_infrastructure_diagnostic", {}),
        accessibility=acc,
        connectivity=conn,
        service_diversity=raw.get("service_diversity", {}),
        network_density=raw.get("network_density", {}),
        missing_data_policy=str(raw.get("missing_data_policy", "conservative_incomplete")),
        classifications=list(raw.get("classifications", [])),
        sensitivity_scenarios=scenarios,
    )


@dataclass(frozen=True)
class EquityConfig:
    """Validated Phase 5 spatial equity configuration."""

    population_source: dict[str, Any]
    allocation: dict[str, Any]
    coverage_criteria: dict[str, Any]
    inequality: dict[str, Any]
    underserved_scenarios: dict[str, dict[str, Any]]


def load_equity_config(config_path: Path | None = None) -> EquityConfig:
    """Load and validate Phase 5 equity analysis configuration from YAML."""
    path = config_path or (Path(__file__).resolve().parent / "equity.yaml")
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return EquityConfig(
        population_source=raw.get("population_source", {}),
        allocation=raw.get("allocation", {}),
        coverage_criteria=raw.get("coverage_criteria", {}),
        inequality=raw.get("inequality", {}),
        underserved_scenarios=raw.get("underserved_scenarios", {}),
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
