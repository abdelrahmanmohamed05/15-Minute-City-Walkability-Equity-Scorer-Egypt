"""Exploratory Data Analysis (EDA) and cross-area comparison reporting."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import geopandas as gpd
import matplotlib
import matplotlib.pyplot as plt
import osmnx as ox
import pandas as pd

from geospatial.config.loader import StudyAreaConfig, get_project_root
from geospatial.preprocessing.validation import (
    compute_physical_road_metrics,
    compute_tag_completeness,
)

matplotlib.use("Agg")
logger = logging.getLogger(__name__)

CATEGORY_COLORS = {
    "healthcare": "#d62728",
    "education": "#1f77b4",
    "grocery": "#ff7f0e",
    "parks_recreation": "#2ca02c",
    "public_transport": "#9467bd",
}


def _primary_highway(val: Any) -> str:
    """Normalize pipe-delimited or missing highway tag to primary string."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "unknown"
    s = str(val).strip()
    if not s:
        return "unknown"
    return s.split("|")[0].strip()


def _load_area_datasets(
    area: StudyAreaConfig, root: Path
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, gpd.GeoDataFrame, gpd.GeoDataFrame, Any, dict[str, Any]]:
    """Load processed boundary, road nodes/edges, GraphML, POIs, and validation report."""
    boundary = gpd.read_file(area.resolve_path(area.boundary_file_processed, root))
    roads_gpkg = root / "data" / "processed" / "roads" / f"{area.id}_roads.gpkg"
    nodes = gpd.read_file(roads_gpkg, layer="nodes")
    edges = gpd.read_file(roads_gpkg, layer="edges")
    graph = ox.load_graphml(root / "data" / "processed" / "roads" / f"{area.id}_walk.graphml")
    pois = gpd.read_file(root / "data" / "processed" / "pois" / f"{area.id}_pois.gpkg")

    val_path = root / "data" / "reports" / "validation" / f"{area.id}_validation.json"
    validation = json.loads(val_path.read_text(encoding="utf-8")) if val_path.exists() else {}
    return boundary, nodes, edges, pois, graph, validation


