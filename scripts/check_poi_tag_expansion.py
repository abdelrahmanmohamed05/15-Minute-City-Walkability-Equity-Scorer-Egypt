"""Read-only audit of candidate POI tags against OpenStreetMap Overpass.

Queries the open Overpass API for the education and public-transport tags that the
current extraction rules do not cover, clips the results to each verified study-area
boundary, and writes ``data/reports/quality/poi_tag_expansion_check.md``.

Nothing under ``data/processed`` is written: this script only reads the verified
boundary and the currently served POIs to report a before/after picture.

Usage:
    python scripts/check_poi_tag_expansion.py [--area heliopolis] [--endpoint URL]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import geopandas as gpd  # noqa: E402
import requests  # noqa: E402
from shapely.geometry import Point  # noqa: E402
from shapely.prepared import prep  # noqa: E402

from geospatial.config.loader import (  # noqa: E402
    OSMTagConfig,
    StudyAreaConfig,
    get_project_root,
    load_osm_tags,
    load_study_areas,
)

ENDPOINTS = [
    "https://z.overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "15-minute-city-walkability-egypt/1.0 (academic research; Overpass tag audit)"

# Core education tags proposed for the main categories (higher confidence).
EDUCATION_CORE: list[tuple[str, str, set[str]]] = [
    ("amenity=school", "amenity", {"school"}),
    ("amenity=kindergarten", "amenity", {"kindergarten"}),
    ("amenity=university", "amenity", {"university"}),
    ("amenity=college", "amenity", {"college"}),
    ("amenity=language_school", "amenity", {"language_school"}),
    ("building=school", "building", {"school"}),
    ("building=kindergarten", "building", {"kindergarten"}),
    ("building=university", "building", {"university"}),
    ("building=college", "building", {"college"}),
    ("landuse=education", "landuse", {"education"}),
]

TRANSPORT_CANDIDATES: list[tuple[str, str, set[str]]] = [
    ("highway=bus_stop", "highway", {"bus_stop"}),
    ("public_transport=platform", "public_transport", {"platform"}),
    ("public_transport=station", "public_transport", {"station"}),
    ("amenity=bus_station", "amenity", {"bus_station"}),
    ("railway=station", "railway", {"station"}),
]

NAME_REGEX = "مدرسة|مدارس|حضانة|معهد|جامعة|school|academy|nursery"


def _box(bbox: tuple[float, float, float, float]) -> str:
    """Return the Overpass bbox literal in (south, west, north, east) order."""
    west, south, east, north = bbox
    return f"{south:.6f},{west:.6f},{north:.6f},{east:.6f}"


def build_education_query(bbox: tuple[float, float, float, float]) -> str:
    """Education tags plus name-only candidates for one bounding box."""
    box = _box(bbox)
    selectors = [
        f'nwr["amenity"~"^(school|kindergarten|university|college|language_school)$"]({box});',
        f'nwr["building"~"^(school|kindergarten|university|college)$"]({box});',
        f'nwr["landuse"="education"]({box});',
        f'nwr["name"~"{NAME_REGEX}",i]({box});',
    ]
    body = "\n  ".join(selectors)
    return f"[out:json][timeout:180];\n(\n  {body}\n);\nout tags center;"


def build_transport_query(bbox: tuple[float, float, float, float]) -> str:
    """Public-transport tags for one bounding box."""
    box = _box(bbox)
    selectors = [
        f'nwr["highway"="bus_stop"]({box});',
        f'nwr["public_transport"~"^(platform|station)$"]({box});',
        f'nwr["amenity"="bus_station"]({box});',
        f'nwr["railway"="station"]({box});',
    ]
    body = "\n  ".join(selectors)
    return f"[out:json][timeout:180];\n(\n  {body}\n);\nout tags center;"


_PREFERRED_ENDPOINT: str | None = None


def run_query(
    query: str, endpoint: str | None, rounds: int = 3
) -> tuple[dict[str, Any], str, str | None]:
    """POST the query, rotating mirrors until one returns valid Overpass JSON."""
    global _PREFERRED_ENDPOINT
    candidates = [endpoint] if endpoint else list(ENDPOINTS)
    if _PREFERRED_ENDPOINT and _PREFERRED_ENDPOINT in candidates:
        candidates.remove(_PREFERRED_ENDPOINT)
        candidates.insert(0, _PREFERRED_ENDPOINT)
    headers = {"User-Agent": USER_AGENT}
    last_error: Exception | None = None
    for round_index in range(rounds):
        for url in candidates:
            try:
                resp = requests.post(url, data={"data": query}, headers=headers, timeout=300)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                continue
            if "application/json" in resp.headers.get("content-type", ""):
                payload = resp.json()
                if "elements" in payload:
                    _PREFERRED_ENDPOINT = url
                    stamp = (payload.get("osm3s") or {}).get("timestamp_osm_base")
                    return payload, url, stamp
            last_error = RuntimeError(f"{url} -> {resp.status_code} {resp.text[:160]!r}")
            time.sleep(2.0)
        time.sleep(10.0 * (round_index + 1))
    assert last_error is not None
    raise last_error


def parse_elements(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten Overpass elements to (type, id, tags, lon, lat) records."""
    records: list[dict[str, Any]] = []
    for element in payload.get("elements", []):
        centre = element.get("center") or {}
        lat = element.get("lat", centre.get("lat"))
        lon = element.get("lon", centre.get("lon"))
        if lat is None or lon is None:
            continue
        records.append(
            {
                "type": element.get("type"),
                "id": element.get("id"),
                "tags": element.get("tags") or {},
                "lon": float(lon),
                "lat": float(lat),
            }
        )
    return records


