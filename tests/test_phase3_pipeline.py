"""Deterministic unit and integration tests for Phase 3 pedestrian network and accessibility."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import networkx as nx
import pandas as pd
import pytest
from shapely.geometry import LineString, Point, Polygon

from geospatial.accessibility.accessibility_metrics import compute_accessibility_metrics
from geospatial.accessibility.origin_generation import generate_origins
from geospatial.accessibility.poi_snapping import snap_pois_to_network
from geospatial.accessibility.shortest_paths import compute_reachable_travel_times
from geospatial.config.loader import get_project_root, load_accessibility_config, load_osm_tags, load_study_areas
from geospatial.isochrones.isochrones import build_origin_isochrone_polygon
from geospatial.network_analysis.network_preparation import build_pedestrian_graph
from geospatial.network_analysis.network_weights import apply_travel_time_weights, kmh_to_m_per_min
from geospatial.network_analysis.pedestrian_filter import classify_edge_pedestrian_access


def _synthetic_walk_graph() -> nx.MultiDiGraph:
    """Create a small directed MultiDiGraph in Cairo coordinates for deterministic tests."""
    G = nx.MultiDiGraph(crs="EPSG:4326")
    # 4 nodes in a ~100m grid
    G.add_node(1, x=31.3300, y=30.0600)
    G.add_node(2, x=31.3310, y=30.0600)  # ~96m east of 1
    G.add_node(3, x=31.3320, y=30.0600)  # ~96m east of 2
    G.add_node(4, x=31.3300, y=30.0610)  # ~111m north of 1
    G.add_node(5, x=31.3500, y=30.0800)  # disconnected component

    l12 = LineString([(31.3300, 30.0600), (31.3310, 30.0600)])
    l23 = LineString([(31.3310, 30.0600), (31.3320, 30.0600)])
    l14 = LineString([(31.3300, 30.0600), (31.3300, 30.0610)])
    l12_par = LineString([(31.3300, 30.06005), (31.3310, 30.06005)])

    # Bidirectional walkable street 1 <-> 2
    G.add_edge(1, 2, key=0, osmid=10, highway="residential", length=96.0, geometry=l12)
    G.add_edge(2, 1, key=0, osmid=10, highway="residential", length=96.0, geometry=l12)
    # Parallel faster/shorter footway 1 -> 2 (key=1)
    G.add_edge(1, 2, key=1, osmid=11, highway="footway", length=80.0, geometry=l12_par)
    # One-way street 2 -> 3 (no 3 -> 2)
    G.add_edge(2, 3, key=0, osmid=12, highway="residential", oneway=True, length=96.0, geometry=l23)
    # Steps 1 <-> 4
    G.add_edge(1, 4, key=0, osmid=13, highway="steps", length=111.0, geometry=l14)
    G.add_edge(4, 1, key=0, osmid=13, highway="steps", length=111.0, geometry=l14)
    return G


# 1. Pedestrian Filtering Tests
def test_pedestrian_filter_rules() -> None:
    acc_cfg = load_accessibility_config()
    rules = acc_cfg.pedestrian_access

    # Foot-accessible footway
    c1 = classify_edge_pedestrian_access({"highway": "footway"}, rules)
    assert c1.eligible and c1.access_class == "pedestrian_priority"

    # Explicit foot=no
    c2 = classify_edge_pedestrian_access({"highway": "residential", "foot": "no"}, rules)
    assert not c2.eligible and c2.reason == "explicit_foot_restriction"

    # Explicit access restriction without foot override
    c3 = classify_edge_pedestrian_access({"highway": "service", "access": "private"}, rules)
    assert not c3.eligible and c3.reason == "explicit_access_restriction"

    # Foot=yes overrides access=private
    c4 = classify_edge_pedestrian_access({"highway": "service", "access": "private", "foot": "yes"}, rules)
    assert c4.eligible and c4.reason == "foot_overrides_access_restriction"

    # Highway=steps classified separately
    c5 = classify_edge_pedestrian_access({"highway": "steps"}, rules)
    assert c5.eligible and c5.is_steps and c5.access_class == "steps"

    # Missing foot and sidewalk tags -> still eligible, not assumed negative
    c6 = classify_edge_pedestrian_access({"highway": "residential"}, rules)
    assert c6.eligible and not c6.is_uncertain

    # Multi-value tags
    c7 = classify_edge_pedestrian_access({"highway": "footway;path", "sidewalk": "left;right"}, rules)
    assert c7.eligible

    # Motor-only highway excluded
    c8 = classify_edge_pedestrian_access({"highway": "motorway"}, rules)
    assert not c8.eligible and c8.reason == "motor_only_highway"


# 2. Network Weights Tests
def test_network_weights_and_speed_scenarios() -> None:
    assert kmh_to_m_per_min(4.8) == pytest.approx(80.0)
    assert kmh_to_m_per_min(3.0) == pytest.approx(50.0)

    G = _synthetic_walk_graph()
    # Add an edge with missing length but valid geometry
    G.add_edge(3, 4, key=0, osmid=14, highway="footway", geometry=LineString([(31.3320, 30.0600), (31.3300, 30.0610)]))

    w_base = apply_travel_time_weights(G, speed_kmh=4.8)
    w_slow = apply_travel_time_weights(G, speed_kmh=3.0)
    assert w_base[1][2][0]["travel_time_min"] == pytest.approx(96.0 / 80.0, rel=1e-3)
    assert w_slow[1][2][0]["travel_time_min"] > w_base[1][2][0]["travel_time_min"]
    assert w_base[3][4][0]["length_m"] > 0.0


# 3. POI Snapping Tests
def test_poi_snapping_node_edge_unsnapped_invalid_and_oneway() -> None:
    acc_cfg = load_accessibility_config()
    G = _synthetic_walk_graph()
    ped_g, _ = build_pedestrian_graph(G, acc_cfg)

    pois = gpd.GeoDataFrame(
        {
            "osm_uid": ["n/1", "n/2", "n/3", "n/4"],
            "category": ["healthcare", "grocery", "education", "parks_recreation"],
            "subcategory": ["pharmacy", "supermarket", "school", "park"],
            "duplicate_candidate": [False, False, False, False],
            "geometry": [
                Point(31.33001, 30.06001),  # very close to node 1
                Point(31.33150, 30.06002),  # midpoint of one-way edge 2 -> 3
                Point(31.34500, 30.07500),  # far beyond 100m -> unsnapped, retained!
                Polygon(),                  # empty/invalid geometry -> retained with failed status
            ],
        },
        crs="EPSG:4326",
    )
    snapped, aug_g, summary = snap_pois_to_network(pois, ped_g, acc_cfg)
    assert len(snapped) == 4  # Unsnapped and invalid POIs are retained
    assert snapped.loc[0, "snap_status"] == "snapped_to_node"
    assert snapped.loc[1, "snap_status"] == "snapped_to_edge_virtual_node"
    assert snapped.loc[2, "snap_status"] == "unsnapped_beyond_max_distance"
    assert snapped.loc[3, "snap_status"] == "failed_invalid_geometry"
    assert summary["virtual_nodes_created"] == 1
    # One-way edge 2 -> 3 split preserves directionality (2 -> vpoi -> 3, no 3 -> vpoi)
    vnode = int(snapped.loc[1, "snapped_node_id"])
    assert aug_g.has_edge(2, vnode) and aug_g.has_edge(vnode, 3)
    assert not aug_g.has_edge(3, vnode)


def test_unsnapped_poi_does_not_create_virtual_node_or_mutate_graph() -> None:
    acc_cfg = load_accessibility_config()
    G = _synthetic_walk_graph()
    ped_g, _ = build_pedestrian_graph(G, acc_cfg)

    # POI is ~550m north of edge 1<->2 (beyond 100m max_snap_distance_m), closer to edge interior than nodes
    far_pois = gpd.GeoDataFrame(
        {
            "osm_uid": ["n/far"],
            "category": ["healthcare"],
            "subcategory": ["clinic"],
            "duplicate_candidate": [False],
            "geometry": [Point(31.33050, 30.06500)],
        },
        crs="EPSG:4326",
    )
    snapped, aug_g, summary = snap_pois_to_network(far_pois, ped_g, acc_cfg)
    assert snapped.loc[0, "snap_status"] == "unsnapped_beyond_max_distance"
    assert summary["virtual_nodes_created"] == 0
    assert aug_g.number_of_nodes() == ped_g.number_of_nodes()
    assert aug_g.number_of_edges() == ped_g.number_of_edges()


def test_multiple_pois_same_edge_bidirectional_oneway_parallel_and_order_independent() -> None:
    acc_cfg = load_accessibility_config()
    G = _synthetic_walk_graph()
    ped_g, _ = build_pedestrian_graph(G, acc_cfg)

    # Two POIs along one-way edge 2->3, plus two POIs along bidirectional edge 1<->2 (leaving parallel footway intact)
    pois = gpd.GeoDataFrame(
        {
            "osm_uid": ["p_ow_1", "p_ow_2", "p_bi_1", "p_bi_2"],
            "category": ["grocery", "grocery", "healthcare", "healthcare"],
            "subcategory": ["supermarket", "bakery", "pharmacy", "clinic"],
            "duplicate_candidate": [False, False, False, False],
            "geometry": [
                Point(31.33130, 30.06000),  # ~30% along 2->3
                Point(31.33170, 30.06000),  # ~70% along 2->3
                Point(31.33030, 30.05995),  # ~30% along 1<->2 (south of street)
                Point(31.33070, 30.05995),  # ~70% along 1<->2 (south of street)
            ],
        },
        crs="EPSG:4326",
    )

    snapped_fwd, aug_fwd, sum_fwd = snap_pois_to_network(pois, ped_g, acc_cfg)
    snapped_rev, aug_rev, sum_rev = snap_pois_to_network(pois.iloc[::-1].reset_index(drop=True), ped_g, acc_cfg)

    assert all(snapped_fwd["snap_status"] == "snapped_to_edge_virtual_node")
    assert sum_fwd["virtual_nodes_created"] == 4
    assert sum_rev["virtual_nodes_created"] == 4
    assert aug_fwd.number_of_nodes() == aug_rev.number_of_nodes()
    assert aug_fwd.number_of_edges() == aug_rev.number_of_edges()

    # Check no zero or negative weights
    for _, _, _, d in aug_fwd.edges(keys=True, data=True):
        assert float(d["length_m"]) > 0.0
        assert float(d["travel_time_min"]) > 0.0

    # One-way 2->3: both virtual nodes reachable from 2, but 2 NOT reachable from them
    v_ow1 = int(snapped_fwd.loc[0, "snapped_node_id"])
    v_ow2 = int(snapped_fwd.loc[1, "snapped_node_id"])
    t_from_2 = compute_reachable_travel_times(aug_fwd, 2, cutoff_min=15.0)
    assert v_ow1 in t_from_2 and v_ow2 in t_from_2 and t_from_2[v_ow1] < t_from_2[v_ow2]
    assert 2 not in compute_reachable_travel_times(aug_fwd, v_ow1, cutoff_min=15.0)

    # Bidirectional 1<->2: both directions preserved through virtual nodes
    v_bi1 = int(snapped_fwd.loc[2, "snapped_node_id"])
    v_bi2 = int(snapped_fwd.loc[3, "snapped_node_id"])
    assert 1 in compute_reachable_travel_times(aug_fwd, v_bi2, cutoff_min=15.0)
    assert 2 in compute_reachable_travel_times(aug_fwd, v_bi1, cutoff_min=15.0)

    # Total physical length & travel time preserved within tolerance
    orig_total_len = sum(float(d["length_m"]) for _, _, _, d in ped_g.edges(keys=True, data=True))
    new_total_len = sum(float(d["length_m"]) for _, _, _, d in aug_fwd.edges(keys=True, data=True))
    assert new_total_len == pytest.approx(orig_total_len, abs=0.1)


# 4. Origin Generation Tests
def test_origin_generation_grid_clipping_and_dedup() -> None:
    acc_cfg = load_accessibility_config()
    G = _synthetic_walk_graph()
    ped_g, _ = build_pedestrian_graph(G, acc_cfg)
    boundary = gpd.GeoDataFrame(
        geometry=[Polygon([(31.3295, 30.0595), (31.3325, 30.0595), (31.3325, 30.0615), (31.3295, 30.0615)])],
        crs="EPSG:4326",
    )
    orig1 = generate_origins(boundary, ped_g, "test_area", acc_cfg)
    orig2 = generate_origins(boundary, ped_g, "test_area", acc_cfg)
    assert not orig1.empty
    assert list(orig1["origin_id"]) == list(orig2["origin_id"])
    valid = orig1[orig1["status"] == "valid"]
    assert valid["snapped_node_id"].is_unique  # duplicate snapped nodes deduplicated


# 5. Shortest Path & Accessibility Tests
def test_shortest_paths_and_accessibility_respect_direction_and_parallel_edges() -> None:
    acc_cfg = load_accessibility_config()
    tag_cfg = load_osm_tags()
    G = _synthetic_walk_graph()
    ped_g, _ = build_pedestrian_graph(G, acc_cfg)

    # From node 1: shortest path to node 2 uses parallel footway (80m = 1.0 min), not street (96m = 1.2 min)
    times_1 = compute_reachable_travel_times(ped_g, 1, cutoff_min=15.0)
    assert times_1[2] == pytest.approx(1.0, rel=1e-3)
    # From node 3 (end of one-way 2->3): cannot reach node 1 or 2!
    times_3 = compute_reachable_travel_times(ped_g, 3, cutoff_min=15.0)
    assert 1 not in times_3 and 2 not in times_3

    origins = gpd.GeoDataFrame(
        {
            "origin_id": ["o1", "o3"],
            "orig_lon": [31.3300, 31.3320],
            "orig_lat": [30.0600, 30.0600],
            "snapped_node_id": ["1", "3"],
            "snap_distance_m": [0.0, 0.0],
            "method": ["test", "test"],
            "status": ["valid", "valid"],
            "geometry": [Point(31.3300, 30.0600), Point(31.3320, 30.0600)],
        },
        crs="EPSG:4326",
    )
    pois = gpd.GeoDataFrame(
        {
            "osm_uid": ["n/1"],
            "category": ["healthcare"],
            "subcategory": ["pharmacy"],
            "duplicate_candidate": [False],
            "snapped_node_id": ["2"],
            "snap_status": ["snapped_to_node"],
            "geometry": [Point(31.3310, 30.0600)],
        },
        crs="EPSG:4326",
    )
    acc_gdf, summary = compute_accessibility_metrics(origins, pois, ped_g, acc_cfg, tag_cfg)
    assert acc_gdf.loc[acc_gdf["origin_id"] == "o1", "reachable_total_5m"].iloc[0] == 1
    assert acc_gdf.loc[acc_gdf["origin_id"] == "o3", "reachable_total_15m"].iloc[0] == 0
    assert summary["origins_with_no_reachable_services"] == 1


# 6. Isochrone Tests
def test_network_isochrones_valid_and_not_circular() -> None:
    acc_cfg = load_accessibility_config()
    G = _synthetic_walk_graph()
    ped_g, _ = build_pedestrian_graph(G, acc_cfg)
    edge_geoms_m = {
        (u, v, k): gpd.GeoSeries([d["geometry"]], crs="EPSG:4326").to_crs("EPSG:32636").iloc[0]
        for u, v, k, d in ped_g.edges(keys=True, data=True)
    }
    times = compute_reachable_travel_times(ped_g, 1, cutoff_min=5.0)
    poly = build_origin_isochrone_polygon(ped_g, times, edge_geoms_m, threshold_min=5.0, edge_buffer_m=35.0)
    assert poly is not None and poly.is_valid and not poly.is_empty
    # A 5-min circular buffer at 4.8 km/h (r=400m) would have area ~0.50 km2; network corridor is much smaller
    assert (poly.area / 1e6) < 0.15


# 7. Config & Pending Boundary Checks
def test_pending_boundary_is_skipped_in_study_areas() -> None:
    _, areas = load_study_areas()
    active = [a.id for a in areas.values() if a.collection_status != "pending_boundary"]
    assert set(active) == {"nasr_city", "heliopolis", "obour_city"}
    assert areas["obour_city_nuca"].collection_status == "pending_boundary"


def test_phase3_cli_pending_boundary_and_missing_inputs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import scripts.run_phase3_pipeline as cli

    monkeypatch.setattr(cli, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["run_phase3_pipeline.py", "--step", "all", "--area", "obour_city_nuca"])
    assert cli.main() == 1

    monkeypatch.setattr("sys.argv", ["run_phase3_pipeline.py", "--step", "validate_network", "--area", "heliopolis"])
    with pytest.raises(FileNotFoundError):
        cli.main()


def test_phase3_cli_end_to_end_synthetic(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import osmnx as ox
    import scripts.run_phase3_pipeline as cli
    from geospatial.config.loader import CRSConfig, StudyAreaConfig

    area_id = "synth_area"
    # Prepare isolated synthetic Phase 2 inputs in tmp_path
    b_dir = tmp_path / "data" / "processed" / "boundaries"
    r_dir = tmp_path / "data" / "processed" / "roads"
    p_dir = tmp_path / "data" / "processed" / "pois"
    b_dir.mkdir(parents=True)
    r_dir.mkdir(parents=True)
    p_dir.mkdir(parents=True)

    b_gdf = gpd.GeoDataFrame(
        {"study_area_id": [area_id]},
        geometry=[Polygon([(31.3295, 30.0595), (31.3325, 30.0595), (31.3325, 30.0615), (31.3295, 30.0615)])],
        crs="EPSG:4326",
    )
    b_gdf.to_file(b_dir / f"{area_id}.gpkg", driver="GPKG")

    G = _synthetic_walk_graph()
    ox.save_graphml(G, filepath=r_dir / f"{area_id}_walk.graphml")

    p_gdf = gpd.GeoDataFrame(
        {
            "osm_uid": ["n/1", "n/2"],
            "category": ["healthcare", "grocery"],
            "subcategory": ["pharmacy", "supermarket"],
            "duplicate_candidate": [False, False],
            "geometry": [Point(31.3305, 30.05998), Point(31.3315, 30.06002)],
        },
        crs="EPSG:4326",
    )
    p_gdf.to_file(p_dir / f"{area_id}_pois.gpkg", driver="GPKG")

    synth_cfg = StudyAreaConfig(
        id=area_id,
        name="Synthetic Test Area",
        arabic_name="",
        governorate="Cairo",
        country="Egypt",
        admin_level="Test",
        admin_definition="Synthetic",
        boundary_source="Test",
        source_file="",
        source_shape_names=[],
        source_pcodes=[],
        osm_place_queries=[],
        boundary_file_raw=f"data/raw/boundaries/{area_id}_raw.gpkg",
        boundary_file_processed=f"data/processed/boundaries/{area_id}.gpkg",
        crs=CRSConfig(storage="EPSG:4326", metric="EPSG:32636"),
        collection_status="verified",
    )

    monkeypatch.setattr(cli, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(cli, "load_study_areas", lambda: ({}, {area_id: synth_cfg}))
    monkeypatch.setattr("sys.argv", ["run_phase3_pipeline.py", "--step", "all", "--area", area_id])
    assert cli.main() == 0

    assert (tmp_path / "data" / "reports" / "phase3" / f"{area_id}_accessibility_report.md").exists()
    assert (tmp_path / "data" / "processed" / "accessibility" / f"{area_id}_accessibility.gpkg").exists()
    assert (tmp_path / "data" / "processed" / "isochrones" / f"{area_id}_isochrones.gpkg").exists()


def test_phase3_summary_json_consistency_with_datasets() -> None:
    root = get_project_root()
    for area_id in ["nasr_city", "heliopolis", "obour_city"]:
        acc_sum_path = root / "data" / "processed" / "accessibility" / f"{area_id}_accessibility_summary.json"
        iso_sum_path = root / "data" / "processed" / "isochrones" / f"{area_id}_isochrone_summary.json"
        if not acc_sum_path.exists() or not iso_sum_path.exists():
            pytest.skip(f"Phase 3 outputs not present for {area_id}")

        acc_sum = json.loads(acc_sum_path.read_text(encoding="utf-8"))
        acc_gpkg = gpd.read_file(root / "data" / "processed" / "accessibility" / f"{area_id}_accessibility.gpkg")
        acc_csv = pd.read_csv(root / "data" / "processed" / "accessibility" / f"{area_id}_accessibility.csv")
        assert acc_sum["total_origins"] == len(acc_gpkg) == len(acc_csv)
        assert acc_sum["valid_origins"] == int((acc_csv["origin_status"] == "valid").sum())

        iso_sum = json.loads(iso_sum_path.read_text(encoding="utf-8"))
        iso_gpkg = gpd.read_file(root / "data" / "processed" / "isochrones" / f"{area_id}_isochrones.gpkg")
        iso_geojson = gpd.read_file(root / "data" / "processed" / "isochrones" / f"{area_id}_isochrones.geojson")
        assert iso_sum["polygons_generated"] == len(iso_gpkg) == len(iso_geojson)