def generate_area_eda(
    area: StudyAreaConfig,
    root: Path | None = None,
) -> dict[str, Any]:
    """Generate statistics, maps, charts, and Markdown EDA report for one study area."""
    base = root or get_project_root()
    boundary, nodes, edges, pois, graph, validation = _load_area_datasets(area, base)

    b_metric = boundary.to_crs(area.crs.metric)
    edges_metric = edges.to_crs(area.crs.metric)
    pois_metric = pois.to_crs(area.crs.metric)

    area_sqkm = float(b_metric.geometry.area.sum() / 1e6)
    phys_metrics = compute_physical_road_metrics(graph, area_sqkm, area.crs.metric)

    # Compute road type breakdown on undirected physical segments
    undir_edges = ox.graph_to_gdfs(ox.convert.to_undirected(graph), nodes=False, edges=True).to_crs(area.crs.metric)
    undir_edges["length_m_phys"] = undir_edges.geometry.length
    undir_edges["highway_primary"] = undir_edges.get("highway", pd.Series("unknown", index=undir_edges.index)).apply(_primary_highway)
    road_type_counts = undir_edges["highway_primary"].value_counts().to_dict()
    road_type_km = (
        undir_edges.groupby("highway_primary")["length_m_phys"]
        .sum()
        .div(1000.0)
        .round(3)
        .sort_values(ascending=False)
        .to_dict()
    )

    # Full OSM tag coverage (distinguishing missing from explicit negative values)
    tag_comp = compute_tag_completeness(edges_metric, pois_metric, nodes_gdf=nodes)
    sidewalk_stats = tag_comp["roads"]
    node_tag_stats = tag_comp["nodes"]

    # POI stats
    poi_total = len(pois_metric)
    poi_by_cat = pois_metric["category"].value_counts().to_dict() if not pois_metric.empty else {}
    poi_by_subcat = pois_metric["subcategory"].value_counts().to_dict() if not pois_metric.empty else {}
    poi_density_per_sqkm = poi_total / area_sqkm if area_sqkm > 0 else 0.0

    unnamed_pois = 0
    if not pois_metric.empty and "name" in pois_metric.columns:
        unnamed_pois = int((pois_metric["name"].isna() | (pois_metric["name"].astype(str).str.strip() == "")).sum())

    conn_stats = validation.get("road_network_checks", {}).get("connectivity", {})
    poi_val = validation.get("poi_checks", {})

    # Figures directory
    fig_dir = base / "data" / "reports" / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    # 1. Boundary & Pedestrian Road Network Map
    fig, ax = plt.subplots(figsize=(9, 8))
    b_metric.boundary.plot(ax=ax, color="#111111", linewidth=1.8, label="Admin Boundary")
    b_metric.plot(ax=ax, color="#f4f6f8", alpha=0.5)
    edges_metric.plot(ax=ax, color="#3b5b92", linewidth=0.55, alpha=0.8, label="Pedestrian Network")
    ax.set_title(f"{area.name} — Boundary & Pedestrian Road Network\n(CRS: {area.crs.metric} | Area: {area_sqkm:.2f} km²)", fontsize=12)
    ax.set_xlabel("Easting (m)")
    ax.set_ylabel("Northing (m)")
    ax.legend(loc="upper right")
    ax.grid(True, linestyle="--", alpha=0.3)
    plt.tight_layout()
    net_map_path = fig_dir / f"{area.id}_network_map.png"
    fig.savefig(net_map_path, dpi=180)
    plt.close(fig)

    # 2. POI Distribution Map (all categories)
    fig, ax = plt.subplots(figsize=(9, 8))
    b_metric.boundary.plot(ax=ax, color="#111111", linewidth=1.6)
    edges_metric.plot(ax=ax, color="#cbd5e1", linewidth=0.4, alpha=0.7)
    for cat, color in CATEGORY_COLORS.items():
        sub = pois_metric[pois_metric["category"] == cat] if not pois_metric.empty else pois_metric
        if not sub.empty:
            sub.plot(ax=ax, color=color, markersize=14, alpha=0.85, label=f"{cat} ({len(sub)})")
    ax.set_title(f"{area.name} — Essential Services & POIs (n={poi_total})", fontsize=12)
    ax.set_xlabel("Easting (m)")
    ax.set_ylabel("Northing (m)")
    ax.legend(loc="upper right", fontsize=8, frameon=True)
    ax.grid(True, linestyle="--", alpha=0.3)
    plt.tight_layout()
    poi_map_path = fig_dir / f"{area.id}_poi_map.png"
    fig.savefig(poi_map_path, dpi=180)
    plt.close(fig)

    # 3. Category-based small-multiples map
    cats = list(CATEGORY_COLORS.keys())
    fig, axes = plt.subplots(2, 3, figsize=(14, 9))
    axes_flat = axes.flatten()
    for idx, cat in enumerate(cats):
        ax = axes_flat[idx]
        b_metric.boundary.plot(ax=ax, color="#222222", linewidth=1.2)
        edges_metric.plot(ax=ax, color="#e2e8f0", linewidth=0.3)
        sub = pois_metric[pois_metric["category"] == cat] if not pois_metric.empty else pois_metric
        if not sub.empty:
            sub.plot(ax=ax, color=CATEGORY_COLORS[cat], markersize=12, alpha=0.85)
        ax.set_title(f"{cat} (n={len(sub)})", fontsize=10)
        ax.set_xticks([])
        ax.set_yticks([])
    axes_flat[-1].axis("off")
    fig.suptitle(f"{area.name} — Facilities by Category", fontsize=13)
    plt.tight_layout()
    cat_map_path = fig_dir / f"{area.id}_poi_categories_map.png"
    fig.savefig(cat_map_path, dpi=180)
    plt.close(fig)

    # 4. Summary charts (Road types + POI categories)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    top_roads = pd.Series(road_type_km).head(8)
    if not top_roads.empty:
        top_roads.sort_values().plot(kind="barh", ax=ax1, color="#3b5b92")
    ax1.set_title("Top Road Types by Length (km)")
    ax1.set_xlabel("Length (km)")

    cat_series = pd.Series(poi_by_cat).reindex(cats, fill_value=0)
    cat_series.plot(kind="bar", ax=ax2, color=[CATEGORY_COLORS[c] for c in cat_series.index])
    ax2.set_title("POI Counts by Category")
    ax2.set_ylabel("Count")
    ax2.tick_params(axis="x", rotation=25)

    fig.suptitle(f"{area.name} — Network & POI Summary", fontsize=13)
    plt.tight_layout()
    chart_path = fig_dir / f"{area.id}_summary_charts.png"
    fig.savefig(chart_path, dpi=180)
    plt.close(fig)

    stats = {
        "study_area_id": area.id,
        "name": area.name,
        "arabic_name": area.arabic_name,
        "governorate": area.governorate,
        "area_sqkm": round(area_sqkm, 4),
        "roads": {
            "physical_segment_count": phys_metrics["physical_segment_count"],
            "physical_length_km": phys_metrics["physical_length_km"],
            "physical_density_km_per_sqkm": phys_metrics["physical_density_km_per_sqkm"],
            "directed_edge_count": phys_metrics["directed_edge_count"],
            "directed_length_km": phys_metrics["directed_length_km"],
            "directed_density_km_per_sqkm": phys_metrics["directed_density_km_per_sqkm"],
            "reciprocal_edges_collapsed": phys_metrics["reciprocal_edges_collapsed"],
            "nodes": len(nodes),
            "connectivity": conn_stats,
            "road_type_segment_counts": road_type_counts,
            "road_type_physical_length_km": road_type_km,
            "sidewalk_and_pedestrian_tags": sidewalk_stats,
            "node_crossing_tags": node_tag_stats,
        },
        "pois": {
            "total_facilities": poi_total,
            "density_per_sqkm": round(poi_density_per_sqkm, 3),
            "counts_by_category": poi_by_cat,
            "counts_by_subcategory": poi_by_subcat,
            "unnamed_pois_count": unnamed_pois,
            "unnamed_pois_pct": round(100.0 * unnamed_pois / poi_total, 2) if poi_total > 0 else 0.0,
            "duplicate_osm_id_removed": poi_val.get("duplicate_osm_id_removed", 0),
            "confirmed_same_name_duplicates_removed": poi_val.get("confirmed_same_name_duplicates_removed", 0),
            "duplicate_candidates_flagged": poi_val.get("duplicate_candidates_flagged", 0),
        },
        "figures": {
            "network_map": str(net_map_path.relative_to(base)).replace("\\", "/"),
            "poi_map": str(poi_map_path.relative_to(base)).replace("\\", "/"),
            "poi_categories_map": str(cat_map_path.relative_to(base)).replace("\\", "/"),
            "summary_charts": str(chart_path.relative_to(base)).replace("\\", "/"),
        },
    }

    # Save JSON + Markdown EDA report
    reports_dir = base / "data" / "reports"
    eda_dir = reports_dir / "eda"
    eda_dir.mkdir(parents=True, exist_ok=True)
    stats_path = eda_dir / f"{area.id}_eda_stats.json"
    with stats_path.open("w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2, ensure_ascii=False)

    md_lines = [
        f"# Exploratory Data Analysis: {area.name} (`{area.id}`)",
        "",
        f"- **Arabic Name**: {area.arabic_name}",
        f"- **Governorate**: {area.governorate}",
        f"- **Admin Definition**: {area.admin_definition}",
        f"- **Verified Area**: {area_sqkm:.2f} km² (measured in `{area.crs.metric}`)",
        "",
        "## 1. Pedestrian Road Network Statistics",
        f"- **Unique Physical Road Length**: {phys_metrics['physical_length_km']:.2f} km ({phys_metrics['physical_segment_count']:,} undirected physical segments)",
        f"- **Physical Road Density**: {phys_metrics['physical_density_km_per_sqkm']:.2f} km/km² (denominator: total verified administrative area)",
        f"- **Directed Graph (Diagnostic / Routing)**: {len(nodes):,} nodes | {phys_metrics['directed_edge_count']:,} directed edges | {phys_metrics['directed_length_km']:.2f} km directed length ({phys_metrics['reciprocal_edges_collapsed']:,} reciprocal edges collapsed for physical length)",
        f"- **Connected Components**: {conn_stats.get('weakly_connected_components', 'N/A')} "
        f"(largest component: {conn_stats.get('largest_component_node_pct', 'N/A')}% of nodes)",
        f"- **Isolated Nodes**: {conn_stats.get('isolated_nodes', 'N/A')} | **Dead-End Nodes**: {conn_stats.get('dead_end_nodes', 'N/A')}",
        "",
        "### Sidewalk & Pedestrian Tag Coverage (Missing != Negative)",
        f"- `sidewalk*` present: {sidewalk_stats.get('road_sidewalk_any_pct', 0.0)}% (explicit `no`: {sidewalk_stats.get('road_sidewalk_explicit_no_pct', 0.0)}%, missing: {sidewalk_stats.get('road_sidewalk_missing_pct', 100.0)}%)",
        f"- `surface` present: {sidewalk_stats.get('road_surface_pct', 0.0)}% | `smoothness`: {sidewalk_stats.get('road_smoothness_pct', 0.0)}%",
        f"- `lit` (lighting) present: {sidewalk_stats.get('road_lit_pct', 0.0)}% (explicit `no`: {sidewalk_stats.get('road_lit_explicit_no_pct', 0.0)}%)",
        f"- `access` present: {sidewalk_stats.get('road_access_pct', 0.0)}% (explicit `no`/`private`: {sidewalk_stats.get('road_access_explicit_no_pct', 0.0)}%)",
        f"- `foot` present: {sidewalk_stats.get('road_foot_pct', 0.0)}% | `footway`: {sidewalk_stats.get('road_footway_pct', 0.0)}%",
        f"- `crossing` on edges: {sidewalk_stats.get('road_crossing_pct', 0.0)}% | `crossing` on nodes: {node_tag_stats.get('node_crossing_count', 0):,} ({node_tag_stats.get('node_crossing_pct', 0.0)}%)",
        "",
        "### Top Road Types (by physical length)",
    ]
    for rtype, km in list(road_type_km.items())[:10]:
        md_lines.append(f"- `{rtype}`: {km:.2f} km ({road_type_counts.get(rtype, 0):,} segments)")

    md_lines.extend(
        [
            "",
            "## 2. POI Statistics",
            f"- **Total Retained Facilities**: {poi_total:,}",
            f"- **Facility Density**: {poi_density_per_sqkm:.2f} POIs/km²",
            f"- **Duplicate OSM IDs Removed**: {poi_val.get('duplicate_osm_id_removed', 0)}",
            f"- **Confirmed Same-Name Duplicates Removed**: {poi_val.get('confirmed_same_name_duplicates_removed', 0)}",
            f"- **Duplicate Candidates Flagged (Preserved)**: {poi_val.get('duplicate_candidates_flagged', 0)}",
            f"- **POIs Missing `name`**: {unnamed_pois:,} ({stats['pois']['unnamed_pois_pct']}%)",
            "",
            "### Counts by Category",
        ]
    )
    for cat in CATEGORY_COLORS:
        cnt = poi_by_cat.get(cat, 0)
        md_lines.append(f"- **{cat}**: {cnt:,} ({cnt / area_sqkm if area_sqkm > 0 else 0.0:.2f} / km²)")

    md_lines.extend(["", "### Counts by Subcategory"])
    for subcat, cnt in sorted(poi_by_subcat.items(), key=lambda x: -x[1]):
        md_lines.append(f"- `{subcat}`: {cnt:,}")

    md_lines.extend(
        [
            "",
            "## 3. Visualizations",
            f"- Network Map: `{stats['figures']['network_map']}`",
            f"- POI Map: `{stats['figures']['poi_map']}`",
            f"- Category Map: `{stats['figures']['poi_categories_map']}`",
            f"- Summary Charts: `{stats['figures']['summary_charts']}`",
            "",
            "> **Note**: OSM data completeness varies across Egyptian districts. Missing facilities or sidewalk tags in OSM do not prove real-world absence.",
            "",
        ]
    )
    md_path = eda_dir / f"{area.id}_eda.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    logger.info("[%s] EDA report written to %s", area.id, md_path)
    return stats


def generate_cross_area_comparison(
    all_stats: list[dict[str, Any]],
    root: Path | None = None,
) -> Path:
    """Generate a comparative report and charts across all pilot study areas."""
    base = root or get_project_root()
    reports_dir = base / "data" / "reports"
    comp_dir = reports_dir / "cross_area"
    comp_dir.mkdir(parents=True, exist_ok=True)
    fig_dir = reports_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for s in all_stats:
        area_km2 = s["area_sqkm"]
        cats = s["pois"]["counts_by_category"]
        sw = s["roads"]["sidewalk_and_pedestrian_tags"]
        row = {
            "study_area_id": s["study_area_id"],
            "name": s["name"],
            "governorate": s["governorate"],
            "area_sqkm": round(area_km2, 2),
            "physical_segment_count": s["roads"]["physical_segment_count"],
            "physical_road_length_km": round(s["roads"]["physical_length_km"], 2),
            "physical_road_density_km_per_sqkm": round(s["roads"]["physical_density_km_per_sqkm"], 2),
            "directed_edge_count": s["roads"]["directed_edge_count"],
            "directed_length_km_diagnostic": round(s["roads"]["directed_length_km"], 2),
            "nodes": s["roads"]["nodes"],
            "total_pois_raw": s["pois"]["total_facilities"],
            "poi_density_per_sqkm": round(s["pois"]["density_per_sqkm"], 2),
            "sidewalk_tag_pct": sw.get("road_sidewalk_any_pct", 0.0),
            "surface_tag_pct": sw.get("road_surface_pct", 0.0),
            "lit_tag_pct": sw.get("road_lit_pct", 0.0),
            "foot_tag_pct": sw.get("road_foot_pct", 0.0),
            "access_tag_pct": sw.get("road_access_pct", 0.0),
            "poi_missing_name_pct": s["pois"]["unnamed_pois_pct"],
        }
        for cat in CATEGORY_COLORS:
            cnt = cats.get(cat, 0)
            row[f"{cat}_raw"] = cnt
            row[f"{cat}_per_sqkm"] = round(cnt / area_km2, 2) if area_km2 > 0 else 0.0
        rows.append(row)

    comp_df = pd.DataFrame(rows)
    csv_path = comp_dir / "cross_area_comparison.csv"
    comp_df.to_csv(csv_path, index=False)

    # Comparison charts: Physical Network Density vs POI Density & Category densities
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    comp_df.plot(x="name", y="physical_road_density_km_per_sqkm", kind="bar", ax=ax1, color="#3b5b92", legend=False)
    ax1.set_title("Physical Pedestrian Road Density (km / km²)")
    ax1.set_ylabel("km per km² of admin area")
    ax1.set_xlabel("")
    ax1.tick_params(axis="x", rotation=15)

    cat_density_cols = [f"{c}_per_sqkm" for c in CATEGORY_COLORS]
    comp_df.set_index("name")[cat_density_cols].plot(
        kind="bar",
        ax=ax2,
        color=[CATEGORY_COLORS[c] for c in CATEGORY_COLORS],
    )
    ax2.set_title("Normalized POI Density by Category (POIs / km²)")
    ax2.set_ylabel("POIs per km² of admin area")
    ax2.set_xlabel("")
    ax2.tick_params(axis="x", rotation=15)
    ax2.legend([c for c in CATEGORY_COLORS], fontsize=8)

    plt.suptitle("Cross-Area Preliminary Comparison (Normalized by Administrative Area)", fontsize=13)
    plt.tight_layout()
    comp_fig_path = fig_dir / "cross_area_comparison.png"
    fig.savefig(comp_fig_path, dpi=180)
    plt.close(fig)

    # Build Markdown comparison table
    md_lines = [
        "# Cross-Area Preliminary Comparison Report",
        "",
        "## Methodological Guardrails",
        "- **Denominator for all density metrics**: Total verified administrative area in km² (`EPSG:32636`).",
        "- **Raw counts vs. normalized indicators**: Raw POI counts reflect district size and OSM mapping completeness; they do **not** directly measure service quality or accessibility.",
        "- **Scope**: This report covers Phase 2 data exploration only. No 15-minute accessibility, isochrone, or walkability scores are computed here.",
        "",
        "## 1. Summary Metrics",
        "",
        "| Study Area | Area (km²) | Physical Length (km) | Physical Density (km/km²) | Directed Length (km, diag.) | Total POIs | POI Density (/km²) | Sidewalk (%) | Surface (%) | Lit (%) | Missing POI Name (%) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for _, r in comp_df.iterrows():
        md_lines.append(
            f"| {r['name']} | {r['area_sqkm']:.2f} | {r['physical_road_length_km']:.2f} | "
            f"{r['physical_road_density_km_per_sqkm']:.2f} | {r['directed_length_km_diagnostic']:.2f} | "
            f"{r['total_pois_raw']:,} | {r['poi_density_per_sqkm']:.2f} | "
            f"{r['sidewalk_tag_pct']:.1f}% | {r['surface_tag_pct']:.1f}% | {r['lit_tag_pct']:.1f}% | "
            f"{r['poi_missing_name_pct']:.1f}% |"
        )

    md_lines.extend(
        [
            "",
            "## 2. POI Counts by Category (Raw vs. Density per km²)",
            "",
            "| Study Area | Healthcare (raw / per km²) | Education (raw / per km²) | Grocery (raw / per km²) | Parks & Rec (raw / per km²) | Public Transport (raw / per km²) |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for _, r in comp_df.iterrows():
        md_lines.append(
            f"| {r['name']} | "
            f"{r['healthcare_raw']} ({r['healthcare_per_sqkm']:.2f}) | "
            f"{r['education_raw']} ({r['education_per_sqkm']:.2f}) | "
            f"{r['grocery_raw']} ({r['grocery_per_sqkm']:.2f}) | "
            f"{r['parks_recreation_raw']} ({r['parks_recreation_per_sqkm']:.2f}) | "
            f"{r['public_transport_raw']} ({r['public_transport_per_sqkm']:.2f}) |"
        )

    md_lines.extend(
        [
            "",
            "## 3. Visualizations",
            f"- Comparison Chart: `data/reports/figures/cross_area_comparison.png`",
            f"- CSV Table: `data/reports/cross_area/cross_area_comparison.csv`",
            "",
        ]
    )
    md_path = comp_dir / "cross_area_comparison.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    logger.info("Cross-area comparison written to %s", md_path)
    return md_path
