"""End-to-end Phase 5 Spatial Equity Analysis pipeline and reporting."""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd

from geospatial.config.loader import EquityConfig, OSMTagConfig, StudyAreaConfig, get_project_root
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
from geospatial.equity.population_validation import validate_and_clip_population

logger = logging.getLogger(__name__)


def _evaluate_underserved(
    df: pd.DataFrame,
    scenarios: dict[str, dict[str, Any]],
    total_valid_pop: float,
) -> dict[str, Any]:
    """Evaluate all configured underserved-population scenarios."""
    results: dict[str, Any] = {}
    for name, cfg in scenarios.items():
        stype = cfg["type"]
        if stype == "zero_access":
            t = int(cfg.get("threshold_min", 15))
            mask = df[f"reachable_total_{t}m"] == 0
        elif stype == "min_poi_count":
            t = int(cfg.get("threshold_min", 15))
            mc = int(cfg.get("min_count", 3))
            mask = df[f"reachable_total_{t}m"] < mc
        elif stype == "min_accessibility_score":
            ms = float(cfg.get("min_score", 30.0))
            mask = df["accessibility_score"].notna() & (df["accessibility_score"] < ms)
        elif stype == "combined_walkability_access":
            mw = float(cfg.get("min_walkability_score", 40.0))
            ma = float(cfg.get("min_accessibility_score", 30.0))
            mask = (
                df["walkability_score"].notna()
                & df["accessibility_score"].notna()
                & (df["walkability_score"] < mw)
                & (df["accessibility_score"] < ma)
            )
        else:
            continue

        pop_under = float(df.loc[mask, "allocated_population"].sum())
        results[name] = {
            "description": cfg.get("description", ""),
            "underserved_population": round(pop_under, 2),
            "pct_of_valid_population": round(100.0 * pop_under / total_valid_pop, 2) if total_valid_pop > 0 else 0.0,
            "affected_origins": int(mask.sum()),
        }
    return results


