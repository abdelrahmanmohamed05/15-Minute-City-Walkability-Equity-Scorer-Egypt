"""End-to-end Phase 4 Walkability Scoring pipeline and reporting."""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import Any

import geopandas as gpd
import osmnx as ox
import pandas as pd

from geospatial.config.loader import StudyAreaConfig, WalkabilityConfig, get_project_root
from geospatial.scoring.composite import compute_composite_scores
from geospatial.scoring.data_quality import build_area_data_quality
from geospatial.scoring.dimensions import (
    compute_accessibility_dimension,
    compute_local_network_dimensions,
    compute_service_diversity_dimension,
)
from geospatial.scoring.infrastructure_diagnostic import compute_infrastructure_diagnostic
from geospatial.scoring.sensitivity import run_sensitivity_analysis

logger = logging.getLogger(__name__)


def score_study_area(
    area: StudyAreaConfig,
    walk_cfg: WalkabilityConfig,
    root: Path | None = None,
) -> dict[str, Any]:
    """Compute Phase 4 walkability scores, data quality, sensitivity, and reports for one area."""
    base = root or get_project_root()

    # Validate required Phase 3 inputs (read-only)
    acc_path = base / "data" / "processed" / "accessibility" / f"{area.id}_accessibility.gpkg"
    graph_path = base / "data" / "processed" / "pedestrian_networks" / f"{area.id}_pedestrian.graphml"
    snap_rep_path = base / "data" / "reports" / "accessibility" / f"{area.id}_snapping_report.json"
    acc_sum_path = base / "data" / "processed" / "accessibility" / f"{area.id}_accessibility_summary.json"
    iso_sum_path = base / "data" / "processed" / "isochrones" / f"{area.id}_isochrone_summary.json"

    for p in (acc_path, graph_path, snap_rep_path, acc_sum_path, iso_sum_path):
        if not p.exists():
            raise FileNotFoundError(f"Required Phase 3 input missing for {area.id}: {p}")

    acc_gdf = gpd.read_file(acc_path).to_crs(area.crs.storage)
    ped_graph = ox.load_graphml(
        graph_path,
        edge_dtypes={"travel_time_min": float, "length_m": float},
    )
    snap_summary = json.loads(snap_rep_path.read_text(encoding="utf-8"))
    acc_summary = json.loads(acc_sum_path.read_text(encoding="utf-8"))
    iso_summary = json.loads(iso_sum_path.read_text(encoding="utf-8"))

    # 1. Dimension scores
    acc_dim = compute_accessibility_dimension(acc_gdf, walk_cfg.accessibility)
    div_dim = compute_service_diversity_dimension(acc_gdf, walk_cfg.service_diversity)
    net_dims = compute_local_network_dimensions(
        origins_gdf=acc_gdf,
        ped_graph=ped_graph,
        conn_cfg=walk_cfg.connectivity,
        dens_cfg=walk_cfg.network_density,
        metric_crs=area.crs.metric,
        storage_crs=area.crs.storage,
    )
    infra_diag = compute_infrastructure_diagnostic(
        ped_graph,
        min_coverage_threshold_pct=float(
            walk_cfg.pedestrian_infrastructure_diagnostic.get("min_coverage_threshold_pct", 50.0)
        ),
    )

    dim_df = pd.concat([acc_dim, net_dims, div_dim], axis=1)
    comp_df = compute_composite_scores(dim_df, walk_cfg)

    # 2. Data quality & confidence
    dq = build_area_data_quality(
        area_id=area.id,
        scores_df=comp_df,
        snap_summary=snap_summary,
        acc_summary=acc_summary,
        iso_summary=iso_summary,
        infra_diag=infra_diag,
    )

    # 3. Assemble frontend-ready spatial dataset
    scores_gdf = gpd.GeoDataFrame(
        pd.concat(
            [
                acc_gdf[["origin_id", "orig_lon", "orig_lat", "snapped_node_id", "origin_status"]].assign(
                    study_area_id=area.id,
                    data_confidence=dq["confidence_level"],
                ),
                dim_df[[
                    "accessibility_score",
                    "connectivity_score",
                    "service_diversity_score",
                    "network_density_score",
                ]],
                comp_df,
            ],
            axis=1,
        ),
        geometry=acc_gdf.geometry,
        crs=area.crs.storage,
    )

    # 4. Sensitivity analysis
    sens_df = run_sensitivity_analysis(dim_df, walk_cfg)

    # 5. Save Phase 4 processed outputs
    out_dir = base / "data" / "processed" / "walkability"
    out_dir.mkdir(parents=True, exist_ok=True)
    scores_gdf.to_file(out_dir / f"{area.id}_walkability_scores.gpkg", driver="GPKG")
    scores_gdf.drop(columns=["geometry"]).to_csv(out_dir / f"{area.id}_walkability_scores.csv", index=False)

    dim_out = pd.concat([acc_gdf[["origin_id", "origin_status"]], dim_df[[
        "accessibility_score", "connectivity_score", "service_diversity_score", "network_density_score"
    ]]], axis=1)
    dim_out.to_csv(out_dir / f"{area.id}_dimension_scores.csv", index=False)

    ind_out = pd.concat([acc_gdf[["origin_id", "origin_status"]], dim_df], axis=1)
    ind_out.to_csv(out_dir / f"{area.id}_indicator_values.csv", index=False)

    (out_dir / f"{area.id}_data_quality.json").write_text(
        json.dumps(dq, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    sens_df.to_csv(out_dir / f"{area.id}_sensitivity_analysis.csv", index=False)

    # 6. Build area summary
    valid_scores = scores_gdf.loc[scores_gdf["score_completeness"] == "complete", "walkability_score"]
    class_dist = scores_gdf["walkability_class"].value_counts().to_dict()
    dim_avgs = {
        "accessibility": round(float(scores_gdf["accessibility_score"].dropna().mean()), 2),
        "connectivity": round(float(scores_gdf["connectivity_score"].dropna().mean()), 2),
        "service_diversity": round(float(scores_gdf["service_diversity_score"].dropna().mean()), 2),
        "network_density": round(float(scores_gdf["network_density_score"].dropna().mean()), 2),
    }

    summary = {
        "study_area_id": area.id,
        "name": area.name,
        "governorate": area.governorate,
        "total_origins": int(len(scores_gdf)),
        "complete_score_origins": int(len(valid_scores)),
        "incomplete_score_origins": int(len(scores_gdf) - len(valid_scores)),
        "score_completeness_pct": dq["score_completeness_pct"],
        "mean_walkability_score": round(float(valid_scores.mean()), 2) if not valid_scores.empty else None,
        "median_walkability_score": round(float(valid_scores.median()), 2) if not valid_scores.empty else None,
        "std_walkability_score": round(float(valid_scores.std()), 2) if not valid_scores.empty else None,
        "min_walkability_score": round(float(valid_scores.min()), 2) if not valid_scores.empty else None,
        "max_walkability_score": round(float(valid_scores.max()), 2) if not valid_scores.empty else None,
        "classification_distribution": class_dist,
        "dimension_averages": dim_avgs,
        "infrastructure_diagnostic": infra_diag,
        "data_quality": dq,
        "sensitivity_scenarios": sens_df.to_dict(orient="records"),
    }
    (out_dir / f"{area.id}_walkability_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # 7. Write Phase 4 reports
    rep_dir = base / "data" / "reports" / "walkability"
    rep_dir.mkdir(parents=True, exist_ok=True)
    (rep_dir / f"{area.id}_walkability_report.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    md_lines = [
        f"# Phase 4 Walkability Report: {area.name} (`{area.id}`)",
        "",
        f"- **Governorate**: {area.governorate}",
        f"- **Data Confidence**: {dq['confidence_level']}",
        f"- **Complete Origins**: {summary['complete_score_origins']:,} / {summary['total_origins']:,} ({summary['score_completeness_pct']}%)",
        "",
        "## 1. Composite Walkability Summary (Unweighted Origin Grid)",
        f"- **Mean Score**: {summary['mean_walkability_score']}",
        f"- **Median Score**: {summary['median_walkability_score']}",
        f"- **Std / Min / Max**: {summary['std_walkability_score']} / {summary['min_walkability_score']} / {summary['max_walkability_score']}",
        "",
        "> **Note**: These are unweighted 250 m spatial origin-grid summaries, **not** population-weighted city scores or equity measures.",
        "",
        "### Score Classification Distribution",
    ]
    for cls_name, cnt in class_dist.items():
        md_lines.append(f"- **{cls_name}**: {cnt:,}")

    md_lines.extend(["", "## 2. Dimension Averages (0–100)"])
    for d_name, d_avg in dim_avgs.items():
        md_lines.append(f"- **{d_name}**: {d_avg}")

    md_lines.extend(
        [
            "",
            "## 3. Pedestrian Infrastructure Diagnostic (Excluded from Composite)",
            f"- **Sidewalk Observed**: {infra_diag['sidewalk_observed_pct']}% (explicit `no`: {infra_diag['sidewalk_explicit_no_pct']}%, missing: {infra_diag['sidewalk_missing_pct']}%)",
            f"- **Surface Observed**: {infra_diag['surface_observed_pct']}%",
            f"- **Lighting (`lit`) Observed**: {infra_diag['lit_observed_pct']}%",
            f"- **Reason Excluded**: {infra_diag['exclusion_reason']}",
            "",
            "## 4. Data Quality Warnings",
        ]
    )
    for w in dq["warnings"]:
        md_lines.append(f"- {w}")
    md_lines.append("")
    (rep_dir / f"{area.id}_walkability_report.md").write_text("\n".join(md_lines), encoding="utf-8")

    # Sensitivity Markdown report
    sens_lines = [
        f"# Phase 4 Sensitivity Analysis: {area.name} (`{area.id}`)",
        "",
        "| Scenario | Weights (A/C/D/N) | Mean Score | Median Score | Mean Abs Delta | Spearman rho | p-value |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for _, r in sens_df.iterrows():
        w_str = f"{r['w_accessibility']:.2f}/{r['w_connectivity']:.2f}/{r['w_service_diversity']:.2f}/{r['w_network_density']:.2f}"
        sens_lines.append(
            f"| {r['scenario']} | {w_str} | {r['mean_score']} | {r['median_score']} | "
            f"{r['mean_abs_delta_vs_baseline']} | {r['spearman_rho_vs_baseline']} | {r['spearman_p_value']} |"
        )
    sens_lines.append("")
    (rep_dir / f"{area.id}_sensitivity_report.md").write_text("\n".join(sens_lines), encoding="utf-8")

    # Sync methodology doc to reports/walkability/
    meth_src = base / "docs" / "methodology" / "walkability_scoring.md"
    if meth_src.exists():
        shutil.copyfile(meth_src, rep_dir / "methodology.md")

    logger.info(
        "[%s] Phase 4 complete: mean=%.2f, median=%.2f (%d/%d complete origins)",
        area.id,
        summary["mean_walkability_score"] or 0.0,
        summary["median_walkability_score"] or 0.0,
        summary["complete_score_origins"],
        summary["total_origins"],
    )
    return summary


def generate_cross_area_walkability_summary(
    summaries: list[dict[str, Any]],
    root: Path | None = None,
) -> Path:
    """Write cross-area Phase 4 summary CSV and Markdown report."""
    base = root or get_project_root()
    rep_dir = base / "data" / "reports" / "walkability"
    rep_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for s in summaries:
        da = s["dimension_averages"]
        dq = s["data_quality"]
        rows.append(
            {
                "study_area_id": s["study_area_id"],
                "name": s["name"],
                "complete_origins": s["complete_score_origins"],
                "total_origins": s["total_origins"],
                "score_completeness_pct": s["score_completeness_pct"],
                "mean_walkability_score": s["mean_walkability_score"],
                "median_walkability_score": s["median_walkability_score"],
                "std_walkability_score": s["std_walkability_score"],
                "accessibility_avg": da["accessibility"],
                "connectivity_avg": da["connectivity"],
                "service_diversity_avg": da["service_diversity"],
                "network_density_avg": da["network_density"],
                "confidence_level": dq["confidence_level"],
            }
        )
    df = pd.DataFrame(rows).sort_values("mean_walkability_score", ascending=False)
    df.to_csv(rep_dir / "cross_area_walkability_summary.csv", index=False)

    md_lines = [
        "# Phase 4 Cross-Area Walkability Summary",
        "",
        "> **Methodological Note**: Scores are unweighted 250 m spatial origin-grid summaries (not population-weighted). Direct cross-area comparisons must account for OSM POI mapping completeness.",
        "",
        "| Study Area | Complete / Total Origins | Mean Score | Median Score | Accessibility | Connectivity | Diversity | Net. Density | Confidence |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for _, r in df.iterrows():
        md_lines.append(
            f"| {r['name']} | {r['complete_origins']:,} / {r['total_origins']:,} | "
            f"{r['mean_walkability_score']} | {r['median_walkability_score']} | "
            f"{r['accessibility_avg']} | {r['connectivity_avg']} | "
            f"{r['service_diversity_avg']} | {r['network_density_avg']} | {r['confidence_level']} |"
        )
    md_lines.append("")
    out_md = rep_dir / "cross_area_walkability_summary.md"
    out_md.write_text("\n".join(md_lines), encoding="utf-8")
    return out_md