def matches(tags: dict[str, Any], key: str, values: set[str]) -> bool:
    """Match one OSM tag key against a value set, honouring semicolon multi-values."""
    raw = tags.get(key)
    if raw is None:
        return False
    parts = {p.strip().lower() for p in str(raw).split(";")}
    return bool(parts & {v.lower() for v in values})


def matches_config(tags: dict[str, Any], category_rules: dict[str, Any]) -> tuple[str, str] | None:
    """Reproduce the collector's category/subcategory match for one feature."""
    for sub_name, tag_rules in (category_rules.get("subcategories") or {}).items():
        for key, values in tag_rules.items():
            if matches(tags, key, set(values)):
                return sub_name
    return None


def current_counts(root: Path, area_id: str, category: str) -> dict[str, int] | None:
    """Count the POIs of one category currently served for an area.

    Returns ``None`` when the served POI file itself is missing, and an empty
    dict when the file exists but holds no feature of that category.
    """
    path = root / "data" / "processed" / "pois" / f"{area_id}_pois.geojson"
    if not path.exists():
        return None
    gdf = gpd.read_file(path)
    if "category" not in gdf.columns or "subcategory" not in gdf.columns:
        return None
    subset = gdf[gdf["category"] == category]
    return {str(k): int(v) for k, v in subset["subcategory"].value_counts().items()}


def count_rules(
    records: list[dict[str, Any]],
    rules: list[tuple[str, str, set[str]]],
) -> tuple[dict[str, dict[str, int]], set[tuple[str, Any]]]:
    """Count unique elements per rule, split by OSM element type."""
    per_rule: dict[str, dict[str, int]] = {}
    matched_ids: set[tuple[str, Any]] = set()
    for label, key, values in rules:
        hits = [r for r in records if matches(r["tags"], key, values)]
        per_rule[label] = {
            "node": sum(1 for r in hits if r["type"] == "node"),
            "way": sum(1 for r in hits if r["type"] == "way"),
            "relation": sum(1 for r in hits if r["type"] == "relation"),
            "total": len(hits),
        }
        matched_ids.update((r["type"], r["id"]) for r in hits)
    return per_rule, matched_ids


