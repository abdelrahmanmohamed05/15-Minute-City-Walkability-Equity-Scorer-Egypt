"""Comprehensive unit and integration tests for Phase 4 Walkability Scoring."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
import pytest
from shapely.geometry import LineString, Point, Polygon

from geospatial.config.loader import get_project_root, load_walkability_config
from geospatial.scoring.composite import classify_score, compute_composite_scores
from geospatial.scoring.dimensions import (
    compute_accessibility_dimension,
    compute_local_network_dimensions,
    compute_service_diversity_dimension,
)
from geospatial.scoring.infrastructure_diagnostic import compute_infrastructure_diagnostic
from geospatial.scoring.normalization import capped_ratio_score
from geospatial.scoring.sensitivity import run_sensitivity_analysis


# 1. Normalization Tests
def test_normalization_capped_ratio_and_edge_cases() -> None:
    assert capped_ratio_score(0.0, 10.0) == 0.0
    assert capped_ratio_score(5.0, 10.0) == 50.0
    assert capped_ratio_score(25.0, 10.0) == 100.0  # capped above threshold
    assert capped_ratio_score(None, 10.0) is None
    assert capped_ratio_score(float("nan"), 10.0) is None
    with pytest.raises(ValueError):
        capped_ratio_score(5.0, 0.0)
    with pytest.raises(ValueError):
        capped_ratio_score(-1.0, 10.0)


# 2. Accessibility Dimension Tests
def test_accessibility_dimension_cumulative_and_empty_categories() -> None:
    walk_cfg = load_walkability_config()
    df = pd.DataFrame(
        {
            "origin_status": ["valid", "valid", "unsnapped_beyond_max_distance"],
            "reachable_healthcare_5m": [2, 0, 0],
            "reachable_education_5m": [2, 0, 0],
            "reachable_grocery_5m": [3, 0, 0],
            "reachable_parks_recreation_5m": [2, 0, 0],
            "reachable_public_transport_5m": [3, 0, 0],
            "reachable_healthcare_10m": [2, 0, 0],
            "reachable_education_10m": [2, 0, 0],
            "reachable_grocery_10m": [3, 0, 0],
            "reachable_parks_recreation_10m": [2, 0, 0],
            "reachable_public_transport_10m": [3, 0, 0],
            "reachable_healthcare_15m": [2, 0, 0],
            "reachable_education_15m": [2, 0, 0],
            "reachable_grocery_15m": [3, 0, 0],
            "reachable_parks_recreation_15m": [2, 0, 0],
            "reachable_public_transport_15m": [3, 0, 0],
        }
    )
    res = compute_accessibility_dimension(df, walk_cfg.accessibility)
    assert res.loc[0, "accessibility_score"] == 100.0
    assert res.loc[1, "accessibility_score"] == 0.0
    assert np.isnan(res.loc[2, "accessibility_score"])


# 3. Connectivity & Network Density Tests
def test_connectivity_excludes_virtual_nodes_and_handles_reciprocal_parallel_selfloop() -> None:
    walk_cfg = load_walkability_config()
    G = nx.MultiDiGraph(crs="EPSG:4326")
    # Real 3-way intersection at node 1 (connected to 2, 3, 4) + virtual POI node + self-loop + disconnected node
    G.add_node(1, x=31.3300, y=30.0600)
    G.add_node(2, x=31.3310, y=30.0600)
    G.add_node(3, x=31.3300, y=30.0610)
    G.add_node(4, x=31.3290, y=30.0600)
    G.add_node(-1000001, x=31.3305, y=30.0600, is_virtual_poi_node=True)  # must be ignored!
    G.add_node(99, x=31.4000, y=30.1000)  # disconnected outside 500m buffer

    for u, v in [(1, 2), (2, 1), (1, 3), (3, 1), (1, 4), (4, 1)]:
        G.add_edge(u, v, key=0, osmid=u + v, highway="residential", geometry=LineString([(G.nodes[u]["x"], G.nodes[u]["y"]), (G.nodes[v]["x"], G.nodes[v]["y"])]))
    # Parallel edge between 1 and 2
    G.add_edge(1, 2, key=1, osmid=999, highway="footway", geometry=LineString([(31.3300, 30.06005), (31.3310, 30.06005)]))
    # Self-loop on node 2
    G.add_edge(2, 2, key=0, osmid=888, highway="residential", geometry=LineString([(31.3310, 30.0600), (31.3311, 30.0601), (31.3310, 30.0600)]))

    origins = gpd.GeoDataFrame(
        {"origin_id": ["o1", "o_bad"], "origin_status": ["valid", "unsnapped"]},
        geometry=[Point(31.3300, 30.0600), Point(31.3300, 30.0600)],
        crs="EPSG:4326",
    )
    res = compute_local_network_dimensions(origins, G, walk_cfg.connectivity, walk_cfg.network_density)
    assert res.loc[0, "local_real_nodes"] == 4  # virtual node -1000001 excluded!
    assert res.loc[0, "local_intersections_3plus"] >= 1
    assert 0.0 <= res.loc[0, "connectivity_score"] <= 100.0
    assert 0.0 < res.loc[0, "network_density_score"] <= 100.0
    assert np.isnan(res.loc[1, "connectivity_score"])


# 4. Service Diversity Tests
def test_service_diversity_shannon_index() -> None:
    walk_cfg = load_walkability_config()
    df = pd.DataFrame(
        {
            "origin_status": ["valid", "valid", "valid", "valid"],
            "reachable_healthcare_15m": [5, 2, 10, 0],
            "reachable_education_15m": [0, 2, 1, 0],
            "reachable_grocery_15m": [0, 2, 1, 0],
            "reachable_parks_recreation_15m": [0, 2, 1, 0],
            "reachable_public_transport_15m": [0, 2, 1, 0],
        }
    )
    res = compute_service_diversity_dimension(df, walk_cfg.service_diversity)
    assert res.loc[0, "service_diversity_score"] == 0.0       # 1 category only -> H=0
    assert res.loc[1, "service_diversity_score"] == 100.0     # equal across all 5 -> H_norm=1
    assert 0.0 < res.loc[2, "service_diversity_score"] < 100.0  # unequal
    assert res.loc[3, "service_diversity_score"] == 0.0       # zero reachable facilities


# 5. Composite Score, Classification & Missing-Data Policy Tests
def test_composite_score_missing_data_and_classification() -> None:
    walk_cfg = load_walkability_config()
    assert classify_score(10.0, walk_cfg.classifications) == "Very Low"
    assert classify_score(30.0, walk_cfg.classifications) == "Low"
    assert classify_score(50.0, walk_cfg.classifications) == "Moderate"
    assert classify_score(70.0, walk_cfg.classifications) == "High"
    assert classify_score(90.0, walk_cfg.classifications) == "Very High"
    assert classify_score(None, walk_cfg.classifications) == "Incomplete"

    dim_df = pd.DataFrame(
        {
            "accessibility_score": [80.0, 80.0],
            "connectivity_score": [60.0, np.nan],
            "service_diversity_score": [50.0, 50.0],
            "network_density_score": [40.0, 40.0],
        }
    )
    comp = compute_composite_scores(dim_df, walk_cfg)
    assert comp.loc[0, "walkability_score"] == pytest.approx(0.4 * 80 + 0.2 * 60 + 0.2 * 50 + 0.2 * 40)
    assert comp.loc[0, "walkability_class"] == "High"
    assert comp.loc[0, "score_completeness"] == "complete"
    assert np.isnan(comp.loc[1, "walkability_score"])
    assert comp.loc[1, "walkability_class"] == "Incomplete"
    assert comp.loc[1, "missing_dimensions"] == "connectivity"


# 6. Sensitivity Analysis Tests
def test_sensitivity_analysis_scenarios_and_spearman() -> None:
    walk_cfg = load_walkability_config()
    dim_df = pd.DataFrame(
        {
            "accessibility_score": [20.0, 40.0, 60.0, 80.0],
            "connectivity_score": [30.0, 50.0, 70.0, 90.0],
            "service_diversity_score": [10.0, 30.0, 50.0, 70.0],
            "network_density_score": [25.0, 45.0, 65.0, 85.0],
        }
    )
    sens = run_sensitivity_analysis(dim_df, walk_cfg)
    assert len(sens) == len(walk_cfg.sensitivity_scenarios)
    base_row = sens[sens["scenario"] == "baseline"].iloc[0]
    assert base_row["spearman_rho_vs_baseline"] == pytest.approx(1.0)


# 7. Infrastructure Diagnostic Test
def test_infrastructure_diagnostic_missing_not_negative() -> None:
    G = nx.MultiDiGraph(crs="EPSG:4326")
    G.add_node(1, x=31.330, y=30.060)
    G.add_node(2, x=31.331, y=30.060)
    G.add_node(3, x=31.332, y=30.060)
    G.add_edge(1, 2, key=0, sidewalk="no", surface="asphalt")
    G.add_edge(2, 3, key=0)  # missing tags
    diag = compute_infrastructure_diagnostic(G, min_coverage_threshold_pct=50.0)
    assert diag["sidewalk_observed_pct"] == 50.0
    assert diag["sidewalk_explicit_no_pct"] == 50.0
    assert diag["sidewalk_missing_pct"] == 50.0
    assert diag["included_in_composite"] is False


# 8. CLI & Real Outputs Integration Tests
def test_phase4_cli_pending_boundary_and_missing_inputs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import scripts.run_phase4_pipeline as cli4

    monkeypatch.setattr(cli4, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["run_phase4_pipeline.py", "--area", "obour_city_nuca"])
    assert cli4.main() == 1

    monkeypatch.setattr("sys.argv", ["run_phase4_pipeline.py", "--area", "heliopolis"])
    with pytest.raises(FileNotFoundError):
        cli4.main()


def test_phase4_outputs_crs_geometry_and_report_consistency() -> None:
    root = get_project_root()
    for area_id in ["nasr_city", "heliopolis", "obour_city"]:
        sum_path = root / "data" / "processed" / "walkability" / f"{area_id}_walkability_summary.json"
        if not sum_path.exists():
            pytest.skip(f"Phase 4 outputs not generated yet for {area_id}")
        summary = json.loads(sum_path.read_text(encoding="utf-8"))
        gdf = gpd.read_file(root / "data" / "processed" / "walkability" / f"{area_id}_walkability_scores.gpkg")
        csv_df = pd.read_csv(root / "data" / "processed" / "walkability" / f"{area_id}_walkability_scores.csv")
        assert str(gdf.crs).upper() == "EPSG:4326"
        assert gdf.geometry.is_valid.all()
        assert not gdf.geometry.is_empty.any()
        assert summary["total_origins"] == len(gdf) == len(csv_df)
        assert summary["complete_score_origins"] == int((csv_df["score_completeness"] == "complete").sum())
        valid_s = csv_df.loc[csv_df["score_completeness"] == "complete", "walkability_score"]
        assert (valid_s >= 0.0).all() and (valid_s <= 100.0).all()
