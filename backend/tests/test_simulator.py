"""Contract, rule, and calibration tests for the what-if service simulator."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services.data_loader import DataService
from app.services.simulator_service import (
    CATEGORIES,
    AreaData,
    Facility,
    Origin,
    ScoreConfig,
    SimulatorService,
    point_in_geometry,
    simulate_area,
)

client = TestClient(app)

AREAS = ("obour_city", "heliopolis", "nasr_city")
ZERO = {category: {5: 0, 10: 0, 15: 0} for category in CATEGORIES}
ZERO_TOTAL = {5: 0, 10: 0, 15: 0}
BOUNDARY = {
    "type": "Polygon",
    "coordinates": [
        [[31.0, 30.0], [31.2, 30.0], [31.2, 30.2], [31.0, 30.2], [31.0, 30.0]]
    ],
}


def _score_config() -> ScoreConfig:
    return ScoreConfig(
        time_band_weights={5: 0.2, 10: 0.3, 15: 0.5},
        category_targets={
            "healthcare": 2,
            "education": 2,
            "grocery": 3,
            "parks_recreation": 2,
            "public_transport": 3,
        },
        category_weights={category: 0.2 for category in CATEGORIES},
    )


def _origin(
    origin_id: str,
    lon: float,
    lat: float,
    population: float,
    counts: dict[str, dict[int, int]] | None = None,
) -> Origin:
    resolved = counts or {category: dict(ZERO[category]) for category in CATEGORIES}
    total = {
        threshold: sum(category_counts[threshold] for category_counts in resolved.values())
        for threshold in (5, 10, 15)
    }
    return Origin(
        origin_id=origin_id,
        lon=lon,
        lat=lat,
        population=population,
        counts=resolved,
        total_counts=total,
        nearest_time={category: None for category in CATEGORIES},
        nearest_dist={category: None for category in CATEGORIES},
    )


def _synthetic_area(
    origins: list[Origin],
    pois: dict[str, tuple[tuple[float, float], ...]] | None = None,
) -> AreaData:
    calibration = {
        category: {
            "detour_factor": 1.3,
            "detour_samples": 0,
            "used_area_fallback": True,
            "error_samples": 0,
            "median_abs_error_min": None,
            "within_2min_share": None,
        }
        for category in CATEGORIES
    }
    return AreaData(
        area_id="toy_area",
        name="Toy City",
        origins=tuple(origins),
        pois=pois or {category: () for category in CATEGORIES},
        boundary=BOUNDARY,
        detour_factors={category: 1.3 for category in CATEGORIES},
        detour_samples={category: 0 for category in CATEGORIES},
        fallback_categories=CATEGORIES,
        walking_speed_m_per_min=80.0,
        score_config=_score_config(),
        limited_access_threshold=30.0,
        calibration=calibration,
    )


def _population_rows(area_id: str) -> list[dict[str, object]]:
    path = settings.DATA_DIR / "processed" / "population" / f"{area_id}_population_by_origin.gpkg"
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        table = conn.execute(
            "SELECT table_name FROM gpkg_contents WHERE data_type='features' LIMIT 1"
        ).fetchone()[0]
        cursor = conn.execute(f'SELECT * FROM "{table}"')
        columns = [description[0] for description in cursor.description]
        return [dict(zip(columns, record)) for record in cursor.fetchall()]
    finally:
        conn.close()


def _boundary_geometry(area_id: str) -> dict[str, object]:
    path = settings.DATA_DIR / "processed" / "boundaries" / f"{area_id}.geojson"
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload["features"][0]["geometry"]


def _zero_access_origin(area_id: str) -> tuple[str, float, float, float]:
    geometry = _boundary_geometry(area_id)
    rows = [
        row
        for row in _population_rows(area_id)
        if row["origin_status"] == "valid" and row["reachable_total_15m"] == 0
    ]
    rows.sort(key=lambda row: float(row["allocated_population"] or 0.0), reverse=True)
    for row in rows:
        lon = float(row["orig_lon"])
        lat = float(row["orig_lat"])
        if point_in_geometry(lon, lat, geometry):
            return str(row["origin_id"]), lon, lat, float(row["allocated_population"] or 0.0)
    raise AssertionError(f"No zero-access origin inside the {area_id} boundary.")


# --------------------------------------------------------------------------- #
# Simulation rules (synthetic areas)                                          #
# --------------------------------------------------------------------------- #


def test_facility_next_to_zero_access_origin_improves_it() -> None:
    origin = _origin("a", 31.0, 30.0, 100.0)
    result = simulate_area(_synthetic_area([origin]), [Facility("healthcare", 30.0, 31.0)])

    assert result["within_15_min"]["before"]["residents"] == 0.0
    assert result["within_15_min"]["after"]["residents"] == 100.0
    assert result["no_service_15_min"]["after"]["residents"] == 0.0
    features = result["beneficiaries"]["features"]
    assert len(features) == 1
    assert features[0]["properties"]["origin_id"] == "a"
    assert features[0]["properties"]["minutes_after"] == 0.0
    assert features[0]["properties"]["minutes_saved"] == 15.0


def test_far_away_facility_changes_nothing() -> None:
    origin = _origin("a", 31.0, 30.0, 100.0)
    result = simulate_area(_synthetic_area([origin]), [Facility("healthcare", 30.19, 31.19)])

    assert result["within_5_min"]["after"] == result["within_5_min"]["before"]
    assert result["within_10_min"]["after"] == result["within_10_min"]["before"]
    assert result["within_15_min"]["after"] == result["within_15_min"]["before"]
    assert result["beneficiaries"]["features"] == []
    assert result["metadata"]["improved_origin_count"] == 0
    assert result["metadata"]["beneficiary_feature_count"] == 0


def test_multiple_facilities_improve_multiple_origins() -> None:
    first = _origin("a", 31.0, 30.0, 60.0)
    second = _origin("b", 31.005, 30.005, 40.0)
    result = simulate_area(
        _synthetic_area([first, second]),
        [Facility("grocery", 30.0, 31.0), Facility("grocery", 30.005, 31.005)],
    )

    assert result["within_15_min"]["after"]["residents"] == 100.0
    assert result["metadata"]["improved_origin_count"] == 2
    categories = [item["category"] for item in result["by_category"]]
    assert categories == ["grocery"]
    assert result["by_category"][0]["additional_residents"] == 100.0


def test_category_without_mapped_services_is_flagged() -> None:
    origin = _origin("a", 31.0, 30.0, 100.0)
    result = simulate_area(
        _synthetic_area([origin]), [Facility("public_transport", 30.0, 31.0)]
    )

    assert result["hypothetical_categories"] == ["public_transport"]
    assert result["by_category"][0]["hypothetical"] is True
    assert "Calibration warning" in result["method"]


def test_improvement_never_increases_counts_for_a_closer_existing_service() -> None:
    counts = {category: dict(ZERO[category]) for category in CATEGORIES}
    counts["healthcare"] = {5: 1, 10: 1, 15: 1}
    origin = _origin("a", 31.0, 30.0, 100.0, counts=counts)
    origin = replace(
        origin, nearest_time={**origin.nearest_time, "healthcare": 8.0}
    )
    # A new clinic about two minutes away improves the recorded nearest time.
    near = Facility("healthcare", 30.002, 31.002)
    result = simulate_area(_synthetic_area([origin]), [near])
    assert result["metadata"]["improved_origin_count"] == 1

    # A place about eleven minutes away cannot double-count a closer service.
    far = Facility("healthcare", 30.005, 31.005)
    again = simulate_area(_synthetic_area([origin]), [far])
    assert again["metadata"]["improved_origin_count"] == 0


# --------------------------------------------------------------------------- #
# API validation                                                              #
# --------------------------------------------------------------------------- #


def test_zero_access_toy_case_matches_served_equity_before_state() -> None:
    _, lon, lat, _ = _zero_access_origin("obour_city")
    equity = client.get("/api/v1/areas/obour_city/equity").json()
    response = client.post(
        "/api/v1/areas/obour_city/simulate",
        json={"facilities": [{"category": "healthcare", "lat": lat, "lon": lon}]},
    )
    assert response.status_code == 200
    body = response.json()

    assert body["no_service_15_min"]["before"]["residents"] == pytest.approx(
        equity["zero_access_population"], abs=0.01
    )
    assert body["no_service_15_min"]["before"]["pct"] == pytest.approx(
        equity["zero_access_population_pct"], abs=0.01
    )
    assert body["within_15_min"]["before"]["residents"] == pytest.approx(
        equity["valid_allocated_population"] - equity["zero_access_population"], abs=0.05
    )
    assert body["no_service_15_min"]["after"]["residents"] < body["no_service_15_min"]["before"]["residents"]
    assert body["within_15_min"]["after"]["residents"] > body["within_15_min"]["before"]["residents"]
    assert body["metadata"]["walking_speed_m_per_min"] == pytest.approx(80.0)
    assert body["metadata"]["beneficiary_feature_count"] > 0


def test_facility_outside_the_boundary_is_rejected() -> None:
    response = client.post(
        "/api/v1/areas/obour_city/simulate",
        json={"facilities": [{"category": "grocery", "lat": 29.0, "lon": 30.0}]},
    )
    assert response.status_code == 422
    body = response.json()
    # A stable code lets the interface show its own plain-language message.
    assert body["error_code"] == "OUTSIDE_CITY"
    assert "outside" in body["message"].lower()
    assert "obour" in body["message"].lower()


def test_unknown_category_is_rejected() -> None:
    _, lon, lat, _ = _zero_access_origin("obour_city")
    response = client.post(
        "/api/v1/areas/obour_city/simulate",
        json={"facilities": [{"category": "bakery", "lat": lat, "lon": lon}]},
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error_code"] == "UNKNOWN_CATEGORY"
    assert "bakery" in body["message"]


def test_more_than_five_facilities_is_rejected() -> None:
    _, lon, lat, _ = _zero_access_origin("obour_city")
    response = client.post(
        "/api/v1/areas/obour_city/simulate",
        json={"facilities": [{"category": "grocery", "lat": lat, "lon": lon}] * 6},
    )
    assert response.status_code == 422
    body = response.json()
    # Schema-level rejection keeps the shared error model and the stable code.
    assert body["error_code"] == "TOO_MANY_FACILITIES"
    assert "at most 5" in body["message"].lower()


def test_extra_fields_are_rejected() -> None:
    _, lon, lat, _ = _zero_access_origin("obour_city")
    response = client.post(
        "/api/v1/areas/obour_city/simulate",
        json={"facilities": [{"category": "grocery", "lat": lat, "lon": lon, "name": "x"}]},
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error_code"] == "INVALID_REQUEST"
    assert "name" in (body["detail"] or "")


def test_unknown_and_pending_areas_return_mapped_errors() -> None:
    facility = {"category": "grocery", "lat": 30.1, "lon": 31.1}
    unknown = client.post("/api/v1/areas/nowhere/simulate", json={"facilities": [facility]})
    assert unknown.status_code == 404
    pending = client.post("/api/v1/areas/obour_city_nuca/simulate", json={"facilities": [facility]})
    assert pending.status_code == 409


def test_sparse_category_is_flagged_for_obour_public_transport() -> None:
    _, lon, lat, _ = _zero_access_origin("obour_city")
    response = client.post(
        "/api/v1/areas/obour_city/simulate",
        json={"facilities": [{"category": "public_transport", "lat": lat, "lon": lon}]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["hypothetical_categories"] == ["public_transport"]
    assert body["by_category"][0]["hypothetical"] is True
    assert "public_transport" in body["metadata"]["fallback_categories"]
    assert "Calibration warning" in body["method"]


def test_multi_facility_request_updates_every_category() -> None:
    _, lon, lat, _ = _zero_access_origin("obour_city")
    response = client.post(
        "/api/v1/areas/obour_city/simulate",
        json={
            "facilities": [
                {"category": "healthcare", "lat": lat, "lon": lon},
                {"category": "education", "lat": lat + 0.001, "lon": lon + 0.001},
            ]
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert sorted(body["affected_categories"]) == ["education", "healthcare"]
    assert body["beneficiaries"]["type"] == "FeatureCollection"
    assert body["metadata"]["beneficiary_feature_limit"] >= len(body["beneficiaries"]["features"])


# --------------------------------------------------------------------------- #
# Calibration check (reported in docs/simulator_method.md)                    #
# --------------------------------------------------------------------------- #


def test_calibration_error_is_small_for_every_area_and_category() -> None:
    simulator = SimulatorService(DataService())
    for area_id in AREAS:
        rows = simulator.calibration_report(area_id)
        assert len(rows) == len(CATEGORIES)
        for row in rows:
            assert 1.1 <= float(row["detour_factor"]) <= 2.0
            if int(row["error_samples"]) >= 10:
                assert row["median_abs_error_min"] is not None
                assert float(row["median_abs_error_min"]) < 3.0
                assert float(row["within_2min_share"]) > 0.5