def write_rule_table(
    lines: list[str],
    per_rule: dict[str, dict[str, int]],
    rules: list[tuple[str, str, set[str]]],
    net_new: dict[str, int] | None = None,
) -> None:
    """Append a markdown table of per-rule counts (optionally with net-new counts)."""
    if net_new is None:
        lines.append("| Rule | Nodes | Ways | Relations | Total |")
        lines.append("| --- | --- | --- | --- | --- |")
    else:
        lines.append("| Rule | Nodes | Ways | Relations | Total | Net new |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
    for label, _key, _values in rules:
        c = per_rule[label]
        row = f"| `{label}` | {c['node']} | {c['way']} | {c['relation']} | **{c['total']}** |"
        if net_new is not None:
            row += f" {net_new.get(label, 0)} |"
        lines.append(row)


def resolve_boundary(area: StudyAreaConfig, root: Path) -> Path:
    """Return the verified boundary file, falling back to the tracked GeoJSON copy."""
    configured = area.resolve_path(area.boundary_file_processed, root)
    if configured.exists():
        return configured
    fallback = configured.with_suffix(".geojson")
    if fallback.exists():
        return fallback
    raise FileNotFoundError(
        f"No verified boundary for {area.id}: tried {configured.name} and {fallback.name}"
    )


def audit_area(
    area: StudyAreaConfig,
    tag_cfg: OSMTagConfig,
    root: Path,
    endpoint: str | None,
) -> tuple[list[str], dict[str, Any]]:
    """Query one area and return its report section plus a summary row."""
    boundary = gpd.read_file(resolve_boundary(area, root))
    geom = boundary.geometry.union_all() if hasattr(boundary.geometry, "union_all") else boundary.geometry.unary_union
    geom = geom.buffer(0)
    prepared = prep(geom)
    bbox = tuple(geom.bounds)
    area_sqkm = float(gpd.GeoSeries([geom], crs=area.crs.storage).to_crs(area.crs.metric).area.iloc[0] / 1e6)

    edu_payload, edu_source, edu_stamp = run_query(build_education_query(bbox), endpoint)
    transport_error: str | None = None
    try:
        transport_payload, transport_source, transport_stamp = run_query(build_transport_query(bbox), endpoint)
    except Exception as exc:  # noqa: BLE001
        transport_error = str(exc)[:200]
        transport_payload, transport_source, transport_stamp = {"elements": []}, "unavailable", None

    merged: dict[tuple[str, Any], dict[str, Any]] = {}
    for record in parse_elements(edu_payload) + parse_elements(transport_payload):
        merged.setdefault((record["type"], record["id"]), record)
    records = [r for r in merged.values() if prepared.contains(Point(r["lon"], r["lat"]))]

    edu_rules = tag_cfg.poi_categories.get("education", {})
    pt_rules = tag_cfg.poi_categories.get("public_transport", {})

    edu_per_rule, edu_ids = count_rules(records, EDUCATION_CORE)
    pt_per_rule, pt_ids = count_rules(records, TRANSPORT_CANDIDATES)

    edu_config_ids = {(r["type"], r["id"]) for r in records if matches_config(r["tags"], edu_rules)}
    pt_config_ids = {(r["type"], r["id"]) for r in records if matches_config(r["tags"], pt_rules)}

    def net_new_per_rule(
        rules: list[tuple[str, str, set[str]]],
        already: set[tuple[str, Any]],
    ) -> dict[str, int]:
        return {
            label: sum(
                1
                for r in records
                if matches(r["tags"], key, values) and (r["type"], r["id"]) not in already
            )
            for label, key, values in rules
        }

    edu_net_new = net_new_per_rule(EDUCATION_CORE, edu_config_ids)
    pt_net_new = net_new_per_rule(TRANSPORT_CANDIDATES, pt_config_ids)

    served_edu = current_counts(root, area.id, "education")
    served_pt = current_counts(root, area.id, "public_transport")

    lines: list[str] = []
    lines.append(f"## {area.name} (`{area.id}`)")
    lines.append("")
    lines.append(f"- Boundary area: **{area_sqkm:.2f} km²**")
    lines.append(f"- Query bbox: `{bbox[1]:.5f},{bbox[0]:.5f},{bbox[3]:.5f},{bbox[2]:.5f}` (S,W,N,E)")
    lines.append(f"- OSM data vintage: `{edu_stamp}` (education query) / `{transport_stamp}` (transport query)")
    lines.append(f"- Overpass mirrors used: `{edu_source}` and `{transport_source}`")
    lines.append(f"- Elements returned inside the boundary (all selectors): **{len(records)}**")
    lines.append("")
    lines.append("### Currently served POIs")
    lines.append("")
    if served_edu is None and served_pt is None:
        lines.append("_No served POI file found for this area._")
    else:
        lines.append("| Category | Subcategory | Served now |")
        lines.append("| --- | --- | --- |")
        for label, counts in (("education", served_edu), ("public_transport", served_pt)):
            for sub, n in sorted((counts or {}).items()):
                lines.append(f"| {label} | `{sub}` | {n} |")
            if not counts:
                lines.append(f"| {label} | — | 0 |")
    lines.append("")
    lines.append("### Education — candidate tags (core confidence)")
    lines.append("")
    write_rule_table(lines, edu_per_rule, EDUCATION_CORE, edu_net_new)
    lines.append("")
    lines.append(
        f"- Unique elements matched by candidate rules: **{len(edu_ids)}**; "
        f"already matched by the current config: **{len(edu_config_ids)}**; "
        f"net new: **{len(edu_ids - edu_config_ids)}**"
    )
    lines.append("")
    lines.append("### Education — name-only matches (lower confidence, NOT proposed for main categories)")
    lines.append("")
    name_only = [r for r in records if str(r["tags"].get("name", "")).strip()]
    name_only_new = [r for r in name_only if (r["type"], r["id"]) not in edu_ids]
    lines.append(f"- Elements whose name looks educational but whose tags do not match a core rule: **{len(name_only_new)}**")
    if name_only_new:
        sample = sorted({str(r["tags"].get("name")) for r in name_only_new})[:12]
        lines.append("- Sample names: " + ", ".join(f"`{s}`" for s in sample))
    lines.append("")
    lines.append("### Public transport — candidate tags")
    lines.append("")
    if transport_error:
        lines.append(f"> Transport query could not be completed for this area: `{transport_error}`")
        lines.append("")
    write_rule_table(lines, pt_per_rule, TRANSPORT_CANDIDATES, pt_net_new)
    lines.append("")
    lines.append(
        f"- Unique elements matched by candidate rules: **{len(pt_ids)}**; "
        f"already matched by the current config: **{len(pt_config_ids)}**; "
        f"net new: **{len(pt_ids - pt_config_ids)}**"
    )
    lines.append("")

    summary = {
        "area": area.id,
        "area_sqkm": area_sqkm,
        "served_education": sum((served_edu or {}).values()),
        "served_transport": sum((served_pt or {}).values()),
        "edu_candidates": len(edu_ids),
        "edu_already": len(edu_config_ids),
        "edu_net_new": len(edu_ids - edu_config_ids),
        "transport_candidates": len(pt_ids),
        "transport_already": len(pt_config_ids),
        "transport_net_new": len(pt_ids - pt_config_ids),
        "name_only_extra": len(name_only_new),
        "transport_error": transport_error,
        "per_rule": {"education": edu_per_rule, "transport": pt_per_rule},
        "net_new_per_rule": {"education": edu_net_new, "transport": pt_net_new},
        "name_samples": sorted({str(r["tags"].get("name")) for r in name_only_new})[:15],
    }
    return lines, summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area", default="all", help="Study area ID or 'all'.")
    parser.add_argument("--endpoint", default=None, help="Override the Overpass endpoint URL.")
    args = parser.parse_args()

    root = get_project_root()
    _defaults, areas = load_study_areas()
    tag_cfg = load_osm_tags()

    targets = [
        a
        for a in areas.values()
        if a.collection_status != "pending_boundary" and (args.area in ("all", a.id))
    ]
    if not targets:
        print(f"No collected study area matched '{args.area}'.", file=sys.stderr)
        return 1

    sections: list[list[str]] = []
    summaries: list[dict[str, Any]] = []
    for area in targets:
        print(f"[{area.id}] querying Overpass ...", flush=True)
        try:
            lines, summary = audit_area(area, tag_cfg, root, args.endpoint)
        except Exception as exc:  # noqa: BLE001
            # A single unreachable mirror must not stop the whole audit: record the
            # failure and keep going so the report still covers every other area.
            error = f"{type(exc).__name__}: {exc}"[:300]
            print(f"[{area.id}] FAILED: {error}", file=sys.stderr, flush=True)
            sections.append(
                [
                    f"## {area.name} (`{area.id}`)",
                    "",
                    f"> This area could not be audited: `{error}`",
                    "",
                ]
            )
            summaries.append({"area": area.id, "error": error})
            time.sleep(5)
            continue
        sections.append(lines)
        summaries.append(summary)
        print(
            f"[{area.id}] education candidates={summary['edu_candidates']} "
            f"(served {summary['served_education']}), "
            f"transport candidates={summary['transport_candidates']} "
            f"(served {summary['served_transport']}), "
            f"name-only extra={summary['name_only_extra']}",
            flush=True,
        )
        time.sleep(5)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out: list[str] = [
        "# POI tag expansion check (education & public transport)",
        "",
        f"Generated: {stamp} · source: OpenStreetMap via Overpass API · licence: ODbL 1.0",
        "",
        "Read-only audit: no served artifact was modified. Counts are OSM elements clipped to the",
        "verified study-area boundary; one physical place can appear under more than one rule",
        "(for example `amenity=school` plus `building=school`), so unique totals are reported next",
        "to the per-rule table.",
        "",
        "## Summary",
        "",
        "| Area | Area km² | Education served now | Education candidates | Transport served now | Transport candidates | Name-only (extra, low confidence) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for s in summaries:
        if s.get("error"):
            out.append(f"| `{s['area']}` | — | — | — | — | — | audit failed |")
            continue
        out.append(
            f"| `{s['area']}` | {s['area_sqkm']:.2f} | {s['served_education']} | {s['edu_candidates']} | "
            f"{s['served_transport']} | {s['transport_candidates']} | {s['name_only_extra']} |"
        )
    out.append("")
    transport_failures = [s for s in summaries if s.get("transport_error")]
    if transport_failures:
        out.append("Transport queries that could not be completed (education counts are unaffected):")
        out.append("")
        for s in transport_failures:
            out.append(f"- `{s['area']}`: `{s['transport_error']}`")
        out.append("")
    for lines in sections:
        out.extend(lines)
    out.extend(
        [
            "## Reading this table",
            "",
            "- **Core confidence** = a structured OSM tag (`amenity`, `building`, `landuse`). These are",
            "  the only candidates proposed for the main education category.",
            "- **Name-only** matches are features whose `name` looks educational but whose tags do not.",
            "  They stay out of the main categories and would only ever enter as a separate",
            "  `low_confidence` flag.",
            "- **Net new** counts the elements a rule would add that the current configuration does not",
            "  already match, so overlapping rules are not double counted in that column.",
            "- A candidate count of 0 for every rule in an area means the tag expansion adds nothing",
            "  there and the served data is already as complete as OSM allows.",
            "",
        ]
    )

    audited = [s for s in summaries if not s.get("error")]
    if audited:
        agg_edu: dict[str, int] = {}
        agg_pt: dict[str, int] = {}
        for s in audited:
            for key, value in s["net_new_per_rule"]["education"].items():
                agg_edu[key] = agg_edu.get(key, 0) + value
            for key, value in s["net_new_per_rule"]["transport"].items():
                agg_pt[key] = agg_pt.get(key, 0) + value
        empty_edu = [s["area"] for s in audited if s["edu_candidates"] == 0]
        out.extend(["## Interpretation", "", "### Net new per rule — education", ""])
        out.append(
            "| Rule | Net new (all audited areas) |\n| --- | --- |\n"
            + "\n".join(f"| `{k}` | {v} |" for k, v in agg_edu.items())
        )
        out.extend(["", "### Net new per rule — public transport", ""])
        out.append(
            "| Rule | Net new (all audited areas) |\n| --- | --- |\n"
            + "\n".join(f"| `{k}` | {v} |" for k, v in agg_pt.items())
        )
        out.append("")
        footprint_rules = ("building=school", "building=kindergarten", "building=university", "building=college")
        footprint_new = sum(agg_edu.get(k, 0) for k in footprint_rules)
        amenity_new = agg_edu.get("amenity=school", 0) + agg_edu.get("amenity=kindergarten", 0)
        out.append(
            f"- Net new education elements: **{sum(agg_edu.values())}**, of which "
            f"**{footprint_new}** come from `building=*` footprints and **{amenity_new}** from "
            "`amenity=school` / `amenity=kindergarten` features that lack any education tag today."
        )
        out.append(
            "- `building=*` values describe building footprints, not destinations: a single campus can "
            "contribute dozens of them, so they are **not** proposed for the main categories "
            "(see the per-area tables for how concentrated they are)."
        )
        out.append(
            f"- Areas with no structured education feature at all in OSM: "
            f"{', '.join(f'`{a}`' for a in empty_edu) if empty_edu else 'none'}."
        )
        out.append("")

    report_dir = root / "data" / "reports" / "quality"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "poi_tag_expansion_check.md"
    report_path.write_text("\n".join(out), encoding="utf-8")
    json_path = report_dir / "poi_tag_expansion_check.json"
    json_path.write_text(json.dumps(summaries, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nWrote {report_path.relative_to(root)} and {json_path.relative_to(root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
