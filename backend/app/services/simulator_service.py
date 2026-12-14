"""What-if service simulator over the served 15-minute accessibility layers.

The estimate is deliberately transparent and dependency-free: every home
(origin) is linked to each hypothetical facility by a straight line, lengthened
by a per-city walking detour factor calibrated from the served accessibility
data. Only access-to-services measures are recalculated; walkability scores are
left untouched.

Standard library only (math, statistics, json, sqlite3) plus the PyYAML reader
already required by the backend configuration layer.
"""

from __future__ import annotations

import json
import logging
import math
import sqlite3
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from statistics import median
from typing import Any, Sequence

import yaml

from app.core.config import settings
from app.services.data_loader import (
    AreaNotFoundError,
    AreaPendingError,
    DataService,
)

logger = logging.getLogger(__name__)

CATEGORIES: tuple[str, ...] = (
    "healthcare",
    "education",
    "grocery",
    "parks_recreation",
    "public_transport",
)
THRESHOLDS: tuple[int, ...] = (5, 10, 15)
MAX_FACILITIES = 5

DEFAULT_DETOUR_FACTOR = 1.35
MIN_DETOUR_FACTOR = 1.1
MAX_DETOUR_FACTOR = 2.0
MIN_CALIBRATION_SAMPLES = 10
LARGE_CALIBRATION_ERROR_MIN = 3.0
BENEFICIARY_FEATURE_LIMIT = 500
CUTOFF_MIN = 15.0
_EARTH_RADIUS_M = 6_371_008.8
_METRES_PER_DEGREE_LAT = 111_320.0
_MIN_RATIO_DISTANCE_M = 1.0
_EPSILON = 1e-9


class SimulationDataError(RuntimeError):
    """A processed dataset required for the simulation is missing or unusable."""


class SimulationInputError(ValueError):
    """A hypothetical facility is invalid for this area.

    ``code`` is a stable identifier the interface maps to a friendly message.
    """

    def __init__(self, message: str, code: str = "INVALID_REQUEST") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Facility:
    """One hypothetical service, in EPSG:4326."""

    category: str
    lat: float
    lon: float


@dataclass(frozen=True)
class Origin:
    """One walkable home location with its recorded access state."""

    origin_id: str
    lon: float
    lat: float
    population: float
    counts: dict[str, dict[int, int]]
    total_counts: dict[int, int]
    nearest_time: dict[str, float | None]
    nearest_dist: dict[str, float | None]


@dataclass(frozen=True)
class ScoreConfig:
    """Accessibility-score weights and per-category service targets."""

    time_band_weights: dict[int, float]
    category_targets: dict[str, float]
    category_weights: dict[str, float]


@dataclass(frozen=True)
class AreaData:
    """Everything needed to simulate one area, loaded once and cached."""

    area_id: str
    name: str
    origins: tuple[Origin, ...]
    pois: dict[str, tuple[tuple[float, float], ...]]
    boundary: dict[str, Any]
    detour_factors: dict[str, float]
    detour_samples: dict[str, int]
    fallback_categories: tuple[str, ...]
    walking_speed_m_per_min: float
    score_config: ScoreConfig
    limited_access_threshold: float
    calibration: dict[str, dict[str, Any]]


@dataclass
class _State:
    origin: Origin
    counts: dict[str, dict[int, int]]
    total_counts: dict[int, int]
    nearest_time: dict[str, float | None]


# --------------------------------------------------------------------------- #
# Geometry helpers (pure Python)                                              #
# --------------------------------------------------------------------------- #


def haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Great-circle distance in metres between two EPSG:4326 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    return 2.0 * _EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def _ring_contains(ring: Sequence[Sequence[float]], lon: float, lat: float) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = float(ring[i][0]), float(ring[i][1])
        xj, yj = float(ring[j][0]), float(ring[j][1])
        if (yi > lat) != (yj > lat):
            x_cross = (xj - xi) * (lat - yi) / (yj - yi) + xi
            if lon < x_cross:
                inside = not inside
        j = i
    return inside