def _compute_equity_core(
    merged_df: pd.DataFrame,
    categories: list[str],
    eq_cfg: EquityConfig,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Compute population-weighted accessibility, coverage, walkability, and inequality metrics."""
    valid_df = merged_df[merged_df["origin_status"] == "valid"].copy()
    total_valid_pop = float(valid_df["allocated_population"].sum())
    pop_weights = valid_df["allocated_population"]

    # 1. Population-weighted average reachable POIs (5, 10, 15m) & category 15m
    pw_total = {
        f"{t}m": round(weighted_mean(valid_df[f"reachable_total_{t}m"], pop_weights) or 0.0, 3)
        for t in (5, 10, 15)
    }
    pw_cats_15m = {
        cat: round(weighted_mean(valid_df[f"reachable_{cat}_15m"], pop_weights) or 0.0, 3)
        for cat in categories
    }
    pw_acc_score = weighted_mean(valid_df["accessibility_score"], pop_weights)

    # 2. Population coverage at 5, 10, 15m
    min_poi_target = int(eq_cfg.coverage_criteria.get("min_service_poi_count", 3))
    coverage: dict[str, Any] = {}
    for t in (5, 10, 15):
        col = f"reachable_total_{t}m"
        pop_ge1 = float(valid_df.loc[valid_df[col] >= 1, "allocated_population"].sum())
        pop_min = float(valid_df.loc[valid_df[col] >= min_poi_target, "allocated_population"].sum())
        coverage[f"{t}m"] = {
            "pop_with_ge_1_poi": round(pop_ge1, 2),
            "pct_with_ge_1_poi": round(100.0 * pop_ge1 / total_valid_pop, 2) if total_valid_pop > 0 else 0.0,
            "pop_with_ge_target_pois": round(pop_min, 2),
            "pct_with_ge_target_pois": round(100.0 * pop_min / total_valid_pop, 2) if total_valid_pop > 0 else 0.0,
            "pop_without_access": round(total_valid_pop - pop_ge1, 2),
        }

    # 3. Population-weighted Walkability Score (complete scores only)
    comp_mask = valid_df["score_completeness"] == "complete"
    comp_pop = float(valid_df.loc[comp_mask, "allocated_population"].sum())
    excl_pop = total_valid_pop - comp_pop
    pw_walk = weighted_mean(valid_df.loc[comp_mask, "walkability_score"], valid_df.loc[comp_mask, "allocated_population"])
    unw_walk = float(valid_df.loc[comp_mask, "walkability_score"].mean()) if comp_mask.any() else None

    # 4. Inequality metrics on 15-min Accessibility Score (0-100) and reachable POIs (15m)
    gini_acc = weighted_gini(valid_df["accessibility_score"], pop_weights)
    gini_pois_15m = weighted_gini(valid_df["reachable_total_15m"], pop_weights)
    lorenz = lorenz_curve_df(valid_df["accessibility_score"], pop_weights)
    theil_acc = weighted_theil(valid_df["accessibility_score"], pop_weights)
    atk_05 = weighted_atkinson(valid_df["accessibility_score"], pop_weights, epsilon=0.5)
    atk_10 = weighted_atkinson(valid_df["accessibility_score"], pop_weights, epsilon=1.0)
    q_share = float(eq_cfg.inequality.get("quantile_share", 0.20))
    q_gap_acc = quantile_gap(valid_df["accessibility_score"], pop_weights, q=q_share)
    q_gap_walk = quantile_gap(valid_df.loc[comp_mask, "walkability_score"], valid_df.loc[comp_mask, "allocated_population"], q=q_share)

    # 5. Underserved population scenarios
    underserved = _evaluate_underserved(valid_df, eq_cfg.underserved_scenarios, total_valid_pop)

    metrics = {
        "valid_allocated_population": round(total_valid_pop, 2),
        "population_weighted_reachable_pois": pw_total,
        "population_weighted_category_pois_15m": pw_cats_15m,
        "population_weighted_accessibility_score": round(pw_acc_score, 3) if pw_acc_score is not None else None,
        "population_coverage": coverage,
        "walkability_score_comparison": {
            "complete_score_population": round(comp_pop, 2),
            "excluded_incomplete_population": round(excl_pop, 2),
            "score_population_coverage_pct": round(100.0 * comp_pop / total_valid_pop, 2) if total_valid_pop > 0 else 0.0,
            "population_weighted_mean": round(pw_walk, 3) if pw_walk is not None else None,
            "unweighted_origin_mean": round(unw_walk, 3) if unw_walk is not None else None,
        },
        "inequality": {
            "evaluated_variable": "Phase 4 Accessibility Score (0-100, higher is better)",
            "gini_accessibility_score": gini_acc,
            "gini_reachable_pois_15m": gini_pois_15m,
            "theil_accessibility_score": theil_acc,
            "atkinson_eps_0_5": atk_05,
            "atkinson_eps_1_0": atk_10,
            "quantile_gap_accessibility_20pct": q_gap_acc,
            "quantile_gap_walkability_20pct": q_gap_walk,
        },
        "underserved_scenarios": underserved,
    }
    return metrics, lorenz


def run_equity_for_area(
    area: StudyAreaConfig,
    eq_cfg: EquityConfig,
    tag_cfg: OSMTagConfig,
    root: Path | None = None,
) -> dict[str, Any]:
    """Execute full Phase 5 validation, allocation, equity metrics, sensitivity, and reporting."""
    base = root or get_project_root()

    boundary_path = area.resolve_path(area.boundary_file_processed, base)
    acc_path = base / "data" / "processed" / "accessibility" / f"{area.id}_accessibility.gpkg"
    walk_path = base / "data" / "processed" / "walkability" / f"{area.id}_walkability_scores.gpkg"
    dq_path = base / "data" / "processed" / "walkability" / f"{area.id}_data_quality.json"

    for p in (boundary_path, acc_path, walk_path, dq_path):
        if not p.exists():
            raise FileNotFoundError(f"Required input missing for Phase 5 ({area.id}): {p}")

    boundary_gdf = gpd.read_file(boundary_path)
    acc_gdf = gpd.read_file(acc_path)
    walk_gdf = gpd.read_file(walk_path)
    p4_dq = json.loads(dq_path.read_text(encoding="utf-8"))

    # Stage D: Population Validation & Area-Weighted Boundary Clipping
    pop_cells_gdf, pop_val_summary = validate_and_clip_population(area, eq_cfg, root=base)

    # Link Phase 3 accessibility + Phase 4 walkability on origin_id
    walk_cols = [
        "origin_id", "accessibility_score", "connectivity_score",
        "service_diversity_score", "network_density_score",
        "walkability_score", "walkability_class", "score_completeness",
    ]
    base_origins = acc_gdf.merge(walk_gdf[walk_cols], on="origin_id", how="left")

    # Stage E: Primary Voronoi Area-Weighted Allocation
    alloc_gdf, alloc_summary = allocate_population_voronoi(
        pop_cells_gdf=pop_cells_gdf,
        origins_gdf=base_origins,
        boundary_gdf=boundary_gdf,
        metric_crs=area.crs.metric,
        storage_crs=area.crs.storage,
    )

    # Save Phase 5 population outputs
    pop_out_dir = base / "data" / "processed" / "population"
    pop_out_dir.mkdir(parents=True, exist_ok=True)
    alloc_gdf.to_file(pop_out_dir / f"{area.id}_population_by_origin.gpkg", driver="GPKG")
    alloc_gdf.drop(columns=["geometry"]).to_csv(pop_out_dir / f"{area.id}_population_allocation.csv", index=False)
    pop_full_summary = {"validation": pop_val_summary, "allocation": alloc_summary}
    (pop_out_dir / f"{area.id}_population_summary.json").write_text(
        json.dumps(pop_full_summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Stage F: Equity & Inequality Metrics
    categories = list(tag_cfg.poi_categories.keys())
    eq_metrics, lorenz_df = _compute_equity_core(alloc_gdf, categories, eq_cfg)

    # Sensitivity: Alternative nearest-origin allocation
    alt_alloc_gdf, alt_alloc_sum = allocate_population_nearest_origin(
        pop_cells_gdf=pop_cells_gdf,
        origins_gdf=base_origins,
        max_dist_m=float(eq_cfg.allocation.get("max_cell_to_origin_dist_m", 300.0)),
        metric_crs=area.crs.metric,
    )
    alt_eq_metrics, _ = _compute_equity_core(alt_alloc_gdf, categories, eq_cfg)

    sensitivity = {
        "baseline_voronoi": {
            "allocated_pop": alloc_summary["allocated_to_valid_origins"],
            "unassigned_pct": alloc_summary["unassigned_pct"],
            "pw_reachable_15m": eq_metrics["population_weighted_reachable_pois"]["15m"],
            "pw_walkability": eq_metrics["walkability_score_comparison"]["population_weighted_mean"],
            "gini_accessibility": eq_metrics["inequality"]["gini_accessibility_score"],
            "underserved_zero_access_pct": eq_metrics["underserved_scenarios"]["zero_access_15m"]["pct_of_valid_population"],
        },
        "nearest_valid_origin_300m": {
            "allocated_pop": alt_alloc_sum["allocated_to_valid_origins"],
            "unassigned_pct": alt_alloc_sum["unassigned_pct"],
            "pw_reachable_15m": alt_eq_metrics["population_weighted_reachable_pois"]["15m"],
            "pw_walkability": alt_eq_metrics["walkability_score_comparison"]["population_weighted_mean"],
            "gini_accessibility": alt_eq_metrics["inequality"]["gini_accessibility_score"],
            "underserved_zero_access_pct": alt_eq_metrics["underserved_scenarios"]["zero_access_15m"]["pct_of_valid_population"],
        },
        "alternative_population_source_note": "Only WorldPop 2020 Constrained is locally acquired; cross-source sensitivity pending CAPMAS/GHSL acquisition.",
    }

    # Save Phase 5 equity outputs
    eq_out_dir = base / "data" / "processed" / "equity"
    eq_out_dir.mkdir(parents=True, exist_ok=True)
    pw_cols = [
        "origin_id", "orig_lon", "orig_lat", "origin_status", "allocated_population",
        "reachable_total_5m", "reachable_total_10m", "reachable_total_15m",
        "accessibility_score", "walkability_score", "walkability_class", "score_completeness",
    ]
    alloc_gdf[pw_cols].to_csv(eq_out_dir / f"{area.id}_population_weighted_accessibility.csv", index=False)
    lorenz_df.to_csv(eq_out_dir / f"{area.id}_lorenz_curve.csv", index=False)

    # Save underserved origins spatial layer (flagged per scenario)
    under_gdf = alloc_gdf[pw_cols + ["geometry"]].copy()
    under_gdf["is_zero_access_15m"] = under_gdf["reachable_total_15m"] == 0
    under_gdf["is_below_3_pois_15m"] = under_gdf["reachable_total_15m"] < 3
    under_gdf["is_low_acc_score"] = under_gdf["accessibility_score"].notna() & (under_gdf["accessibility_score"] < 30.0)
    under_gdf.to_file(eq_out_dir / f"{area.id}_underserved_population.gpkg", driver="GPKG")

    full_summary = {
        "study_area_id": area.id,
        "name": area.name,
        "admin_definition": area.admin_definition,
        "population_validation": pop_val_summary,
        "population_allocation": alloc_summary,
        "equity_metrics": eq_metrics,
        "sensitivity": sensitivity,
        "phase4_data_quality": p4_dq,
    }
    (eq_out_dir / f"{area.id}_equity_metrics.json").write_text(
        json.dumps(eq_metrics, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (eq_out_dir / f"{area.id}_equity_summary.json").write_text(
        json.dumps(full_summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Write per-area Phase 5 reports
    _write_area_reports(area, full_summary, base / "data" / "reports" / "phase5")
    return full_summary


def _write_area_reports(area: StudyAreaConfig, s: dict[str, Any], rep_dir: Path) -> None:
    rep_dir.mkdir(parents=True, exist_ok=True)
    pv = s["population_validation"]
    pa = s["population_allocation"]
    em = s["equity_metrics"]
    ws = em["walkability_score_comparison"]
    ineq = em["inequality"]
    dq = s["phase4_data_quality"]

    alloc_lines = [
        f"# Population Allocation Report: {area.name} (`{area.id}`)",
        "",
        f"- **Admin Definition**: {area.admin_definition}",
        f"- **Population Source**: `{pv['source_id']}` (Reference Year: {pv['reference_year']})",
        f"- **Total Area-Weighted Population**: {pa['total_boundary_population']:,.2f}",
        f"- **Allocated to Valid Origins**: {pa['allocated_to_valid_origins']:,.2f}",
        f"- **Unassigned Population (unsnapped catchments)**: {pa['unassigned_population']:,.2f} ({pa['unassigned_pct']}%)",
        f"- **Reconciliation Error**: {pa['reconciliation_error_pct']}%",
        "",
    ]
    (rep_dir / f"{area.id}_population_allocation_report.md").write_text("\n".join(alloc_lines), encoding="utf-8")

    eq_lines = [
        f"# Spatial Equity Report: {area.name} (`{area.id}`)",
        "",
        f"- **Admin Definition**: {area.admin_definition}",
        f"- **Valid Allocated Population**: {em['valid_allocated_population']:,.2f}",
        f"- **Pop-Weighted Reachable POIs (5 / 10 / 15m)**: {em['population_weighted_reachable_pois']}",
        f"- **Pop-Weighted Accessibility Score (0–100)**: {em['population_weighted_accessibility_score']}",
        f"- **Pop-Weighted vs. Unweighted Walkability Score**: {ws['population_weighted_mean']} vs. {ws['unweighted_origin_mean']} (score pop coverage: {ws['score_population_coverage_pct']}%)",
        "",
        "## Population Coverage",
    ]
    for t, cov in em["population_coverage"].items():
        eq_lines.append(f"- **{t}**: {cov['pct_with_ge_1_poi']}% >=1 POI | {cov['pct_with_ge_target_pois']}% >=3 POIs")
    eq_lines.extend(
        [
            "",
            "## Inequality Metrics (Accessibility Score)",
            f"- **Gini (Accessibility Score)**: {ineq['gini_accessibility_score']} | **Gini (15m POIs)**: {ineq['gini_reachable_pois_15m']}",
            f"- **Theil T**: {ineq['theil_accessibility_score']}",
            f"- **Atkinson (eps=0.5 / 1.0)**: {ineq['atkinson_eps_0_5']} / {ineq['atkinson_eps_1_0']}",
            f"- **Bottom 20% vs. Top 20% Mean (Gap)**: {ineq['quantile_gap_accessibility_20pct']}",
            "",
            "## Underserved Population Scenarios",
        ]
    )
    for sc_name, sc in em["underserved_scenarios"].items():
        eq_lines.append(f"- **{sc_name}**: {sc['underserved_population']:,.0f} people ({sc['pct_of_valid_population']}%, {sc['affected_origins']} origins)")
    eq_lines.append("")
    (rep_dir / f"{area.id}_equity_report.md").write_text("\n".join(eq_lines), encoding="utf-8")

    dq_lines = [
        f"# Phase 5 Data Quality & Uncertainty Report: {area.name} (`{area.id}`)",
        "",
        f"- **Population Source**: WorldPop 2020 Constrained UN-Adjusted (~100 m, modeled residential estimates, CC BY 4.0)",
        f"- **Valid Cells / Partial Boundary Cells**: {pv['valid_cells_inside_boundary']} / {pv['partial_boundary_cells']}",
        f"- **No-Data Cells in Crop**: {pv['nodata_cells_in_crop']} ({pv['nodata_pct_of_crop']}%)",
        f"- **Unassigned Population**: {pa['unassigned_population']:,.2f} ({pa['unassigned_pct']}%)",
        f"- **POI Category Coverage**: {dq['poi_category_coverage']} | **Snapped POIs**: {dq['snapped_pois_pct']}%",
        f"- **Sidewalk Observed**: {dq['sidewalk_observed_pct']}% | **Surface Observed**: {dq['surface_observed_pct']}%",
        "",
        "## Warnings",
    ]
    for w in dq.get("warnings", []):
        dq_lines.append(f"- {w}")
    dq_lines.append("")
    (rep_dir / f"{area.id}_data_quality_report.md").write_text("\n".join(dq_lines), encoding="utf-8")


def generate_phase5_cross_area_reports(
    summaries: list[dict[str, Any]],
    root: Path | None = None,
) -> None:
    """Write cross-area population validation and final equity comparison reports."""
    base = root or get_project_root()
    rep_dir = base / "data" / "reports" / "phase5"
    rep_dir.mkdir(parents=True, exist_ok=True)

    # Population validation report
    pv_lines = [
        "# Phase 5 Population Validation Report",
        "",
        "| Study Area | Valid Cells | Partial Cells | No-Data (%) | Negative Values | Area-Weighted Pop | Allocated Pop | Unassigned (%) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in summaries:
        pv, pa = s["population_validation"], s["population_allocation"]
        pv_lines.append(
            f"| {s['name']} | {pv['valid_cells_inside_boundary']:,} | {pv['partial_boundary_cells']:,} | "
            f"{pv['nodata_pct_of_crop']}% | {pv['negative_values_found']} | "
            f"{pa['total_boundary_population']:,.0f} | {pa['allocated_to_valid_origins']:,.0f} | {pa['unassigned_pct']}% |"
        )
    pv_lines.append("")
    (rep_dir / "population_validation_report.md").write_text("\n".join(pv_lines), encoding="utf-8")

    # Cross-area final equity report
    eq_lines = [
        "# Phase 5 Final Spatial Equity Comparison Report",
        "",
        "> **Methodological Caveats**: Results reflect 2020 modeled WorldPop counts linked to OSM facilities. Obour City (`EG1413`) reflects only the administrative Qism with 19 mapped POIs; low mapped accessibility does not prove real-world absence. Comparisons are descriptive, not causal.",
        "",
        "| Study Area | Allocated Pop | PW Walkability (vs Unweighted) | PW 15m POIs | 15m >=1 POI (%) | Gini (Acc) | Zero-Access Pop (%) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in summaries:
        em = s["equity_metrics"]
        ws = em["walkability_score_comparison"]
        cov15 = em["population_coverage"]["15m"]
        eq_lines.append(
            f"| {s['name']} | {em['valid_allocated_population']:,.0f} | "
            f"{ws['population_weighted_mean']} ({ws['unweighted_origin_mean']}) | "
            f"{em['population_weighted_reachable_pois']['15m']} | {cov15['pct_with_ge_1_poi']}% | "
            f"{em['inequality']['gini_accessibility_score']} | "
            f"{em['underserved_scenarios']['zero_access_15m']['pct_of_valid_population']}% |"
        )
    eq_lines.append("")
    (rep_dir / "phase5_final_report.md").write_text("\n".join(eq_lines), encoding="utf-8")

    meth_src = base / "docs" / "phase5_methodology.md"
    if meth_src.exists():
        shutil.copyfile(meth_src, rep_dir / "phase5_methodology.md")
