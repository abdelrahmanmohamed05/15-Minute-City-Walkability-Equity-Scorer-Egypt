"""Read-only OSM name lookup for confirmed schools in Obour City.

Queries the open Overpass API for every element inside the verified ``obour_city``
boundary bounding box whose ``name``, ``name:ar`` or ``name:en`` matches one of the
confirmed school names, and writes
``data/reports/quality/obour_city_confirmed_schools_osm_lookup.csv``.

Nothing under ``data/processed`` is read or written: this is a provenance check of
what OpenStreetMap actually contains for those names. Matches are reported even when
their tags do not look like a school, and coordinates are never invented — a name with
no match is reported as "no match" on stdout instead of being exported with a fake point.

Usage:
    python scripts/lookup_obour_city_schools_osm.py [--area obour_city] [--endpoint URL]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import geopandas as gpd  # noqa: E402
import requests  # noqa: E402
from shapely.geometry import Point  # noqa: E402
from shapely.prepared import prep  # noqa: E402

from geospatial.config.loader import StudyAreaConfig, get_project_root, load_study_areas  # noqa: E402

ENDPOINTS = [
    "https://z.overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "15-minute-city-walkability-egypt/1.0 (academic research; OSM name lookup)"

# Confirmed school names to look up, in the order they should appear in the CSV.
SEARCH_TERMS: list[str] = [
    "Continental",
    "كونتيننتال",
    "STEM",
    "المتفوقين",
    "عمرو بن العاص",
    "Amr",
    "Amr Ibn Al-As",
]

NAME_KEYS = ("name", "name:ar", "name:en")
FIELDNAMES = [
    "search_term",
    "osm_type",
    "osm_id",
    "name",
    "name:ar",
    "name:en",
    "all_tags",
    "lat",
    "lon",
    "inside_boundary",
]


def _box(bbox: tuple[float, float, float, float]) -> str:
    """Return the Overpass bbox literal in (south, west, north, east) order."""
    west, south, east, north = bbox
    return f"{south:.6f},{west:.6f},{north:.6f},{east:.6f}"


def build_query(bbox: tuple[float, float, float, float], terms: list[str]) -> str:
    """Union of name lookups on every name key for the requested terms."""
    box = _box(bbox)
    pattern = "|".join(terms)
    selectors = [f'nwr["{key}"~"{pattern}",i]({box});' for key in NAME_KEYS]
    body = "\n  ".join(selectors)
    return f"[out:json][timeout:180];\n(\n  {body}\n);\nout tags center;"


def run_query(query: str, endpoint: str | None, rounds: int = 3) -> tuple[dict[str, Any], str, str | None]:
    """POST the query, rotating mirrors until one returns valid Overpass JSON."""
    candidates = [endpoint] if endpoint else list(ENDPOINTS)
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
                    stamp = (payload.get("osm3s") or {}).get("timestamp_osm_base")
                    return payload, url, stamp
            last_error = RuntimeError(f"{url} -> {resp.status_code} {resp.text[:160]!r}")
            time.sleep(2.0)
        time.sleep(10.0 * (round_index + 1))
    assert last_error is not None
    raise last_error


def resolve_boundary(area: StudyAreaConfig, root: Path) -> Path:
    """Return the verified boundary file, falling back to the tracked GeoJSON copy."""
    configured = area.resolve_path(area.boundary_file_processed, root)
    if configured.exists():
        return configured
    fallback = configured.with_suffix(".geojson")
    if fallback.exists():
        return fallback
    raise FileNotFoundError(f"No verified boundary for {area.id}: tried {configured.name} and {fallback.name}")


def parse_elements(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten Overpass elements to (type, id, tags, lon, lat) records with a bbox centre."""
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


def matched_terms(tags: dict[str, Any], terms: list[str]) -> list[str]:
    """Return every search term that appears in one of the element's name fields."""
    values = [str(tags.get(key, "")).lower() for key in NAME_KEYS]
    return [term for term in terms if any(term.lower() in value for value in values)]


def main() -> int:
    # Arabic search terms cannot be printed on the default Windows console code page.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area", default="obour_city", help="Study area ID (default: obour_city).")
    parser.add_argument("--endpoint", default=None, help="Override the Overpass endpoint URL.")
    args = parser.parse_args()

    root = get_project_root()
    _defaults, areas = load_study_areas()
    if args.area not in areas:
        print(f"Unknown study area '{args.area}'. Available: {list(areas)}", file=sys.stderr)
        return 1
    area = areas[args.area]

    boundary = gpd.read_file(resolve_boundary(area, root))
    geom = boundary.geometry.union_all() if hasattr(boundary.geometry, "union_all") else boundary.geometry.unary_union
    geom = geom.buffer(0)
    prepared = prep(geom)
    bbox = tuple(geom.bounds)

    print(f"[{area.id}] querying Overpass for {len(SEARCH_TERMS)} name terms inside {_box(bbox)} ...", flush=True)
    payload, source, stamp = run_query(build_query(bbox, SEARCH_TERMS), args.endpoint)
    records = parse_elements(payload)
    print(f"[{area.id}] {len(records)} named elements returned by {source} (OSM vintage {stamp})", flush=True)

    rows: list[dict[str, Any]] = []
    matched: dict[str, int] = {term: 0 for term in SEARCH_TERMS}
    for record in records:
        terms = matched_terms(record["tags"], SEARCH_TERMS)
        if not terms:
            continue
        point = Point(record["lon"], record["lat"])
        inside = bool(prepared.covers(point))
        for term in terms:
            matched[term] += 1
            rows.append(
                {
                    "search_term": term,
                    "osm_type": record["type"],
                    "osm_id": record["id"],
                    "name": record["tags"].get("name", ""),
                    "name:ar": record["tags"].get("name:ar", ""),
                    "name:en": record["tags"].get("name:en", ""),
                    "all_tags": json.dumps(record["tags"], ensure_ascii=False, sort_keys=True),
                    "lat": f"{record['lat']:.7f}",
                    "lon": f"{record['lon']:.7f}",
                    "inside_boundary": str(inside).lower(),
                }
            )

    order = {term: i for i, term in enumerate(SEARCH_TERMS)}
    rows.sort(key=lambda r: (order[r["search_term"]], r["inside_boundary"] != "true", r["osm_type"], int(r["osm_id"])))

    out_path = root / "data" / "reports" / "quality" / "obour_city_confirmed_schools_osm_lookup.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    print("")
    print(f"{'search_term':<20} {'matches':>7} {'inside':>6}  status")
    for term in SEARCH_TERMS:
        inside = sum(1 for r in rows if r["search_term"] == term and r["inside_boundary"] == "true")
        status = "no match" if matched[term] == 0 else f"{matched[term]} match(es)"
        print(f"{term:<20} {matched[term]:>7} {inside:>6}  {status}")
    print("")
    print(f"Wrote {out_path.relative_to(root)} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