def _point_on_ring(ring: Sequence[Sequence[float]], lon: float, lat: float) -> bool:
    """Treat a point sitting exactly on a boundary edge as inside."""
    n = len(ring)
    for i in range(n):
        x1, y1 = float(ring[i][0]), float(ring[i][1])
        x2, y2 = float(ring[(i + 1) % n][0]), float(ring[(i + 1) % n][1])
        cross = (x2 - x1) * (lat - y1) - (y2 - y1) * (lon - x1)
        scale = max(1.0, abs(x2 - x1) + abs(y2 - y1))
        if abs(cross) > _EPSILON * scale:
            continue
        if min(x1, x2) - _EPSILON <= lon <= max(x1, x2) + _EPSILON and (
            min(y1, y2) - _EPSILON <= lat <= max(y1, y2) + _EPSILON
        ):
            return True
    return False


def _polygon_contains(rings: Sequence[Sequence[Sequence[float]]], lon: float, lat: float) -> bool:
    if not rings:
        return False
    outer = rings[0]
    if not (_ring_contains(outer, lon, lat) or _point_on_ring(outer, lon, lat)):
        return False
    for hole in rings[1:]:
        if _ring_contains(hole, lon, lat) and not _point_on_ring(hole, lon, lat):
            return False
    return True


def point_in_geometry(lon: float, lat: float, geometry: dict[str, Any]) -> bool:
    """Point-in-polygon for Polygon and MultiPolygon (holes included)."""
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates") or []
    if geometry_type == "Polygon":
        return _polygon_contains(coordinates, lon, lat)
    if geometry_type == "MultiPolygon":
        return any(_polygon_contains(polygon, lon, lat) for polygon in coordinates)
    raise SimulationDataError(
        f"The stored city boundary uses an unsupported geometry type ({geometry_type})."
    )


# --------------------------------------------------------------------------- #
# File readers                                                                #
# --------------------------------------------------------------------------- #


def _read_yaml(path: Path, label: str) -> dict[str, Any]:
    if not path.exists():
        raise SimulationDataError(f"Required configuration for {label} is missing.")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, OSError) as exc:
        raise SimulationDataError(f"Required configuration for {label} could not be read.") from exc
    if not isinstance(raw, dict):
        raise SimulationDataError(f"Required configuration for {label} is malformed.")
    return raw


def _load_walking_speed_m_per_min(path: Path) -> float:
    raw = _read_yaml(path, "walking speed")
    speeds = raw.get("walking_speeds_kmh") or {}
    kmh = speeds.get("baseline")
    if not isinstance(kmh, (int, float)) or not math.isfinite(float(kmh)) or float(kmh) <= 0:
        raise SimulationDataError("The walking speed configured for the analysis is missing.")
    return float(kmh) * 1000.0 / 60.0


def _load_score_config(path: Path) -> ScoreConfig:
    raw = _read_yaml(path, "the accessibility score")
    section = raw.get("accessibility") or {}
    raw_weights = section.get("time_band_weights") or {}
    raw_targets = section.get("category_targets") or {}
    raw_cat_weights = section.get("category_weights") or {}
    try:
        weights = {int(k): float(v) for k, v in raw_weights.items()}
        targets = {str(k): float(v) for k, v in raw_targets.items()}
        cat_weights = {str(k): float(v) for k, v in raw_cat_weights.items()}
    except (TypeError, ValueError) as exc:
        raise SimulationDataError("The configured accessibility score is malformed.") from exc
    if not weights or not targets or not cat_weights:
        raise SimulationDataError("The configured accessibility score is incomplete.")
    for category in CATEGORIES:
        if category not in targets or category not in cat_weights:
            raise SimulationDataError(
                f"The configured accessibility score has no target for '{category}'."
            )
    return ScoreConfig(
        time_band_weights=weights,
        category_targets=targets,
        category_weights=cat_weights,
    )


def _load_limited_access_threshold(path: Path) -> float:
    raw = _read_yaml(path, "limited access")
    scenarios = raw.get("underserved_scenarios") or {}
    entry = scenarios.get("low_accessibility_score") or {}
    value = entry.get("min_score")
    if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise SimulationDataError("The configured limited-access threshold is missing.")
    return float(value)


def _read_gpkg_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise SimulationDataError("The accessibility data for this area is not available.")
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise SimulationDataError("The accessibility data for this area could not be opened.") from exc
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT table_name FROM gpkg_contents WHERE data_type='features' LIMIT 1"
        ).fetchone()
        if not row:
            raise SimulationDataError("The accessibility data for this area is not readable.")
        table_name = row[0]
        cur.execute(f'SELECT * FROM "{table_name}"')
        columns = [description[0] for description in cur.description]
        return [dict(zip(columns, record)) for record in cur.fetchall()]
    except sqlite3.Error as exc:
        raise SimulationDataError("The accessibility data for this area could not be read.") from exc
    finally:
        conn.close()


