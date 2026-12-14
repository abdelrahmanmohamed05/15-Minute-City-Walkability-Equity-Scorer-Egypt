"""Read-only tools the city assistant is allowed to call.

Every tool is a thin wrapper over an existing service: no new analysis is
performed here. Outputs are compact summaries (never a whole GeoJSON layer),
and an unknown or pending study area is returned as an error object instead of
raising, so the model can answer honestly rather than fail the request.

Field names use the same friendly wording as the frontend (see
``frontend/lib/presentation/labels.ts``) so the model never has to invent
plain-language names for internal metrics.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from app.services.data_loader import (
    AreaNotFoundError,
    AreaPendingError,
    DatasetMissingError,
    DataService,
)
from app.services.ml_api_service import MLAPIService, get_ml_api_service
from app.services.simulator_service import (
    CATEGORIES,
    MAX_FACILITIES,
    Facility,
    SimulationDataError,
    SimulationInputError,
    SimulatorService,
)

logger = logging.getLogger(__name__)

#: OpenAI-style function schemas offered to the model.
TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_city_summary",
            "description": (
                "Overview of one city: walkability score out of 100, the four factors behind "
                "it, population, and how complete the data is."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "area_id": {
                        "type": "string",
                        "description": "City identifier, e.g. nasr_city, heliopolis, obour_city.",
                    }
                },
                "required": ["area_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_category_access",
            "description": (
                "How many homes can reach each kind of everyday service within a 15-minute walk, "
                "and which kinds of services are not on open maps yet."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "area_id": {"type": "string", "description": "City identifier."}
                },
                "required": ["area_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_equity_overview",
            "description": (
                "How evenly access is spread across a city: fairness level, the share of residents "
                "with no service within 15 minutes, and population figures."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "area_id": {"type": "string", "description": "City identifier."}
                },
                "required": ["area_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_neighborhood_types",
            "description": (
                "Groups of neighbourhoods in one city with the share of locations they hold and "
                "their average standing on the four walkability factors."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "area_id": {"type": "string", "description": "City identifier."}
                },
                "required": ["area_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_cities",
            "description": "Compare two to four cities on one single measure.",
            "parameters": {
                "type": "object",
                "properties": {
                    "area_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 2,
                        "maxItems": 4,
                        "description": "City identifiers to compare.",
                    },
                    "metric": {
                        "type": "string",
                        "enum": [
                            "walkability_score",
                            "population_weighted_walkability",
                            "no_service_within_15_min_pct",
                            "evenness_value",
                            "population_total",
                        ],
                        "description": "The single measure to compare.",
                    },
                },
                "required": ["area_ids", "metric"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_simulation",
            "description": (
                "Estimate how many more residents could reach a kind of service within a 15-minute "
                "walk if new places of that kind were added at the given coordinates. Needs an exact "
                "latitude and longitude for every place."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "area_id": {"type": "string", "description": "City identifier."},
                    "facilities": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": MAX_FACILITIES,
                        "items": {
                            "type": "object",
                            "properties": {
                                "category": {
                                    "type": "string",
                                    "enum": list(CATEGORIES),
                                    "description": "Kind of service to place.",
                                },
                                "lat": {
                                    "type": "number",
                                    "description": "Latitude in decimal degrees.",
                                },
                                "lon": {
                                    "type": "number",
                                    "description": "Longitude in decimal degrees.",
                                },
                            },
                            "required": ["category", "lat", "lon"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["area_id", "facilities"],
                "additionalProperties": False,
            },
        },
    },
]

#: Friendly service names, mirroring ``SERVICE_CATEGORY_META`` in labels.ts.
CATEGORY_LABELS: dict[str, str] = {
    "healthcare": "Healthcare",
    "education": "Schools",
    "grocery": "Food and groceries",
    "parks_recreation": "Parks and recreation",
    "public_transport": "Public transport",
}

#: Friendly factor names, mirroring ``WALKABILITY_FACTOR_LABELS`` in labels.ts.
FACTOR_LABELS: dict[str, str] = {
    "accessibility": "Access to services",
    "connectivity": "Street connectivity",
    "service_diversity": "Variety of services",
    "network_density": "Street density",
}

#: Short Arabic names, so an Arabic reply never transliterates a city wrongly.
CITY_ARABIC_NAMES: dict[str, str] = {
    "nasr_city": "مدينة نصر",
    "heliopolis": "مصر الجديدة",
    "obour_city": "مدينة العبور",
}

#: Fairness wording thresholds, mirroring ``fairnessOfAccess`` in labels.ts.
FAIRNESS_FAIR_BELOW = 0.3
FAIRNESS_UNEVEN_BELOW = 0.5

METRIC_LABELS: dict[str, str] = {
    "walkability_score": "Walkability score out of 100",
    "population_weighted_walkability": "Walkability score out of 100, weighted by where people live",
    "no_service_within_15_min_pct": "Share of residents with no service within a 15-minute walk (%)",
    "evenness_value": "Evenness of access (lower is more even)",
    "population_total": "Residents",
}


class ToolArgumentError(ValueError):
    """A tool was called with arguments this project cannot answer with."""


def _round(value: Any, digits: int = 1) -> float | None:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    if not math.isfinite(float(value)):
        return None
    return round(float(value), digits)


def _rounded_count(value: Any) -> int | None:
    """A whole number of residents, so the model never writes "5,528.0"."""
    rounded = _round(value)
    return None if rounded is None else int(round(rounded))


def _share_pct(residents: Any, total_population: Any) -> float | None:
    """A share of the city's residents, one decimal, or nothing."""
    count = _round(residents)
    total = _round(total_population)
    if count is None or not total:
        return None
    return _round(count / total * 100.0)


