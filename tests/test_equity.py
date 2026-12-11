"""Unit and integration tests for Phase 5 Spatial Equity Analysis."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Point, Polygon

from geospatial.config.loader import get_project_root
from geospatial.equity.inequality import (
    lorenz_curve_df,
    quantile_gap,
    weighted_atkinson,
    weighted_gini,
    weighted_mean,
    weighted_theil,
)
from geospatial.equity.population_allocation import (
    allocate_population_nearest_origin,
    allocate_population_voronoi,
)


# 1. Population Allocation Tests
def test_voronoi_allocation_conserves_population_and_tracks_unassigned() -> None:
    boundary = gpd.GeoDataFrame(
        geometry=[Polygon([(31.329, 30.059), (31.333, 30.059), (31.333, 30.063), (31.329, 30.063)])],
        crs="EPSG:4326",
    )
    pop_cells = gpd.GeoDataFrame(
        {
            "cell_id": ["c1", "c2"],
            "population": [100.0, 50.0],
        },
        geometry=[
            Polygon([(31.3295, 30.0595), (31.3305, 30.0595), (31.3305, 30.0605), (31.3295, 30.0605)]),
            Polygon([(31.3315, 30.0615), (31.3325, 30.0615), (31.3325, 30.0625), (31.3315, 30.0625)]),
        ],
        crs="EPSG:4326",
    )
    origins = gpd.GeoDataFrame(
        {
            "origin_id": ["o_valid", "o_unsnapped"],
            "orig_lon": [31.3300, 31.3320],
            "orig_lat": [30.0600, 30.0620],
            "origin_status": ["valid", "unsnapped_beyond_max_distance"],
        },
        geometry=[Point(31.3300, 30.0600), Point(31.3320, 30.0620)],
        crs="EPSG:4326",
    )
    alloc_gdf, summary = allocate_population_voronoi(pop_cells, origins, boundary)
    assert summary["reconciliation_error_pct"] < 0.01
    assert summary["allocated_to_valid_origins"] == pytest.approx(100.0, abs=0.5)
    assert summary["unassigned_population"] == pytest.approx(50.0, abs=0.5)
    assert len(alloc_gdf) == 2

    # Nearest-origin alternative test
    alt_gdf, alt_sum = allocate_population_nearest_origin(pop_cells, origins, max_dist_m=300.0)
    assert alt_sum["allocated_to_valid_origins"] + alt_sum["unassigned_population"] == pytest.approx(150.0, abs=0.1)


# 2. Inequality Metrics Tests
def test_gini_lorenz_theil_atkinson_and_quantile_gap() -> None:
    # Equal accessibility -> Gini = 0, Theil = 0, Atkinson = 0
    vals_eq = np.array([50.0, 50.0, 50.0])
    wts_eq = np.array([100.0, 200.0, 300.0])
    assert weighted_mean(vals_eq, wts_eq) == pytest.approx(50.0)
    assert weighted_gini(vals_eq, wts_eq) == 0.0
    assert weighted_theil(vals_eq, wts_eq)["theil_t"] == 0.0
    assert weighted_atkinson(vals_eq, wts_eq, epsilon=0.5) == 0.0

    # Unequal accessibility with zero value
    vals_un = np.array([0.0, 20.0, 80.0, 100.0])
    wts_un = np.array([100.0, 100.0, 100.0, 100.0])
    gini = weighted_gini(vals_un, wts_un)
    assert gini is not None and 0.3 < gini < 0.7

    lorenz = lorenz_curve_df(vals_un, wts_un)
    assert lorenz["cum_pop_share"].iloc[0] == 0.0 and lorenz["cum_pop_share"].iloc[-1] == 1.0
    assert lorenz["cum_access_share"].iloc[0] == 0.0 and lorenz["cum_access_share"].iloc[-1] == 1.0
    assert lorenz["cum_pop_share"].is_monotonic_increasing
    assert lorenz["cum_access_share"].is_monotonic_increasing

    theil = weighted_theil(vals_un, wts_un)
    assert theil["zero_value_pop_pct"] == 25.0
    # Standard weighted Theil T: mu=50, 0.25*(0.4*ln(0.4) + 1.6*ln(1.6) + 2.0*ln(2.0)) = 0.442946
    assert theil["theil_t"] == pytest.approx(0.442946, abs=1e-5)
    assert theil["theil_positive_access_only"] is not None and theil["theil_positive_access_only"] < theil["theil_t"]

    # Unequal values without zero access: conventional weighted Theil T
    vals_pos = np.array([20.0, 80.0, 100.0])
    wts_pos = np.array([100.0, 200.0, 100.0])
    mu_pos = (20 * 100 + 80 * 200 + 100 * 100) / 400.0  # 70.0
    expected_pos = (
        0.25 * (20 / mu_pos) * np.log(20 / mu_pos)
        + 0.50 * (80 / mu_pos) * np.log(80 / mu_pos)
        + 0.25 * (100 / mu_pos) * np.log(100 / mu_pos)
    )
    assert weighted_theil(vals_pos, wts_pos)["theil_t"] == pytest.approx(expected_pos, abs=1e-5)

    # Population-weight scaling invariance
    assert weighted_theil(vals_un, wts_un * 7.5)["theil_t"] == pytest.approx(theil["theil_t"], abs=1e-6)

    # Missing values excluded consistently (not treated as zero)
    vals_nan = np.array([0.0, 20.0, 80.0, 100.0, np.nan])
    wts_nan = np.array([100.0, 100.0, 100.0, 100.0, 500.0])
    theil_nan = weighted_theil(vals_nan, wts_nan)
    assert theil_nan["theil_t"] == pytest.approx(theil["theil_t"], abs=1e-6)
    assert theil_nan["zero_value_pop_pct"] == 25.0

    # Atkinson eps=1.0 is undefined at zero -> returns None; eps=0.5 is defined
    assert weighted_atkinson(vals_un, wts_un, epsilon=1.0) is None
    assert weighted_atkinson(vals_un, wts_un, epsilon=0.5) is not None

    qgap = quantile_gap(vals_un, wts_un, q=0.25)
    assert qgap["bottom_mean"] == 0.0 and qgap["top_mean"] == 100.0 and qgap["abs_gap"] == 100.0


# 3. CLI & Real Outputs Integration Tests
def test_phase5_cli_pending_boundary_and_missing_inputs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import scripts.run_equity as cli5

    monkeypatch.setattr(cli5, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["run_equity.py", "--area", "obour_city_nuca"])
    assert cli5.main() == 1

    monkeypatch.setattr("sys.argv", ["run_equity.py", "--area", "heliopolis"])
    with pytest.raises(FileNotFoundError):
        cli5.main()


def test_phase5_outputs_crs_geometry_and_consistency() -> None:
    root = get_project_root()
    for area_id in ["nasr_city", "heliopolis", "obour_city"]:
        eq_sum_path = root / "data" / "processed" / "equity" / f"{area_id}_equity_summary.json"
        if not eq_sum_path.exists():
            pytest.skip(f"Phase 5 outputs not generated yet for {area_id}")
        s = json.loads(eq_sum_path.read_text(encoding="utf-8"))
        pop_gdf = gpd.read_file(root / "data" / "processed" / "population" / f"{area_id}_population_by_origin.gpkg")
        under_gdf = gpd.read_file(root / "data" / "processed" / "equity" / f"{area_id}_underserved_population.gpkg")
        lorenz_path = root / "data" / "processed" / "equity" / f"{area_id}_lorenz_curve.csv"

        assert str(pop_gdf.crs).upper() == "EPSG:4326"
        assert str(under_gdf.crs).upper() == "EPSG:4326"
        assert pop_gdf.geometry.is_valid.all()
        assert under_gdf.geometry.is_valid.all()
        assert s["population_allocation"]["reconciliation_error_pct"] < 0.5
        inequality = s["equity_metrics"]["inequality"]
        assert 0.0 <= inequality["gini_accessibility_score"] <= 1.0
        if lorenz_path.exists():
            lorenz = pd.read_csv(lorenz_path)
            assert lorenz["cum_pop_share"].iloc[-1] == pytest.approx(1.0)
            assert lorenz["cum_access_share"].iloc[-1] == pytest.approx(1.0)