def _read_json(path: Path, label: str) -> dict[str, Any]:
    if not path.exists():
        raise SimulationDataError(f"The {label} for this area is not available.")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise SimulationDataError(f"The {label} for this area could not be read.") from exc
    if not isinstance(raw, dict):
        raise SimulationDataError(f"The {label} for this area is malformed.")
    return raw


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _count(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------- #
# Area loading                                                                #
# --------------------------------------------------------------------------- #


def _require_columns(columns: set[str]) -> None:
    required = {"origin_id", "orig_lon", "orig_lat", "origin_status", "allocated_population"}
    required |= {f"reachable_total_{threshold}m" for threshold in THRESHOLDS}
    required |= {f"reachable_{category}_{threshold}m" for category in CATEGORIES for threshold in THRESHOLDS}
    required |= {f"nearest_{category}_time_min" for category in CATEGORIES}
    required |= {f"nearest_{category}_dist_m" for category in CATEGORIES}
    missing = sorted(required - columns)
    if missing:
        raise SimulationDataError(
            f"Accessibility data for this area is incomplete ({len(missing)} required fields missing)."
        )


def _build_origins(rows: list[dict[str, Any]]) -> tuple[Origin, ...]:
    origins: list[Origin] = []
    for row in rows:
        if row.get("origin_status") != "valid":
            continue
        lon = _optional_float(row.get("orig_lon"))
        lat = _optional_float(row.get("orig_lat"))
        origin_id = row.get("origin_id")
        if lon is None or lat is None or not isinstance(origin_id, str):
            continue
        population = _optional_float(row.get("allocated_population")) or 0.0
        counts = {
            category: {
                threshold: _count(row.get(f"reachable_{category}_{threshold}m"))
                for threshold in THRESHOLDS
            }
            for category in CATEGORIES
        }
        total_counts = {
            threshold: _count(row.get(f"reachable_total_{threshold}m")) for threshold in THRESHOLDS
        }
        nearest_time = {
            category: _optional_float(row.get(f"nearest_{category}_time_min"))
            for category in CATEGORIES
        }
        nearest_dist = {
            category: _optional_float(row.get(f"nearest_{category}_dist_m"))
            for category in CATEGORIES
        }
        origins.append(
            Origin(
                origin_id=origin_id,
                lon=lon,
                lat=lat,
                population=population,
                counts=counts,
                total_counts=total_counts,
                nearest_time=nearest_time,
                nearest_dist=nearest_dist,
            )
        )
    if not origins:
        raise SimulationDataError("This area has no walkable home locations to simulate.")
    return tuple(origins)


def _load_pois(path: Path) -> dict[str, tuple[tuple[float, float], ...]]:
    raw = _read_json(path, "service locations")
    collected: dict[str, list[tuple[float, float]]] = {category: [] for category in CATEGORIES}
    for feature in raw.get("features") or []:
        properties = feature.get("properties") or {}
        category = properties.get("category")
        if category not in collected:
            continue
        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "Point":
            continue
        coordinates = geometry.get("coordinates") or []
        if len(coordinates) < 2:
            continue
        lon = _optional_float(coordinates[0])
        lat = _optional_float(coordinates[1])
        if lon is None or lat is None:
            continue
        collected[category].append((lon, lat))
    return {category: tuple(points) for category, points in collected.items()}


def _load_boundary(path: Path) -> dict[str, Any]:
    raw = _read_json(path, "city boundary")
    features = raw.get("features") or []
    if not features:
        raise SimulationDataError("The city boundary for this area is not available.")
    geometry = features[0].get("geometry") or {}
    if geometry.get("type") not in {"Polygon", "MultiPolygon"}:
        raise SimulationDataError("The city boundary for this area is not a polygon.")
    return geometry


def _nearest_distance_m(lon: float, lat: float, points: Sequence[tuple[float, float]]) -> float:
    best = math.inf
    for point_lon, point_lat in points:
        # Latitude alone is a lower bound on the great-circle distance.
        if abs(point_lat - lat) * _METRES_PER_DEGREE_LAT > best:
            continue
        distance = haversine_m(lon, lat, point_lon, point_lat)
        if distance < best:
            best = distance
    return best


def _clamp_detour(value: float) -> float:
    return max(MIN_DETOUR_FACTOR, min(MAX_DETOUR_FACTOR, value))


def _calibrate(
    origins: Sequence[Origin],
    pois: dict[str, tuple[tuple[float, float], ...]],
    walking_speed_m_per_min: float,
) -> tuple[dict[str, float], dict[str, int], tuple[str, ...], dict[str, dict[str, Any]]]:
    """Fit one walking detour factor per category and record its error."""
    nearest_straight_m: dict[str, list[float | None]] = {}
    samples: dict[str, int] = {}
    per_category: dict[str, float] = {}

    for category in CATEGORIES:
        points = pois.get(category) or ()
        if not points:
            samples[category] = 0
            continue
        straight = [
            None
            if origin.nearest_dist[category] is None
            else _nearest_distance_m(origin.lon, origin.lat, points)
            for origin in origins
        ]
        nearest_straight_m[category] = straight
        ratios: list[float] = []
        for origin, distance in zip(origins, straight):
            recorded = origin.nearest_dist[category]
            if recorded is None or distance is None or distance < _MIN_RATIO_DISTANCE_M:
                continue
            ratios.append(recorded / distance)
        samples[category] = len(ratios)
        if len(ratios) >= MIN_CALIBRATION_SAMPLES:
            per_category[category] = _clamp_detour(median(ratios))

    area_median = median(per_category.values()) if per_category else None
    factors: dict[str, float] = {}
    fallback: list[str] = []
    for category in CATEGORIES:
        if category in per_category:
            factors[category] = per_category[category]
        elif area_median is not None:
            factors[category] = _clamp_detour(float(area_median))
            fallback.append(category)
        else:
            factors[category] = DEFAULT_DETOUR_FACTOR
            fallback.append(category)

    calibration: dict[str, dict[str, Any]] = {}
    for category in CATEGORIES:
        straight = nearest_straight_m.get(category)
        errors: list[float] = []
        if straight is not None:
            for origin, distance in zip(origins, straight):
                recorded_time = origin.nearest_time[category]
                if distance is None or recorded_time is None:
                    continue
                predicted = distance * factors[category] / walking_speed_m_per_min
                errors.append(abs(predicted - recorded_time))
        calibration[category] = {
            "detour_factor": round(factors[category], 4),
            "detour_samples": samples.get(category, 0),
            "used_area_fallback": category in fallback,
            "error_samples": len(errors),
            "median_abs_error_min": round(median(errors), 2) if errors else None,
            "within_2min_share": (
                round(sum(1 for error in errors if error <= 2.0) / len(errors), 3)
                if errors
                else None
            ),
        }
    return factors, samples, tuple(fallback), calibration


def _build_area_data(
    data_dir: Path,
    study_areas_config: Path,
    walkability_config: Path,
    accessibility_config: Path,
    equity_config: Path,
    area_id: str,
) -> AreaData:
    areas = _read_yaml(study_areas_config, "the study areas")
    area_config = (areas.get("study_areas") or {}).get(area_id)
    if area_config is None:
        raise AreaNotFoundError(f"Study area '{area_id}' is not configured.")
    if area_config.get("collection_status") == "pending_boundary":
        raise AreaPendingError(
            f"Study area '{area_id}' has status 'pending_boundary' and no verified boundary or outputs."
        )

    rows = _read_gpkg_rows(
        data_dir / "processed" / "population" / f"{area_id}_population_by_origin.gpkg"
    )
    if not rows:
        raise SimulationDataError("The population data for this area is empty.")
    _require_columns(set(rows[0].keys()))
    origins = _build_origins(rows)

    pois = _load_pois(data_dir / "processed" / "pois" / f"{area_id}_pois.geojson")
    boundary = _load_boundary(data_dir / "processed" / "boundaries" / f"{area_id}.geojson")
    walking_speed = _load_walking_speed_m_per_min(accessibility_config)
    score_config = _load_score_config(walkability_config)
    limited_access_threshold = _load_limited_access_threshold(equity_config)

    factors, samples, fallback, calibration = _calibrate(origins, pois, walking_speed)
    return AreaData(
        area_id=area_id,
        name=str(area_config.get("name") or area_id),
        origins=origins,
        pois=pois,
        boundary=boundary,
        detour_factors=factors,
        detour_samples=samples,
        fallback_categories=fallback,
        walking_speed_m_per_min=walking_speed,
        score_config=score_config,
        limited_access_threshold=limited_access_threshold,
        calibration=calibration,
    )


@lru_cache(maxsize=8)
def _area_data_cached(
    data_dir: str,
    study_areas_config: str,
    walkability_config: str,
    accessibility_config: str,
    equity_config: str,
    area_id: str,
) -> AreaData:
    return _build_area_data(
        Path(data_dir),
        Path(study_areas_config),
        Path(walkability_config),
        Path(accessibility_config),
        Path(equity_config),
        area_id,
    )


# --------------------------------------------------------------------------- #
# Simulation                                                                  #
# --------------------------------------------------------------------------- #


def _initial_state(origin: Origin) -> _State:
    return _State(
        origin=origin,
        counts={
            category: dict(origin.counts[category]) for category in CATEGORIES
        },
        total_counts=dict(origin.total_counts),
        nearest_time=dict(origin.nearest_time),
    )


def _accessibility_score(counts: dict[str, dict[int, int]], config: ScoreConfig) -> float:
    total = 0.0
    for threshold, band_weight in config.time_band_weights.items():
        band = 0.0
        for category, target in config.category_targets.items():
            if target <= 0:
                continue
            reached = counts.get(category, {}).get(threshold, 0)
            band += config.category_weights[category] * min(reached / target, 1.0) * 100.0
        total += band_weight * band
    return round(total, 4)


def _measure(residents: float, total_population: float) -> dict[str, float]:
    pct = (residents / total_population * 100.0) if total_population > 0 else 0.0
    return {"residents": round(residents, 2), "pct": round(pct, 2)}


def _summarize(
    states: Sequence[_State], total_population: float, data: AreaData
) -> dict[str, Any]:
    within = {
        threshold: sum(
            state.origin.population for state in states if state.total_counts[threshold] > 0
        )
        for threshold in THRESHOLDS
    }
    no_service = sum(
        state.origin.population for state in states if state.total_counts[15] == 0
    )
    limited = sum(
        state.origin.population
        for state in states
        if _accessibility_score(state.counts, data.score_config)
        < data.limited_access_threshold
    )
    return {
        "within": within,
        "no_service_15_min": no_service,
        "limited_access": limited,
    }


def _best_improvement(state: _State, categories: Sequence[str]) -> dict[str, Any] | None:
    best: dict[str, Any] | None = None
    for category in categories:
        before = state.origin.nearest_time[category]
        after = state.nearest_time[category]
        if after is None:
            continue
        baseline = before if before is not None else CUTOFF_MIN
        saved = baseline - after
        if saved <= _EPSILON:
            continue
        if best is None or saved > float(best["minutes_saved"]):
            best = {
                "category": category,
                "minutes_saved": saved,
                "minutes_before": before,
                "minutes_after": after,
            }
    return best


def _calibration_note(data: AreaData, categories: Sequence[str]) -> str:
    notes: list[str] = []
    for category in categories:
        calibration = data.calibration.get(category) or {}
        samples = int(calibration.get("error_samples") or 0)
        error = calibration.get("median_abs_error_min")
        if samples < MIN_CALIBRATION_SAMPLES or error is None:
            notes.append(f"{category} has too few recorded walking times to check the estimate")
        elif float(error) > LARGE_CALIBRATION_ERROR_MIN:
            notes.append(
                f"{category} differs from the recorded walking times by a median of "
                f"{float(error):.1f} minutes"
            )
    if not notes:
        return ""
    return " Calibration warning: " + "; ".join(notes) + "."


def simulate_area(data: AreaData, facilities: Sequence[Facility]) -> dict[str, Any]:
    """Apply the facilities to a loaded area and return before/after metrics."""
    categories = sorted({facility.category for facility in facilities})
    total_population = sum(origin.population for origin in data.origins)

    states = [_initial_state(origin) for origin in data.origins]
    before = _summarize(states, total_population, data)

    improvements: list[dict[str, Any]] = []
    for state in states:
        changed = False
        for facility in facilities:
            distance = haversine_m(
                state.origin.lon, state.origin.lat, facility.lon, facility.lat
            )
            new_time = (
                distance * data.detour_factors[facility.category] / data.walking_speed_m_per_min
            )
            if new_time > CUTOFF_MIN:
                continue
            current = state.nearest_time[facility.category]
            if current is not None and new_time >= current:
                continue
            state.nearest_time[facility.category] = new_time
            for threshold in THRESHOLDS:
                if new_time <= threshold:
                    state.counts[facility.category][threshold] += 1
                    state.total_counts[threshold] += 1
            changed = True
        if changed:
            improvement = _best_improvement(state, categories)
            if improvement is not None:
                improvements.append(
                    {
                        "origin": state.origin,
                        "category": improvement["category"],
                        "minutes_saved": improvement["minutes_saved"],
                        "minutes_before": improvement["minutes_before"],
                        "minutes_after": improvement["minutes_after"],
                    }
                )

    after = _summarize(states, total_population, data)

    # Residents who could reach at least one of the added kinds of service before
    # and after, so an answer never has to add per-kind figures up by itself.
    affected_before = sum(
        origin.population
        for origin in data.origins
        if any(origin.counts[category][15] > 0 for category in categories)
    )
    affected_after = sum(
        state.origin.population
        for state in states
        if any(state.counts[category][15] > 0 for category in categories)
    )

    hypothetical = [category for category in categories if not data.pois.get(category)]
    by_category = []
    for category in categories:
        residents_before = sum(
            origin.population for origin in data.origins if origin.counts[category][15] > 0
        )
        residents_after = sum(
            state.origin.population for state in states if state.counts[category][15] > 0
        )
        by_category.append(
            {
                "category": category,
                "residents_within_15_min_before": round(residents_before, 2),
                "residents_within_15_min_after": round(residents_after, 2),
                "additional_residents": round(residents_after - residents_before, 2),
                "hypothetical": category in hypothetical,
            }
        )

    improvements.sort(
        key=lambda item: (-item["origin"].population, -item["minutes_saved"])
    )
    features = []
    for item in improvements[:BENEFICIARY_FEATURE_LIMIT]:
        origin: Origin = item["origin"]
        minutes_before = item["minutes_before"]
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [origin.lon, origin.lat]},
                "properties": {
                    "origin_id": origin.origin_id,
                    "residents": round(origin.population, 2),
                    "minutes_saved": round(float(item["minutes_saved"]), 2),
                    "minutes_before": None if minutes_before is None else round(minutes_before, 2),
                    "minutes_after": round(float(item["minutes_after"]), 2),
                    "category": item["category"],
                },
            }
        )

    method = (
        "Estimate only: each new place is linked to homes by a straight line lengthened by "
        "the walking detour measured in this city, not by a real walking route on the street "
        "network. Only access to services is recalculated; walkability scores are unchanged."
        + _calibration_note(data, categories)
    )

    return {
        "area_id": data.area_id,
        "name": data.name,
        "method": method,
        "facilities": [
            {"category": facility.category, "lat": facility.lat, "lon": facility.lon}
            for facility in facilities
        ],
        "hypothetical_categories": hypothetical,
        "affected_categories": categories,
        "within_5_min": {
            "before": _measure(before["within"][5], total_population),
            "after": _measure(after["within"][5], total_population),
        },
        "within_10_min": {
            "before": _measure(before["within"][10], total_population),
            "after": _measure(after["within"][10], total_population),
        },
        "within_15_min": {
            "before": _measure(before["within"][15], total_population),
            "after": _measure(after["within"][15], total_population),
        },
        "affected_within_15_min": {
            "before": _measure(affected_before, total_population),
            "after": _measure(affected_after, total_population),
            "additional": _measure(affected_after - affected_before, total_population),
        },
        "no_service_15_min": {
            "before": _measure(before["no_service_15_min"], total_population),
            "after": _measure(after["no_service_15_min"], total_population),
        },
        "limited_access": {
            "before": _measure(before["limited_access"], total_population),
            "after": _measure(after["limited_access"], total_population),
        },
        "by_category": by_category,
        "beneficiaries": {
            "type": "FeatureCollection",
            "features": features,
        },
        "metadata": {
            "walking_speed_m_per_min": round(data.walking_speed_m_per_min, 2),
            "detour_factors": {
                category: round(data.detour_factors[category], 4) for category in CATEGORIES
            },
            "detour_sample_counts": dict(data.detour_samples),
            "fallback_categories": list(data.fallback_categories),
            "calibration": data.calibration,
            "valid_origin_count": len(data.origins),
            "improved_origin_count": len(improvements),
            "beneficiary_feature_count": len(features),
            "beneficiary_feature_limit": BENEFICIARY_FEATURE_LIMIT,
            "population_total": round(total_population, 2),
            "limited_access_threshold": data.limited_access_threshold,
        },
    }


