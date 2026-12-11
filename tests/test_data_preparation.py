"""Unit tests for Phase 2 geospatial configuration, preprocessing, validation, and physical metrics."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import networkx as nx
import osmnx as ox
import pandas as pd
import pytest
from shapely.geometry import LineString, Point, Polygon

from geospatial.config.loader import get_project_root, load_osm_tags, load_study_areas
from geospatial.data_collection.osm_collector import classify_poi_row, configure_osmnx_tags
from geospatial.preprocessing.validation import (
    check_network_connectivity,
    compute_physical_road_metrics,
    compute_tag_completeness,
    deduplicate_pois_by_osm_id,
    deduplicate_pois_spatially,
    validate_and_clean_geometries,
)


def test_load_study_areas_includes_three_verified_and_pending_nuca() -> None:
    defaults, areas = load_study_areas()
    assert defaults["country"] == "Egypt"
    assert {"nasr_city", "heliopolis", "obour_city", "obour_city_nuca"}.issubset(areas.keys())
    assert areas["obour_city"].collection_status != "pending_boundary"
    assert areas["obour_city_nuca"].collection_status == "pending_boundary"
    for cfg in areas.values():
        assert cfg.crs.storage == "EPSG:4326"
        assert cfg.crs.metric == "EPSG:32636"


def test_load_osm_tags_and_osmnx_tag_registration() -> None:
    tag_cfg = load_osm_tags()
    assert set(tag_cfg.poi_categories.keys()) == {
        "healthcare",
        "education",
        "grocery",
        "parks_recreation",
        "public_transport",
    }
    configure_osmnx_tags(tag_cfg)
    for required_way_tag in ["sidewalk", "foot", "crossing", "surface", "smoothness", "lit", "width", "incline", "access", "footway", "service"]:
        assert required_way_tag in ox.settings.useful_tags_way
    for required_node_tag in ["crossing", "traffic_signals", "kerb", "tactile_paving"]:
        assert required_node_tag in ox.settings.useful_tags_node


def test_classify_poi_row() -> None:
    tag_cfg = load_osm_tags()
    assert classify_poi_row(pd.Series({"amenity": "hospital"}), tag_cfg.poi_categories) == ("healthcare", "hospital")
    assert classify_poi_row(pd.Series({"shop": "convenience;bakery"}), tag_cfg.poi_categories) in {
        ("grocery", "convenience_store"),
        ("grocery", "grocery_store"),
    }
    assert classify_poi_row(pd.Series({"amenity": "parking"}), tag_cfg.poi_categories) == (None, None)


def test_validate_and_clean_geometries_repairs_bowtie_and_logs_empty() -> None:
    bowtie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2), (0, 0)])
    valid_poly = Polygon([(3, 3), (4, 3), (4, 4), (3, 4), (3, 3)])
    empty_poly = Polygon()
    gdf = gpd.GeoDataFrame(
        {"id": ["a", "b", "c", "d"], "geometry": [bowtie, valid_poly, empty_poly, Point(1, 1)]},
        crs="EPSG:4326",
    )
    cleaned, stats, removals = validate_and_clean_geometries(
        gdf,
        dataset_name="test_polys",
        expected_geom_types={"Polygon", "MultiPolygon"},
        expected_crs="EPSG:4326",
        id_column="id",
    )
    assert stats["empty_or_null_removed"] == 1
    assert stats["unexpected_geom_type_removed"] == 1
    assert stats["invalid_repaired"] == 1
    assert len(cleaned) == 2
    assert len(removals) == 2
    assert all(cleaned.geometry.is_valid)


def test_conservative_poi_deduplication_preserves_unnamed_and_flags_candidates() -> None:
    # p1 & p2: same-name node+polygon ~7m apart -> confirmed merge
    # p3 & p4: both unnamed bus stops ~7m apart -> NEVER merged, flagged as candidate
    # p5 & p6: one named, one unnamed school ~10m apart -> NEVER merged, flagged as candidate
    gdf = gpd.GeoDataFrame(
        {
            "osm_uid": ["node/1", "node/1", "way/2", "node/3", "node/4", "node/5", "way/6"],
            "category": ["healthcare", "healthcare", "healthcare", "public_transport", "public_transport", "education", "education"],
            "subcategory": ["pharmacy", "pharmacy", "pharmacy", "bus_stop", "bus_stop", "school", "school"],
            "name": ["El Ezaby", "El Ezaby", "El Ezaby Pharmacy", None, None, "Cairo School", None],
            "source_geom_type": ["Point", "Point", "Polygon", "Point", "Point", "Point", "Polygon"],
            "geometry": [
                Point(31.33000, 30.06000),
                Point(31.33000, 30.06000),
                Point(31.33005, 30.06005),
                Point(31.34000, 30.07000),
                Point(31.34005, 30.07005),
                Point(31.35000, 30.08000),
                Point(31.35006, 30.08006),
            ],
        },
        crs="EPSG:4326",
    )
    no_dup_id, n_id_removed, _ = deduplicate_pois_by_osm_id(gdf)
    assert n_id_removed == 1
    assert len(no_dup_id) == 6

    deduped, n_spatial_removed, removals, candidates = deduplicate_pois_spatially(
        no_dup_id,
        metric_crs="EPSG:32636",
        category_distances_m={"healthcare": 35.0, "public_transport": 30.0, "education": 50.0},
    )
    # Only the same-name pharmacy pair is merged; both unnamed bus stops and one-unnamed school are preserved
    assert n_spatial_removed == 1
    assert len(deduped) == 5
    assert removals[0].reason == "confirmed_same_name_duplicate"
    assert len(candidates) == 2
    assert int(deduped["duplicate_candidate"].sum()) == 2


def test_physical_road_length_handles_bidirectional_oneway_and_parallel_edges() -> None:
    G = nx.MultiDiGraph(crs="EPSG:4326")
    # Nodes in Cairo (~100m apart along x)
    G.add_node(1, x=31.33000, y=30.06000)
    G.add_node(2, x=31.33100, y=30.06000)
    G.add_node(3, x=31.33200, y=30.06000)

    # 1. Bidirectional street between 1 and 2 (reciprocal edges, same geometry) -> 1 physical segment
    line_12 = LineString([(31.33000, 30.06000), (31.33100, 30.06000)])
    G.add_edge(1, 2, key=0, osmid=101, highway="residential", length=96.4, geometry=line_12)
    G.add_edge(2, 1, key=0, osmid=101, highway="residential", length=96.4, geometry=line_12)

    # 2. One-way street between 2 and 3 -> 1 physical segment (must NOT be halved!)
    line_23 = LineString([(31.33100, 30.06000), (31.33200, 30.06000)])
    G.add_edge(2, 3, key=0, osmid=102, highway="residential", oneway=True, length=96.4, geometry=line_23)

    # 3. Parallel footway between 1 and 2 (key=1, distinct geometry) -> 1 additional physical segment
    line_12_par = LineString([(31.33000, 30.06010), (31.33100, 30.06010)])
    G.add_edge(1, 2, key=1, osmid=103, highway="footway", length=96.4, geometry=line_12_par)
    G.add_edge(2, 1, key=1, osmid=103, highway="footway", length=96.4, geometry=line_12_par)

    metrics = compute_physical_road_metrics(G, area_sqkm=1.0, metric_crs="EPSG:32636")
    assert metrics["directed_edge_count"] == 5
    assert metrics["physical_segment_count"] == 3
    assert metrics["reciprocal_edges_collapsed"] == 2
    # Physical length (~3 * 96.4m = 0.289 km) must be > 0.5 * directed_length (~0.482 km) because of the one-way edge
    assert metrics["physical_length_km"] > (metrics["directed_length_km"] * 0.5)
    assert metrics["physical_density_km_per_sqkm"] == pytest.approx(metrics["physical_length_km"], rel=1e-3)


def test_tag_completeness_distinguishes_missing_from_negative() -> None:
    edges = gpd.GeoDataFrame(
        {
            "highway": ["residential", "footway", "residential", "living_street"],
            "sidewalk": ["both", "no", None, ""],
            "surface": ["asphalt", None, None, None],
            "lit": ["yes", "no", None, None],
            "geometry": [LineString([(0, 0), (1, 1)])] * 4,
        },
        crs="EPSG:4326",
    )
    pois = gpd.GeoDataFrame({"name": ["Clinic A", None], "geometry": [Point(0, 0), Point(1, 1)]}, crs="EPSG:4326")
    comp = compute_tag_completeness(edges, pois)
    assert comp["roads"]["road_sidewalk_any_pct"] == 50.0
    assert comp["roads"]["road_sidewalk_explicit_no_pct"] == 25.0
    assert comp["roads"]["road_sidewalk_missing_pct"] == 50.0
    assert comp["roads"]["road_lit_explicit_no_pct"] == 25.0
    assert comp["pois"]["poi_name_pct"] == 50.0


def test_report_to_dataset_consistency() -> None:
    root = get_project_root()
    for area_id in ["nasr_city", "heliopolis", "obour_city"]:
        stats_path = root / "data" / "reports" / "eda" / f"{area_id}_eda_stats.json"
        if not stats_path.exists():
            pytest.skip(f"{stats_path} not generated yet")
        eda = json.loads(stats_path.read_text(encoding="utf-8"))
        pois = gpd.read_file(root / "data" / "processed" / "pois" / f"{area_id}_pois.geojson")
        assert eda["pois"]["total_facilities"] == len(pois)
        assert str(pois.crs).upper() == "EPSG:4326"
        assert pois.geometry.is_valid.all()

        roads_path = root / "data" / "processed" / "roads" / f"{area_id}_roads.gpkg"
        if not roads_path.exists():
            continue
        nodes = gpd.read_file(roads_path, layer="nodes")
        edges = gpd.read_file(roads_path, layer="edges")
        assert eda["roads"]["nodes"] == len(nodes)
        assert eda["roads"]["directed_edge_count"] == len(edges)
        assert edges.geometry.is_valid.all()
