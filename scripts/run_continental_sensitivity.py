"""Build the non-served Obour Continental sensitivity variant.

Official result = POI centroid inside the verified polygon (Continental School
way/1593680961 is excluded). This script re-runs the accessibility/equity chain with
that single edge-straddling school re-included and writes everything to
``data/processed/sensitivity/obour_city_continental/``, which no API endpoint reads.
No served artifact is modified.

Run with the geospatial environment::

    python scripts/run_continental_sensitivity.py

Reported in ``data/reports/quality/obour_city_continental_sensitivity.md``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import geopandas as gpd
import osmnx as ox
import pandas as pd

from geospatial.accessibility.accessibility_metrics import compute_accessibility_metrics
from geospatial.accessibility.poi_snapping import snap_pois_to_network
from geospatial.config.loader import (
    get_project_root,
    load_accessibility_config,
    load_osm_tags,
    load_study_areas,
    load_walkability_config,
)
from geospatial.data_collection.osm_collector import classify_poi_row
from geospatial.equity.inequality import weighted_gini, weighted_mean
from geospatial.scoring.dimensions import compute_accessibility_dimension

ROOT = get_project_root()
AREA_ID = "obour_city"
CONTINENTAL_OSMID = "1593680961"
OUT_DIR = ROOT / "data" / "processed" / "sensitivity" / f"{AREA_ID}_continental"
THRESHOLDS = (5, 10, 15)


def _load_inputs():
    areas = load_study_areas()[1]
    area = areas[AREA_ID]
    acc_cfg = load_accessibility_config()
    tag_cfg = load_osm_tags()
    walk_cfg = load_walkability_config()

    official = gpd.read_file(ROOT / "data" / "processed" / "pois" / f"{AREA_ID}_pois.gpkg")
    raw = gpd.read_file(
        ROOT / "data" / "raw" / "osm" / AREA_ID / "pois" / f"{AREA_ID}_pois_raw.gpkg"
    )
    return area, acc_cfg, tag_cfg, walk_cfg, official, raw


def _continental_row(raw: gpd.GeoDataFrame, official: gpd.GeoDataFrame, area, tag_cfg):
    """Materialize the excluded school exactly as the pipeline would have processed it."""
    match = raw[raw["osmid"].astype(str) == CONTINENTAL_OSMID]
    if len(match) != 1:
        raise RuntimeError(f"Expected exactly 1 raw row for osmid {CONTINENTAL_OSMID}, got {len(match)}")
    row = match.iloc[0].copy()

    category, subcategory = classify_poi_row(row, tag_cfg.poi_categories)
    if category != "education":
        raise RuntimeError(f"Continental classified as {category!r}, expected 'education'")

    footprint = None
    geom_m = gpd.GeoSeries([row.geometry], crs=area.crs.storage).to_crs(area.crs.metric).iloc[0]
    if geom_m.geom_type in {"Polygon", "MultiPolygon"}:
        footprint = round(float(geom_m.area), 2)

    record = {col: None for col in official.columns if col != "geometry"}
    record.update(
        {
            "osm_uid": f"{row['element_type']}/{row['osmid']}",
            "element_type": row["element_type"],
            "osmid": str(row["osmid"]),
            "category": category,
            "subcategory": subcategory,
            "source_geom_type": row.geometry.geom_type,
            "name": row.get("name"),
            "name:ar": row.get("name:ar"),
            "name:en": row.get("name:en"),
            "amenity": row.get("amenity"),
            "healthcare": row.get("healthcare"),
            "shop": row.get("shop"),
            "leisure": row.get("leisure"),
            "highway": row.get("highway"),
            "public_transport": row.get("public_transport"),
            "railway": row.get("railway"),
            "addr:street": row.get("addr:street"),
            "opening_hours": row.get("opening_hours"),
            "footprint_area_sqm": footprint,
            "duplicate_candidate": False,
            "duplicate_candidate_of": None,
            "study_area_id": AREA_ID,
        }
    )
    frame = gpd.GeoDataFrame(
        [record], geometry=[row.geometry], crs=area.crs.storage
    )[official.columns]
    return frame


def _duplicate_check(continental: gpd.GeoDataFrame, official: gpd.GeoDataFrame, area) -> dict:
    """Confirm the re-included school is not a duplicate of an official POI."""
    cont_geom = continental.to_crs(area.crs.metric).geometry.iloc[0]
    off_m = official.to_crs(area.crs.metric)
    distances = off_m.geometry.distance(cont_geom)
    nearest_idx = distances.idxmin()
    same_name = official["name"].fillna("").str.strip().str.lower() == str(
        continental["name"].iloc[0]
    ).strip().lower()
    return {
        "nearest_official_poi_osm_uid": str(official.loc[nearest_idx, "osm_uid"]),
        "nearest_official_poi_name": official.loc[nearest_idx, "name"],
        "nearest_official_poi_distance_m": round(float(distances.min()), 1),
        "distance_above_category_dedup_threshold": bool(distances.min() > 50.0),
        "same_name_as_official_poi": bool(same_name.any()),
    }


def _boundary_record(continental: gpd.GeoDataFrame, area) -> dict:
    boundary_geom = (
        gpd.read_file(ROOT / "data" / "processed" / "boundaries" / f"{AREA_ID}.geojson")
        .to_crs(area.crs.storage)
        .geometry.union_all()
    )
    boundary_m = gpd.GeoSeries([boundary_geom], crs=area.crs.storage).to_crs(area.crs.metric).iloc[0]
    geom_m = continental.to_crs(area.crs.metric).geometry.iloc[0]
    centroid_m = geom_m.centroid
    footprint = float(geom_m.area)
    inside_pct = round(100.0 * float(geom_m.intersection(boundary_m).area) / footprint, 1)
    return {
        "osm_uid": str(continental["osm_uid"].iloc[0]),
        "name": continental["name"].iloc[0],
        "centroid_inside_boundary": bool(centroid_m.within(boundary_m)),
        "centroid_distance_outside_m": round(float(centroid_m.distance(boundary_m)), 1),
        "footprint_area_sqm": round(footprint, 1),
        "footprint_inside_pct": inside_pct,
    }


def _equity_metrics(acc_gdf: gpd.GeoDataFrame, pop_gdf: gpd.GeoDataFrame) -> dict:
    acc = acc_gdf.drop(columns="geometry")
    merged = acc.merge(
        pop_gdf[["origin_id", "allocated_population"]],
        on="origin_id",
        how="left",
        validate="one_to_one",
    )
    valid = merged[merged["origin_status"] == "valid"].copy()
    valid["allocated_population"] = valid["allocated_population"].fillna(0.0)
    total_pop = float(valid["allocated_population"].sum())
    weights = valid["allocated_population"]

    zero_mask = valid["reachable_total_15m"] == 0
    below_mask = valid["reachable_total_15m"] < 3

    education: dict[str, dict] = {}
    for t in THRESHOLDS:
        col = f"reachable_education_{t}m"
        has = valid[col] >= 1
        pop_has = float(valid.loc[has, "allocated_population"].sum())
        education[f"{t}m"] = {
            "pct_origins_with_access": round(100.0 * float(has.mean()), 2),
            "n_origins_with_access": int(has.sum()),
            "mean_reachable_per_origin": round(float(valid[col].mean()), 3),
            "pop_weighted_reachable": round(weighted_mean(valid[col], weights) or 0.0, 3),
            "pct_population_with_access": round(100.0 * pop_has / total_pop, 2) if total_pop else 0.0,
        }

    return {
        "valid_origins": int(len(valid)),
        "valid_allocated_population": round(total_pop, 2),
        "avg_accessibility_score_unweighted": round(
            float(valid["accessibility_score"].mean()), 3
        ),
        "pop_weighted_accessibility_score": round(
            weighted_mean(valid["accessibility_score"], weights) or 0.0, 3
        ),
        "gini_accessibility_score": (
            None
            if weighted_gini(valid["accessibility_score"], weights) is None
            else round(float(weighted_gini(valid["accessibility_score"], weights)), 4)
        ),
        "zero_access_15m": {
            "population": round(float(valid.loc[zero_mask, "allocated_population"].sum()), 2),
            "pct_of_valid_population": (
                round(100.0 * float(valid.loc[zero_mask, "allocated_population"].sum()) / total_pop, 2)
                if total_pop
                else 0.0
            ),
            "origins": int(zero_mask.sum()),
        },
        "below_min_service_target_15m": {
            "population": round(float(valid.loc[below_mask, "allocated_population"].sum()), 2),
            "pct_of_valid_population": (
                round(100.0 * float(valid.loc[below_mask, "allocated_population"].sum()) / total_pop, 2)
                if total_pop
                else 0.0
            ),
            "origins": int(below_mask.sum()),
        },
        "education": education,
        "median_nearest_education_time_min": (
            None
            if valid["nearest_education_time_min"].dropna().empty
            else round(float(valid["nearest_education_time_min"].median()), 2)
        ),
    }


def main() -> int:
    area, acc_cfg, tag_cfg, walk_cfg, official, raw = _load_inputs()
    continental = _continental_row(raw, official, area, tag_cfg)
    dup_check = _duplicate_check(continental, official, area)
    boundary_record = _boundary_record(continental, area)

    combined = gpd.GeoDataFrame(
        pd.concat([official, continental], ignore_index=True),
        geometry="geometry",
        crs=area.crs.storage,
    )

    ped_graph = ox.load_graphml(
        ROOT / "data" / "processed" / "pedestrian_networks" / f"{AREA_ID}_pedestrian.graphml",
        edge_dtypes={"travel_time_min": float, "length_m": float},
    )
    snapped, aug_graph, snap_summary = snap_pois_to_network(
        combined,
        ped_graph,
        acc_cfg,
        metric_crs=area.crs.metric,
        storage_crs=area.crs.storage,
    )

    # Verify the 23 official POIs snap exactly as they did in the served run.
    served_snap = gpd.read_file(
        ROOT / "data" / "processed" / "snapped_pois" / f"{AREA_ID}_snapped_pois.gpkg"
    )
    rows = []
    for uid in served_snap["osm_uid"]:
        s = served_snap[served_snap["osm_uid"] == uid].iloc[0]
        n = snapped[snapped["osm_uid"] == uid].iloc[0]
        rows.append(
            {
                "osm_uid": uid,
                "status": s["snap_status"] == n["snap_status"],
                "distance": round(abs(float(s["snap_distance_m"]) - float(n["snap_distance_m"])), 6),
                "node": str(s["snapped_node_id"]) == str(n["snapped_node_id"]),
            }
        )
    snap_check = pd.DataFrame(rows)
    snap_verification = {
        "official_pois_checked": int(len(snap_check)),
        "status_mismatches": int((~snap_check["status"]).sum()),
        "node_id_mismatches": int((~snap_check["node"]).sum()),
        "max_snap_distance_diff_m": float(snap_check["distance"].max()),
    }

    origins = gpd.read_file(ROOT / "data" / "processed" / "origins" / f"{AREA_ID}_origins.gpkg")
    served_acc = gpd.read_file(
        ROOT / "data" / "processed" / "accessibility" / f"{AREA_ID}_accessibility.gpkg"
    )

    # Variant A: official POI set, re-computed through this harness (must reproduce served).
    acc_official, _ = compute_accessibility_metrics(
        origins_gdf=origins,
        snapped_pois_gdf=snapped[snapped["osm_uid"] != continental["osm_uid"].iloc[0]],
        aug_graph=aug_graph,
        acc_cfg=acc_cfg,
        tag_cfg=tag_cfg,
    )
    # Variant B: official set + the edge-straddling school.
    acc_continental, acc_summary = compute_accessibility_metrics(
        origins_gdf=origins,
        snapped_pois_gdf=snapped,
        aug_graph=aug_graph,
        acc_cfg=acc_cfg,
        tag_cfg=tag_cfg,
    )

    reproduction = {}
    merged_check = served_acc.merge(acc_official, on="origin_id", suffixes=("_served", "_recomputed"))
    for col in [f"reachable_total_{t}m" for t in THRESHOLDS] + [
        f"reachable_education_{t}m" for t in THRESHOLDS
    ]:
        reproduction[col] = int(
            (merged_check[f"{col}_served"] != merged_check[f"{col}_recomputed"]).sum()
        )

    def _with_scores(acc: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
        dims = compute_accessibility_dimension(acc, walk_cfg.accessibility)
        out = acc.copy()
        out["accessibility_score"] = dims["accessibility_score"]
        return out

    pop_gdf = gpd.read_file(
        ROOT / "data" / "processed" / "population" / f"{AREA_ID}_population_by_origin.gpkg"
    )[["origin_id", "allocated_population"]]

    official_side = _equity_metrics(_with_scores(acc_official), pop_gdf)
    continental_side = _equity_metrics(_with_scores(acc_continental), pop_gdf)

    delta = {
        "avg_accessibility_score_unweighted": round(
            continental_side["avg_accessibility_score_unweighted"]
            - official_side["avg_accessibility_score_unweighted"],
            3,
        ),
        "pop_weighted_accessibility_score": round(
            continental_side["pop_weighted_accessibility_score"]
            - official_side["pop_weighted_accessibility_score"],
            3,
        ),
        "zero_access_15m_pct": round(
            continental_side["zero_access_15m"]["pct_of_valid_population"]
            - official_side["zero_access_15m"]["pct_of_valid_population"],
            2,
        ),
        "zero_access_15m_origins": continental_side["zero_access_15m"]["origins"]
        - official_side["zero_access_15m"]["origins"],
        "education": {
            f"{t}m": {
                "pct_origins_with_access": round(
                    continental_side["education"][f"{t}m"]["pct_origins_with_access"]
                    - official_side["education"][f"{t}m"]["pct_origins_with_access"],
                    2,
                ),
                "mean_reachable_per_origin": round(
                    continental_side["education"][f"{t}m"]["mean_reachable_per_origin"]
                    - official_side["education"][f"{t}m"]["mean_reachable_per_origin"],
                    3,
                ),
                "pop_weighted_reachable": round(
                    continental_side["education"][f"{t}m"]["pop_weighted_reachable"]
                    - official_side["education"][f"{t}m"]["pop_weighted_reachable"],
                    3,
                ),
            }
            for t in THRESHOLDS
        },
    }

    download_meta = json.loads(
        (ROOT / "data" / "raw" / "osm" / AREA_ID / "download_metadata.json").read_text(
            encoding="utf-8"
        )
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    snapped.to_file(OUT_DIR / f"{AREA_ID}_continental_snapped_pois.gpkg", driver="GPKG")
    acc_continental.to_file(
        OUT_DIR / f"{AREA_ID}_continental_accessibility.gpkg", driver="GPKG"
    )
    acc_continental.drop(columns="geometry").to_csv(
        OUT_DIR / f"{AREA_ID}_continental_accessibility.csv", index=False
    )
    (OUT_DIR / f"{AREA_ID}_continental_accessibility_summary.json").write_text(
        json.dumps(acc_summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    payload = {
        "study_area_id": AREA_ID,
        "variant": "continental_school_included",
        "served_by_api": False,
        "serving_note": (
            "Written to data/processed/sensitivity/ and never read by the API: every "
            "endpoint resolves fixed data/processed/<dataset>/<area>_<artifact> patterns. "
            "The official served result excludes this school."
        ),
        "official_boundary_rule": download_meta["pois"]["boundary_rule"],
        "osm_data": {
            "retrieval_date_utc": download_meta["retrieval_date_utc"],
            "timestamp_osm_base": download_meta["overpass"]["timestamp_osm_base"],
            "overpass_endpoint": download_meta["overpass"]["endpoint"],
        },
        "re_included_poi": boundary_record,
        "duplicate_check": dup_check,
        "poi_counts": {
            "official": int(len(official)),
            "with_continental": int(len(combined)),
            "education_official": int((official["category"] == "education").sum()),
            "education_with_continental": int((combined["category"] == "education").sum()),
        },
        "snapping": {
            "summary": snap_summary,
            "official_poi_snap_verification": snap_verification,
        },
        "reproduction_check_official_vs_served": {
            "mismatched_origins_per_column": reproduction,
            "all_match": all(v == 0 for v in reproduction.values()),
        },
        "official_excluding_continental": official_side,
        "with_continental": continental_side,
        "delta_with_minus_official": delta,
    }
    (OUT_DIR / f"{AREA_ID}_continental_sensitivity.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
