"""Comprehensive integration and contract tests for Phase 6 FastAPI endpoints."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services.data_loader import DataService, get_data_service

client = TestClient(app)

ACTIVE_AREAS = ["nasr_city", "heliopolis", "obour_city"]


def _assert_no_internal_paths(payload: dict) -> None:
    serialized = json.dumps(payload)
    assert "d:\\" not in serialized.lower()
    assert "c:\\" not in serialized.lower()
    assert "traceback" not in serialized.lower()


def _extract_first_coord(geom: dict) -> tuple[float, float]:
    coords = geom["coordinates"]
    gtype = geom["type"]
    if gtype == "Point":
        return float(coords[0]), float(coords[1])
    if gtype in {"LineString", "MultiPoint"}:
        return float(coords[0][0]), float(coords[0][1])
    if gtype in {"Polygon", "MultiLineString"}:
        return float(coords[0][0][0]), float(coords[0][0][1])
    if gtype == "MultiPolygon":
        return float(coords[0][0][0][0]), float(coords[0][0][0][1])
    raise AssertionError(f"Unexpected geometry type: {gtype}")


def test_health_endpoints_report_datasets_accessible() -> None:
    for path in ("/health", "/api/v1/health"):
        resp = client.get(path)
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["datasets_accessible"] is True
        assert set(ACTIVE_AREAS).issubset(set(body["active_areas_ready"]))
        assert body["missing_datasets"] == []


def test_list_areas_includes_active_and_pending() -> None:
    resp = client.get("/api/v1/areas")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 4
    by_id = {item["area_id"]: item for item in body["areas"]}
    assert set(by_id.keys()) == {"nasr_city", "heliopolis", "obour_city", "obour_city_nuca"}
    for area_id in ACTIVE_AREAS:
        assert by_id[area_id]["boundary_status"] == "verified"
        assert by_id[area_id]["is_active"] is True
        assert by_id[area_id]["data_availability"]["walkability"] is True
        assert by_id[area_id]["data_availability"]["accessibility"] is True
        assert by_id[area_id]["data_availability"]["equity"] is True
    assert by_id["obour_city_nuca"]["boundary_status"] == "pending_boundary"
    assert by_id["obour_city_nuca"]["is_active"] is False


def test_area_overview_for_all_active_areas() -> None:
    for area_id in ACTIVE_AREAS:
        resp = client.get(f"/api/v1/areas/{area_id}/overview")
        assert resp.status_code == 200
        body = resp.json()
        assert body["area"]["area_id"] == area_id
        assert "mean_walkability_score" in body["walkability"]
        assert "avg_reachable_pois_cumulative" in body["accessibility"]
        assert "standard_theil_t" in body["equity"]
        assert "theil_positive_access_only" in body["equity"]
        assert len(body["available_layers"]) >= 5
        assert isinstance(body["warnings"], list)


def test_area_overview_derives_sparse_categories_from_served_poi_counts() -> None:
    """A category with zero mapped POIs is sparse; served values stay untouched."""
    obour = client.get("/api/v1/areas/obour_city/overview").json()
    assert obour["sparse_categories"] == ["public_transport"]

    for area_id in ("heliopolis", "nasr_city"):
        body = client.get(f"/api/v1/areas/{area_id}/overview").json()
        assert body["sparse_categories"] == []

    # The flag is a read-only derivation: the served accessibility values are unchanged.
    obour_acc = client.get("/api/v1/areas/obour_city/accessibility").json()
    assert obour_acc["by_category"]["public_transport"]["pct_origins_with_access"] == 0.0
    assert obour_acc["poi_snapping_summary"]["total_pois"] > 0


def test_sparse_categories_are_empty_when_snapping_report_is_missing(tmp_path: Path) -> None:
    """Missing evidence must not be reported as a zero POI count."""
    service = get_data_service()
    missing_dir_service = DataService(
        data_dir=tmp_path,
        study_areas_config=settings.STUDY_AREAS_CONFIG,
    )
    assert missing_dir_service.get_sparse_categories("obour_city") == []
    # The real served data does expose the sparse category.
    assert service.get_sparse_categories("obour_city") == ["public_transport"]


def test_invalid_area_returns_404_without_leaking_paths() -> None:
    resp = client.get("/api/v1/areas/nonexistent_city/overview")
    assert resp.status_code == 404
    body = resp.json()
    assert body["error_code"] == "AREA_NOT_FOUND"
    _assert_no_internal_paths(body)


def test_pending_area_returns_409_across_domain_endpoints() -> None:
    for suffix in ("overview", "walkability", "accessibility", "equity", "layers"):
        resp = client.get(f"/api/v1/areas/obour_city_nuca/{suffix}")
        assert resp.status_code == 409
        body = resp.json()
        assert body["error_code"] == "AREA_PENDING"
        _assert_no_internal_paths(body)


def test_walkability_endpoint_schema_and_values() -> None:
    for area_id in ACTIVE_AREAS:
        resp = client.get(f"/api/v1/areas/{area_id}/walkability")
        assert resp.status_code == 200
        body = resp.json()
        assert body["area_id"] == area_id
        assert 0.0 <= body["mean_walkability_score"] <= 100.0
        assert set(body["dimension_averages"].keys()) == {
            "accessibility",
            "service_diversity",
            "connectivity",
            "network_density",
        }
        assert body["total_origins"] > 0
        assert body["infrastructure_diagnostic"]
        assert isinstance(body["warnings"], list)


def test_accessibility_endpoint_schema_and_values() -> None:
    for area_id in ACTIVE_AREAS:
        resp = client.get(f"/api/v1/areas/{area_id}/accessibility")
        assert resp.status_code == 200
        body = resp.json()
        assert body["area_id"] == area_id
        assert body["walking_speed_kmh"] > 0
        assert body["total_origins"] > 0
        assert set(body["avg_reachable_pois_cumulative"].keys()) == {"5m", "10m", "15m"}
        assert len(body["by_category"]) > 0
        assert "poi_snapping_summary" in body
        assert isinstance(body["warnings"], list)


def test_equity_endpoint_separates_standard_and_conditional_theil() -> None:
    for area_id in ACTIVE_AREAS:
        resp = client.get(f"/api/v1/areas/{area_id}/equity")
        assert resp.status_code == 200
        body = resp.json()
        assert body["area_id"] == area_id
        assert body["valid_allocated_population"] > 0
        assert 0.0 <= body["gini_accessibility_score"] <= 1.0
        assert body["standard_theil_t"] is not None
        assert body["theil_positive_access_only"] is not None
        assert "zero_access_population_pct" in body
        assert len(body["underserved_scenarios"]) > 0
        assert len(body["warnings"]) >= 1

    # Obour City has significant zero-access population, so standard and conditional Theil must differ.
    obour_eq = client.get("/api/v1/areas/obour_city/equity").json()
    assert obour_eq["zero_access_population_pct"] > 0
    assert obour_eq["standard_theil_t"] != obour_eq["theil_positive_access_only"]


def test_layers_and_geojson_responses_are_valid_epsg4326() -> None:
    layers_resp = client.get("/api/v1/areas/nasr_city/layers")
    assert layers_resp.status_code == 200
    layers_body = layers_resp.json()
    assert layers_body["area_id"] == "nasr_city"
    by_name = {layer["layer_name"]: layer for layer in layers_body["layers"]}
    expected_layers = {
        "boundary",
        "pois",
        "origins",
        "accessibility",
        "isochrones",
        "walkability",
        "population",
        "underserved",
    }
    assert expected_layers.issubset(set(by_name.keys()))
    # GeoPackage layers report exact feature_count; GeoJSON layers remain None to avoid large loads
    for gpkg_layer in ("origins", "accessibility", "walkability", "population", "underserved"):
        assert isinstance(by_name[gpkg_layer]["feature_count"], int)
        assert by_name[gpkg_layer]["feature_count"] > 0
    for geojson_layer in ("boundary", "pois", "isochrones"):
        assert by_name[geojson_layer]["feature_count"] is None

    for layer_name in sorted(expected_layers):
        geo_resp = client.get(f"/api/v1/areas/nasr_city/layers/{layer_name}")
        assert geo_resp.status_code == 200
        fc = geo_resp.json()
        assert fc["type"] == "FeatureCollection"
        assert len(fc["features"]) > 0
        if by_name[layer_name]["feature_count"] is not None:
            assert len(fc["features"]) == by_name[layer_name]["feature_count"]
        first_geom = fc["features"][0]["geometry"]
        lon, lat = _extract_first_coord(first_geom)
        # Verify WGS84 geographic coordinates in Egypt (not projected meters).
        assert 25.0 <= lon <= 36.0
        assert 22.0 <= lat <= 32.0


def test_invalid_layer_and_traversal_return_404() -> None:
    for bad_name in ("nonexistent_layer", ".._secret", "boundary.geojson"):
        resp = client.get(f"/api/v1/areas/nasr_city/layers/{bad_name}")
        assert resp.status_code == 404
        body = resp.json()
        assert body["error_code"] == "LAYER_NOT_FOUND"
        _assert_no_internal_paths(body)

    # Also verify direct service-level path traversal defense
    service = get_data_service()
    for traversal in ("../../secret", "..\\..\\etc\\passwd", ".."):
        try:
            service.get_layer_geojson("nasr_city", traversal)
            raise AssertionError(f"Expected LayerNotFoundError for {traversal}")
        except Exception as exc:
            assert exc.__class__.__name__ == "LayerNotFoundError"


def test_missing_dataset_returns_503_and_health_degrades_gracefully(tmp_path: Path) -> None:
    empty_data = tmp_path / "empty_data"
    empty_data.mkdir()
    isolated_service = DataService(
        data_dir=empty_data,
        study_areas_config=settings.STUDY_AREAS_CONFIG,
    )
    app.dependency_overrides[get_data_service] = lambda: isolated_service
    try:
        for health_path in ("/health", "/api/v1/health"):
            health_resp = client.get(health_path)
            assert health_resp.status_code == 200
            health_body = health_resp.json()
            assert health_body["status"] == "ok"
            assert health_body["datasets_accessible"] is False
            assert len(health_body["missing_datasets"]) > 0

        walk_resp = client.get("/api/v1/areas/nasr_city/walkability")
        assert walk_resp.status_code == 503
        walk_body = walk_resp.json()
        assert walk_body["error_code"] == "DATASET_MISSING"
        _assert_no_internal_paths(walk_body)
        assert str(tmp_path) not in json.dumps(walk_body)
    finally:
        app.dependency_overrides.clear()


def test_malformed_json_returns_503_and_dynamic_warnings_present(tmp_path: Path) -> None:
    bad_data = tmp_path / "bad_data"
    (bad_data / "processed" / "walkability").mkdir(parents=True)
    (bad_data / "processed" / "walkability" / "nasr_city_walkability_summary.json").write_text(
        "{not valid json", encoding="utf-8"
    )
    isolated_service = DataService(
        data_dir=bad_data,
        study_areas_config=settings.STUDY_AREAS_CONFIG,
    )
    app.dependency_overrides[get_data_service] = lambda: isolated_service
    try:
        resp = client.get("/api/v1/areas/nasr_city/walkability")
        assert resp.status_code == 503
        body = resp.json()
        assert body["error_code"] == "DATASET_MISSING"
        _assert_no_internal_paths(body)
    finally:
        app.dependency_overrides.clear()

    # Verify dynamic warnings on real Obour City & Nasr City data
    obour_eq = client.get("/api/v1/areas/obour_city/equity").json()
    obour_codes = {w["code"]: w["message"] for w in obour_eq["warnings"]}
    assert "23 POIs, 4/5 categories" in obour_codes["OBOUR_QISM_SCOPE_AND_OSM_SPARSITY"]

    nasr_acc = client.get("/api/v1/areas/nasr_city/accessibility").json()
    nasr_codes = {w["code"]: w["message"] for w in nasr_acc["warnings"]}
    assert "100m" in nasr_codes["UNSNAPPED_POIS_EXCLUDED"]
    assert "35m" in nasr_codes["ISOCHRONE_ORIGIN_SAMPLE"]

    # Verify null preservation for incomplete walkability origins
    wk_geo = client.get("/api/v1/areas/heliopolis/layers/walkability").json()
    assert sum(1 for f in wk_geo["features"] if f["properties"].get("walkability_score") is None) == 7