# --------------------------------------------------------------------------- #
# Service                                                                     #
# --------------------------------------------------------------------------- #


class SimulatorService:
    """Validate a what-if request against served data and simulate its effect."""

    def __init__(
        self,
        data_service: DataService | None = None,
        walkability_config: Path | None = None,
        accessibility_config: Path | None = None,
        equity_config: Path | None = None,
    ) -> None:
        self._data_service = data_service or DataService()
        self._walkability_config = walkability_config or settings.WALKABILITY_CONFIG
        self._accessibility_config = accessibility_config or settings.ACCESSIBILITY_CONFIG
        self._equity_config = equity_config or settings.EQUITY_CONFIG

    def area_data(self, area_id: str) -> AreaData:
        self._data_service._require_active_area(area_id)  # noqa: SLF001 - shared area registry
        return _area_data_cached(
            str(self._data_service.data_dir),
            str(self._data_service.study_areas_config),
            str(self._walkability_config),
            str(self._accessibility_config),
            str(self._equity_config),
            area_id,
        )

    def simulate(self, area_id: str, facilities: Sequence[Facility]) -> dict[str, Any]:
        data = self.area_data(area_id)
        if not facilities:
            raise SimulationInputError("Place at least one service on the map.", code="NO_FACILITIES")
        if len(facilities) > MAX_FACILITIES:
            raise SimulationInputError(
                f"Place at most {MAX_FACILITIES} services at a time.",
                code="TOO_MANY_FACILITIES",
            )
        for index, facility in enumerate(facilities, start=1):
            if facility.category not in CATEGORIES:
                raise SimulationInputError(
                    f"'{facility.category}' is not a service type this simulator supports.",
                    code="UNKNOWN_CATEGORY",
                )
            if not math.isfinite(facility.lat) or not math.isfinite(facility.lon):
                raise SimulationInputError(
                    f"Place {index} does not have a usable location.",
                    code="INVALID_COORDINATES",
                )
            if not point_in_geometry(facility.lon, facility.lat, data.boundary):
                raise SimulationInputError(
                    f"Place {index} is outside the {data.name} boundary. "
                    f"Please choose a spot inside the city.",
                    code="OUTSIDE_CITY",
                )
        return simulate_area(data, facilities)

    def cities_containing(
        self, lat: float, lon: float, exclude: str | None = None
    ) -> list[dict[str, str]]:
        """Supported cities whose stored boundary contains the point.

        Only the boundary file is read (not a whole city's walking data), and the
        answer is verified here, so a caller can say which city holds a point
        without guessing. Cities whose boundary cannot be read are skipped.
        """
        found: list[dict[str, str]] = []
        for area in self._data_service.list_areas():
            if not area.is_active or area.area_id == exclude:
                continue
            path = (
                self._data_service.data_dir
                / "processed"
                / "boundaries"
                / f"{area.area_id}.geojson"
            )
            try:
                boundary = _load_boundary(path)
                if not point_in_geometry(lon, lat, boundary):
                    continue
            except (SimulationDataError, OSError, ValueError):
                continue
            found.append({"area_id": area.area_id, "name": area.name})
        return found

    def calibration_report(self, area_id: str) -> list[dict[str, Any]]:
        """Predicted-versus-recorded nearest-time error for each category."""
        data = self.area_data(area_id)
        rows: list[dict[str, Any]] = []
        for category in CATEGORIES:
            calibration = data.calibration.get(category) or {}
            rows.append(
                {
                    "area_id": area_id,
                    "area_name": data.name,
                    "category": category,
                    "detour_factor": calibration.get("detour_factor"),
                    "detour_samples": calibration.get("detour_samples", 0),
                    "used_area_fallback": calibration.get("used_area_fallback", False),
                    "valid_origin_count": len(data.origins),
                    "error_samples": calibration.get("error_samples", 0),
                    "median_abs_error_min": calibration.get("median_abs_error_min"),
                    "within_2min_share": calibration.get("within_2min_share"),
                }
            )
        return rows

    def mapped_categories(self, area_id: str) -> list[str]:
        data = self.area_data(area_id)
        return [category for category in CATEGORIES if data.pois.get(category)]