def _change_block(before: Any, after: Any) -> dict[str, float | None]:
    """A before/after pair with the change the assistant should quote.

    The change is computed from the already-rounded pair, so a quoted
    "81.5 to 88.2, up 6.7 points" always adds up exactly.
    """
    before_value = _round(before)
    after_value = _round(after)
    change = None
    if before_value is not None and after_value is not None:
        change = _round(after_value - before_value)
    return {"before": before_value, "after": after_value, "change_percentage_points": change}


def fairness_label(value: Any) -> str:
    """Plain-words fairness level for a concentration value."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "Not available"
    if value < FAIRNESS_FAIR_BELOW:
        return "Fair"
    if value < FAIRNESS_UNEVEN_BELOW:
        return "Uneven"
    return "Very uneven"


class AssistantTools:
    """Execute one named tool against the served data."""

    def __init__(
        self,
        data_service: DataService | None = None,
        ml_service: MLAPIService | None = None,
    ) -> None:
        self._data = data_service or DataService()
        self._ml = ml_service or get_ml_api_service()

    # ------------------------------------------------------------------ #
    # Public entry point                                                 #
    # ------------------------------------------------------------------ #

    def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Run one tool, returning an error object rather than raising."""
        handlers = {
            "get_city_summary": self._city_summary,
            "get_category_access": self._category_access,
            "get_equity_overview": self._equity_overview,
            "get_neighborhood_types": self._neighborhood_types,
            "compare_cities": self._compare_cities,
            "run_simulation": self._run_simulation,
        }
        handler = handlers.get(name)
        if handler is None:
            return {"error": "That question needs information this assistant cannot look up."}
        if not isinstance(arguments, dict):
            return {"error": "The request could not be understood."}
        try:
            return handler(arguments)
        except ToolArgumentError as exc:
            return {"error": str(exc)}
        except (AreaNotFoundError, AreaPendingError, DatasetMissingError):
            return self._area_error(arguments.get("area_id"))
        except Exception:  # pragma: no cover - defensive: never leak a traceback
            logger.warning("assistant tool failed (tool=%s)", name)
            return {"error": "That information could not be read just now."}

    # ------------------------------------------------------------------ #
    # Tools                                                              #
    # ------------------------------------------------------------------ #

    def _city_summary(self, args: dict[str, Any]) -> dict[str, Any]:
        area_id = self._require_area_id(args)
        overview = self._data.get_area_overview(area_id)
        walkability = overview.walkability
        factors = {
            FACTOR_LABELS.get(key, key.replace("_", " ")): _round(value)
            for key, value in (walkability.get("dimension_averages") or {}).items()
            if _round(value) is not None
        }
        return {
            "city": {
                "name": overview.area.name,
                "governorate": overview.area.governorate,
                "arabic_name": overview.area.arabic_name or None,
            },
            "walkability": {
                "average_score_out_of_100": _round(walkability.get("mean_walkability_score")),
                "middle_score_out_of_100": _round(walkability.get("median_walkability_score")),
                "share_of_homes_with_a_complete_score_pct": _round(
                    walkability.get("score_completeness_pct")
                ),
            },
            "factors_out_of_100": factors,
            "population": overview.population.get("total_boundary_population"),
            "not_on_open_maps": [
                CATEGORY_LABELS.get(key, key) for key in overview.sparse_categories
            ],
            "note": (
                "Scores are built only from services that are on open maps; a category with no "
                "mapped places is reported as not on open maps, not as missing in reality."
            ),
        }

    def _category_access(self, args: dict[str, Any]) -> dict[str, Any]:
        area_id = self._require_area_id(args)
        accessibility = self._data.get_accessibility(area_id)
        sparse = self._data.get_sparse_categories(area_id)
        categories = []
        for key, entry in (accessibility.by_category or {}).items():
            if not isinstance(entry, dict):
                continue
            item: dict[str, Any] = {
                "kind": CATEGORY_LABELS.get(key, key.replace("_", " ")),
            }
            if key in sparse:
                # No mapped places: report the wording only. A zero share would
                # read as "residents cannot reach it", which the data cannot say.
                item["on_open_maps"] = False
                item["note"] = "Not on open maps yet, so not counted in these figures."
            else:
                item["on_open_maps"] = True
                item["share_of_homes_within_15_min_pct"] = _round(
                    entry.get("pct_origins_with_access")
                )
                item["typical_minutes_to_the_nearest_one"] = _round(
                    entry.get("median_nearest_time_min")
                )
                item["average_number_reachable_within_15_min"] = _round(
                    entry.get("mean_reachable_15m"), 2
                )
            categories.append(item)
        return {
            "city": accessibility.name,
            "walking_speeds_kmh": _round(accessibility.walking_speed_kmh),
            "thresholds_min": list(accessibility.thresholds_min),
            "kinds_of_service": categories,
            "not_on_open_maps": [CATEGORY_LABELS.get(key, key) for key in sparse],
            "note": (
                "The share counts homes that can reach at least one place of that kind within a "
                "15-minute walk on the street network."
            ),
        }

    def _equity_overview(self, args: dict[str, Any]) -> dict[str, Any]:
        area_id = self._require_area_id(args)
        equity = self._data.get_equity(area_id)
        return {
            "city": equity.name,
            "population": {
                "residents_in_total": equity.total_boundary_population,
                "residents_counted_in_scores": equity.valid_allocated_population,
                "share_not_tied_to_a_home_pct": _round(equity.unassigned_population_pct),
                "population_estimate_year": equity.population_reference_year,
            },
            "walkability_weighted_by_where_people_live": _round(
                equity.population_weighted_walkability_score
            ),
            "access_weighted_by_where_people_live": _round(
                equity.population_weighted_accessibility_score
            ),
            "evenness": {
                "level": fairness_label(equity.gini_accessibility_score),
                "value_0_to_1": _round(equity.gini_accessibility_score, 2),
            },
            "no_service_within_15_min_pct": _round(equity.zero_access_population_pct),
            "limited_access_pct": _round(equity.low_accessibility_population_pct),
            "note": (
                "Population counts are modelled estimates for one reference year, not an official "
                "census."
            ),
        }

    def _neighborhood_types(self, args: dict[str, Any]) -> dict[str, Any]:
        area_id = self._require_area_id(args)
        try:
            clusters = self._ml.get_clusters(area_id, "dimension_level")
            explainability = self._ml.get_explainability(area_id, "dimension_level")
        except Exception:
            return {
                "available": False,
                "note": "Neighbourhood groupings are not available for this city.",
            }

        profiles = explainability.cluster_feature_profiles
        averages: dict[str, dict[str, float]] = {}
        for row in profiles.rows:
            label = str(row.get("cluster_label") or "")
            feature = str(row.get("feature") or "")
            mean = row.get("mean")
            if not label or not feature:
                continue
            try:
                value = float(mean)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(value):
                continue
            friendly = FACTOR_LABELS.get(feature)
            if friendly is None:
                lowered = feature.lower()
                for prefix, name in (
                    ("access", "Access to services"),
                    ("connect", "Street connectivity"),
                    ("divers", "Variety of services"),
                    ("variet", "Variety of services"),
                    ("densit", "Street density"),
                    ("network", "Street density"),
                ):
                    if prefix in lowered:
                        friendly = name
                        break
            if friendly is None:
                continue
            bucket = averages.setdefault(label, {})
            bucket[friendly] = value

        groups = []
        letters = "ABCDEFGH"
        for index, entry in enumerate(clusters.cluster_size_summary):
            if entry.is_noise:
                continue
            label = entry.cluster_label
            groups.append(
                {
                    "group": letters[index] if index < len(letters) else str(index + 1),
                    "share_of_locations_pct": _round(
                        entry.fraction * 100 if entry.fraction is not None else None
                    ),
                    "locations_counted": entry.n_origins,
                    "averages_out_of_100": {
                        key: _round(value) for key, value in averages.get(label, {}).items()
                    },
                }
            )
            if len(groups) >= len(letters):
                break

        return {
            "available": bool(groups),
            "city": area_id,
            "groups": groups,
            "note": (
                "These groups are an exploratory way of splitting the city's locations; they are "
                "not official neighbourhood boundaries and have no names of their own."
            ),
        }

    def _compare_cities(self, args: dict[str, Any]) -> dict[str, Any]:
        area_ids = args.get("area_ids")
        metric = args.get("metric")
        if not isinstance(area_ids, list) or not all(isinstance(a, str) for a in area_ids):
            raise ToolArgumentError("Two to four city identifiers are needed to compare cities.")
        area_ids = [area_id.strip() for area_id in area_ids if area_id.strip()]
        if len(area_ids) < 2 or len(area_ids) > 4:
            raise ToolArgumentError("Two to four city identifiers are needed to compare cities.")
        if metric not in METRIC_LABELS:
            raise ToolArgumentError("That measure cannot be compared.")

        rows = []
        for area_id in area_ids:
            try:
                rows.append({"city": area_id, "value": self._metric_value(area_id, metric)})
            except (AreaNotFoundError, AreaPendingError, DatasetMissingError):
                rows.append({"city": area_id, "value": None, "error": "No data for this city."})

        return {
            "measure": METRIC_LABELS[metric],
            "cities": rows,
            "note": "Only the values listed here can be compared; other measures were not read.",
        }

    def _metric_value(self, area_id: str, metric: str) -> float | int | None:
        if metric == "walkability_score":
            return _round(self._data.get_walkability(area_id).mean_walkability_score)
        if metric == "population_weighted_walkability":
            return _round(self._data.get_equity(area_id).population_weighted_walkability_score)
        if metric == "no_service_within_15_min_pct":
            return _round(self._data.get_equity(area_id).zero_access_population_pct)
        if metric == "evenness_value":
            return _round(self._data.get_equity(area_id).gini_accessibility_score, 2)
        if metric == "population_total":
            equity = self._data.get_equity(area_id)
            return int(round(equity.total_boundary_population))
        raise ToolArgumentError("That measure cannot be compared.")

    def _run_simulation(self, args: dict[str, Any]) -> dict[str, Any]:
        area_id = self._require_area_id(args)
        facilities_arg = args.get("facilities")
        if not isinstance(facilities_arg, list) or not facilities_arg:
            raise ToolArgumentError("At least one place is needed to run a what-if.")
        if len(facilities_arg) > MAX_FACILITIES:
            raise ToolArgumentError(f"At most {MAX_FACILITIES} places can be added at a time.")

        facilities: list[Facility] = []
        for item in facilities_arg:
            if not isinstance(item, dict):
                raise ToolArgumentError("Every place needs a kind of service and coordinates.")
            category = item.get("category")
            if category not in CATEGORIES:
                raise ToolArgumentError("That kind of service cannot be simulated.")
            lat, lon = item.get("lat"), item.get("lon")
            if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
                raise ToolArgumentError(
                    "An exact latitude and longitude are needed for every place."
                )
            if not (math.isfinite(lat) and math.isfinite(lon)):
                raise ToolArgumentError("The coordinates must be real numbers.")
            if not -90.0 <= lat <= 90.0 or not -180.0 <= lon <= 180.0:
                raise ToolArgumentError("Those coordinates are outside the valid range.")
            facilities.append(Facility(category=category, lat=float(lat), lon=float(lon)))

        try:
            result = SimulatorService(self._data).simulate(area_id, facilities)
        except SimulationInputError as exc:
            if getattr(exc, "code", "") == "OUTSIDE_CITY":
                return self._outside_city(area_id, facilities)
            return {"error": str(exc)}
        except SimulationDataError:
            return {"error": "That city does not have the data needed for a what-if."}

        total_population = (result.get("metadata") or {}).get("population_total")
        affected = result["affected_within_15_min"]
        no_service = result["no_service_15_min"]

        by_kind = []
        for entry in result["by_category"]:
            by_kind.append(
                {
                    "kind": CATEGORY_LABELS.get(entry["category"], entry["category"]),
                    "additional_residents_within_15_min": _rounded_count(
                        entry["additional_residents"]
                    ),
                    "share_within_15_min_pct": _change_block(
                        _share_pct(entry["residents_within_15_min_before"], total_population),
                        _share_pct(entry["residents_within_15_min_after"], total_population),
                    ),
                    "what_if_only": bool(entry["hypothetical"]),
                }
            )

        return {
            "estimate": True,
            "city": result["name"],
            "places_added": [
                {
                    "kind_of_service": CATEGORY_LABELS.get(item.category, item.category),
                    "latitude": round(item.lat, 6),
                    "longitude": round(item.lon, 6),
                }
                for item in facilities
            ],
            # Every figure below is ready to quote: the assistant must not add,
            # subtract or average any of them itself.
            "additional_residents_within_15_min": _rounded_count(
                affected["additional"]["residents"]
            ),
            "share_within_15_min_pct": _change_block(
                _share_pct(affected["before"]["residents"], total_population),
                _share_pct(affected["after"]["residents"], total_population),
            ),
            "additional_residents_no_longer_without_service": _rounded_count(
                no_service["before"]["residents"] - no_service["after"]["residents"]
            ),
            "residents_still_without_service": _rounded_count(
                no_service["after"]["residents"]
            ),
            "by_kind_of_service": by_kind,
            "note": (
                "This is an estimate based on walking distances, not a measured result, and it "
                "does not change the city's walkability or fairness figures. Quote these figures "
                "as given; do not add, subtract or average them yourself."
            ),
        }

    def _outside_city(self, area_id: str, facilities: list[Facility]) -> dict[str, Any]:
        """A plain message for a point the chosen city does not contain.

        No error code and no raw validation text, so the model can repeat the
        sentence; the echoed point keeps the visitor's coordinates grounded.
        """
        simulator = SimulatorService(self._data)
        try:
            city_name = simulator.area_data(area_id).name
        except Exception:  # pragma: no cover - the area was validated already
            city_name = area_id
        point = facilities[0]
        elsewhere = simulator.cities_containing(point.lat, point.lon, area_id)
        response: dict[str, Any] = {
            "error": f"That location is outside {city_name}.",
            "outside_selected_city": True,
            "selected_city": city_name,
            "point": {"latitude": round(point.lat, 6), "longitude": round(point.lon, 6)},
            "message": (
                f"The visitor's point is outside {city_name}. Tell them plainly that the "
                "location is outside this city, and that they can try another point or pick "
                "the right city."
            ),
        }
        arabic_selected = CITY_ARABIC_NAMES.get(area_id)
        if arabic_selected:
            response["selected_city_in_arabic"] = arabic_selected
        if elsewhere:
            other = elsewhere[0]
            response["other_city_contains_point"] = other["name"]
            response["message"] = (
                f"The visitor's point is outside {city_name} but inside {other['name']}. Tell "
                f"them it is outside the selected city, and that they can pick {other['name']} "
                "to run this what-if."
            )
            arabic_other = CITY_ARABIC_NAMES.get(other["area_id"])
            if arabic_other:
                response["other_city_contains_point_in_arabic"] = arabic_other
        return response

    # ------------------------------------------------------------------ #
    # Helpers                                                            #
    # ------------------------------------------------------------------ #

    def _require_area_id(self, args: dict[str, Any]) -> str:
        area_id = args.get("area_id")
        if not isinstance(area_id, str) or not area_id.strip():
            raise ToolArgumentError("A city identifier is needed.")
        area_id = area_id.strip()
        known = {area.area_id: area for area in self._data.list_areas()}
        area = known.get(area_id)
        if area is None:
            raise AreaNotFoundError(f"Unknown city '{area_id}'.")
        if not area.is_active or area.boundary_status == "pending_boundary":
            raise AreaPendingError(f"City '{area_id}' has no walking data yet.")
        return area_id

    def _area_error(self, area_id: Any) -> dict[str, Any]:
        available: list[str] = []
        try:
            available = [area.area_id for area in self._data.list_areas() if area.is_active]
        except Exception:  # pragma: no cover - defensive
            available = []
        return {
            "error": "That information is not available for this city.",
            "available_cities": available,
        }


def execute_tool(
    name: str,
    arguments: dict[str, Any],
    tools: AssistantTools,
) -> dict[str, Any]:
    """Module-level convenience wrapper around :class:`AssistantTools`."""
    return tools.execute(name, arguments)
