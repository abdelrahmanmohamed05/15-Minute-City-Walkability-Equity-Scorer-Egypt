"""Centralized read-only data integration service for Phase 2–5 processed outputs."""

from __future__ import annotations

import json
import logging
import math
import sqlite3
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.core.config import settings
from app.schemas.areas import (
    AccessibilityResponse,
    AreaOverviewResponse,
    AreaSummary,
    EquityResponse,
    SpatialLayerMetadata,
    WalkabilityResponse,
)
from app.schemas.common import DataQualityWarning, DatasetAvailability

logger = logging.getLogger(__name__)


class AreaNotFoundError(LookupError):
    """Raised when an area_id does not exist in study_areas.yaml."""


class AreaPendingError(ValueError):
    """Raised when an area has status 'pending_boundary' (e.g., obour_city_nuca)."""


class LayerNotFoundError(LookupError):
    """Raised when a requested spatial layer name is invalid."""


class DatasetMissingError(FileNotFoundError):
    """Raised when a required processed dataset file is missing or unreadable."""


LAYER_SPECS: dict[str, dict[str, str]] = {
    "boundary": {
        "rel_pattern": "processed/boundaries/{area_id}.geojson",
        "format": "geojson",
        "geometry_type": "Polygon/MultiPolygon",
        "description": "Verified administrative boundary polygon (EPSG:4326).",
    },
    "pois": {
        "rel_pattern": "processed/pois/{area_id}_pois.geojson",
        "format": "geojson",
        "geometry_type": "Point",
        "description": "Categorized and conservatively deduplicated essential POIs.",
    },
    "origins": {
        "rel_pattern": "processed/origins/{area_id}_origins.gpkg",
        "format": "gpkg",
        "geometry_type": "Point",
        "description": "250m spatial origin grid snapped to pedestrian network nodes.",
    },
    "accessibility": {
        "rel_pattern": "processed/accessibility/{area_id}_accessibility.gpkg",
        "format": "gpkg",
        "geometry_type": "Point",
        "description": "Origin-level 5/10/15-minute network accessibility counts and nearest-facility times.",
    },
    "isochrones": {
        "rel_pattern": "processed/isochrones/{area_id}_isochrones.geojson",
        "format": "geojson",
        "geometry_type": "Polygon/MultiPolygon",
        "description": "Network-derived 5/10/15-minute walking isochrone polygons.",
    },
    "walkability": {
        "rel_pattern": "processed/walkability/{area_id}_walkability_scores.gpkg",
        "format": "gpkg",
        "geometry_type": "Point",
        "description": "Origin-level Phase 4 composite Walkability Scores and dimension scores.",
    },
    "population": {
        "rel_pattern": "processed/population/{area_id}_population_by_origin.gpkg",
        "format": "gpkg",
        "geometry_type": "Point",
        "description": "WorldPop 2020 area-weighted Voronoi population allocated to origins.",
    },
    "underserved": {
        "rel_pattern": "processed/equity/{area_id}_underserved_population.gpkg",
        "format": "gpkg",
        "geometry_type": "Point",
        "description": "Origins flagged across underserved population scenarios.",
    },
}


def _sanitize_json_value(val: Any) -> Any:
    """Convert NaN/Inf floats into None recursively for strict JSON compliance."""
    if isinstance(val, float):
        return val if math.isfinite(val) else None
    if isinstance(val, dict):
        return {k: _sanitize_json_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_sanitize_json_value(v) for v in val]
    return val


def _decode_gpkg_point(blob: bytes | None) -> list[float] | None:
    """Decode a GeoPackage Binary (GP) Point geometry into [lon, lat]."""
    if not blob or len(blob) < 8 or blob[:2] != b"GP":
        return None
    flags = blob[3]
    env_ind = (flags >> 1) & 0x07
    env_sizes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
    header_len = 8 + env_sizes.get(env_ind, 0)
    if len(blob) < header_len + 21:
        return None
    wkb = blob[header_len:]
    endian = "<" if wkb[0] == 1 else ">"
    geom_type = struct.unpack(f"{endian}I", wkb[1:5])[0]
    if (geom_type & 0xFF) != 1:
        return None
    x, y = struct.unpack(f"{endian}dd", wkb[5:21])
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    return [round(x, 7), round(y, 7)]


def _read_gpkg_as_geojson(path: Path) -> dict[str, Any]:
    """Read a GeoPackage Point feature table into a valid EPSG:4326 GeoJSON FeatureCollection."""
    if not path.exists():
        raise DatasetMissingError("Requested spatial dataset is not available.")
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT table_name, srs_id FROM gpkg_contents WHERE data_type='features' LIMIT 1"
        ).fetchone()
        if not row:
            raise DatasetMissingError("Spatial layer contains no feature table.")
        table_name, srs_id = row
        if srs_id not in (4326, None):
            raise DatasetMissingError(f"Unsupported spatial reference system EPSG:{srs_id}.")

        geom_row = cur.execute(
            "SELECT column_name FROM gpkg_geometry_columns WHERE table_name=? LIMIT 1",
            (table_name,),
        ).fetchone()
        geom_col = geom_row[0] if geom_row else "geom"

        # Table name comes strictly from gpkg_contents metadata inside the verified file
        cur.execute(f'SELECT * FROM "{table_name}"')
        col_names = [desc[0] for desc in cur.description]
        features: list[dict[str, Any]] = []
        for rec in cur.fetchall():
            props: dict[str, Any] = {}
            geom_coords: list[float] | None = None
            for col, val in zip(col_names, rec):
                if col == geom_col:
                    geom_coords = _decode_gpkg_point(val)
                elif col.lower() != "fid":
                    props[col] = _sanitize_json_value(val)
            if geom_coords is None and "orig_lon" in props and "orig_lat" in props:
                lon, lat = props["orig_lon"], props["orig_lat"]
                if isinstance(lon, (int, float)) and isinstance(lat, (int, float)):
                    geom_coords = [float(lon), float(lat)]
            if geom_coords is not None:
                features.append(
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": geom_coords},
                        "properties": props,
                    }
                )
        return {
            "type": "FeatureCollection",
            "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
            "features": features,
        }
    except sqlite3.Error as exc:
        logger.error("Failed reading GeoPackage layer: %s", exc)
        raise DatasetMissingError("Spatial dataset could not be read.") from exc
    finally:
        conn.close()


@lru_cache(maxsize=4)
def _load_study_areas_yaml(config_path_str: str) -> dict[str, dict[str, Any]]:
    path = Path(config_path_str)
    if not path.exists():
        raise DatasetMissingError("Study areas configuration file is missing.")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return dict(raw.get("study_areas", {}))


@lru_cache(maxsize=64)
def _read_json_cached(path_str: str) -> dict[str, Any]:
    path = Path(path_str)
    if not path.exists():
        raise DatasetMissingError("Required processed summary JSON is missing.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        logger.error("Malformed JSON in %s: %s", path.name, exc)
        raise DatasetMissingError("Processed summary JSON is malformed.") from exc
    return _sanitize_json_value(data)


class DataService:
    """Centralized read-only service over Phase 2–5 processed outputs."""

    def __init__(self, data_dir: Path | None = None, study_areas_config: Path | None = None) -> None:
        self.data_dir = data_dir or settings.DATA_DIR
        self.study_areas_config = study_areas_config or settings.STUDY_AREAS_CONFIG

    def _get_area_configs(self) -> dict[str, dict[str, Any]]:
        return _load_study_areas_yaml(str(self.study_areas_config))

    def _require_active_area(self, area_id: str) -> dict[str, Any]:
        areas = self._get_area_configs()
        if area_id not in areas:
            raise AreaNotFoundError(f"Study area '{area_id}' is not configured.")
        cfg = areas[area_id]
        if cfg.get("collection_status") == "pending_boundary":
            raise AreaPendingError(
                f"Study area '{area_id}' has status 'pending_boundary' and no verified boundary or outputs."
            )
        return cfg

    def check_availability(self, area_id: str) -> DatasetAvailability:
        d = self.data_dir / "processed"
        return DatasetAvailability(
            boundaries=(d / "boundaries" / f"{area_id}.geojson").exists(),
            accessibility=(d / "accessibility" / f"{area_id}_accessibility_summary.json").exists(),
            walkability=(d / "walkability" / f"{area_id}_walkability_summary.json").exists(),
            equity=(d / "equity" / f"{area_id}_equity_summary.json").exists(),
            isochrones=(d / "isochrones" / f"{area_id}_isochrones.geojson").exists(),
        )

    def get_health_datasets_status(self) -> tuple[bool, list[str], list[str]]:
        areas = self._get_area_configs()
        ready: list[str] = []
        missing: list[str] = []
        for area_id, cfg in areas.items():
            if cfg.get("collection_status") == "pending_boundary":
                continue
            avail = self.check_availability(area_id)
            if all([avail.boundaries, avail.accessibility, avail.walkability, avail.equity, avail.isochrones]):
                ready.append(area_id)
            else:
                for field_name, ok in avail.model_dump().items():
                    if not ok:
                        missing.append(f"{area_id}:{field_name}")
        return len(missing) == 0 and len(ready) > 0, ready, missing

    def list_areas(self) -> list[AreaSummary]:
        areas = self._get_area_configs()
        out: list[AreaSummary] = []
        for area_id, cfg in areas.items():
            is_active = cfg.get("collection_status") != "pending_boundary"
            avail = self.check_availability(area_id)
            area_sqkm: float | None = None
            meta_path = self.data_dir / "processed" / "boundaries" / f"{area_id}_metadata.json"
            if is_active and meta_path.exists():
                meta = _read_json_cached(str(meta_path))
                area_sqkm = meta.get("area_sqkm")
            out.append(
                AreaSummary(
                    area_id=area_id,
                    name=cfg["name"],
                    arabic_name=cfg.get("arabic_name", ""),
                    governorate=cfg["governorate"],
                    country=cfg.get("country", "Egypt"),
                    admin_level=cfg["admin_level"],
                    admin_definition=cfg.get("admin_definition", ""),
                    source_pcodes=list(cfg.get("source_pcodes", [])),
                    boundary_status=cfg.get("collection_status", "unknown"),
                    is_active=is_active,
                    area_sqkm=area_sqkm,
                    data_availability=avail,
                )
            )
        return out

    def build_warnings(self, area_id: str) -> list[DataQualityWarning]:
        warnings: list[DataQualityWarning] = []
        eq_path = self.data_dir / "processed" / "equity" / f"{area_id}_equity_summary.json"
        walk_path = self.data_dir / "processed" / "walkability" / f"{area_id}_walkability_summary.json"
        iso_path = self.data_dir / "processed" / "isochrones" / f"{area_id}_isochrone_summary.json"
        snap_path = self.data_dir / "reports" / "phase3" / f"{area_id}_snapping_report.json"

        # Population warnings
        if eq_path.exists():
            eq = _read_json_cached(str(eq_path))
            pv = eq.get("population_validation", {})
            pa = eq.get("population_allocation", {})
            em = eq.get("equity_metrics", {})
            warnings.append(
                DataQualityWarning(
                    code="POPULATION_MODELED_2020",
                    severity="warning",
                    message=(
                        f"Population counts use WorldPop {pv.get('reference_year', 2020)} Constrained modeled estimates "
                        "(not 2026 CAPMAS census counts); no CAPMAS/GHSL cross-source validation has been performed."
                    ),
                    affected_area=area_id,
                    affected_metric="equity",
                )
            )
            unassigned_pct = pa.get("unassigned_population_pct", pa.get("unassigned_pct"))
            if unassigned_pct is not None:
                warnings.append(
                    DataQualityWarning(
                        code="VORONOI_UNASSIGNED_POPULATION",
                        severity="info",
                        message=(
                            f"Area-weighted Voronoi allocation leaves {unassigned_pct}% of boundary population "
                            "unassigned in unsnapped origin catchments (excluded from valid-origin denominator)."
                        ),
                        affected_area=area_id,
                        affected_metric="allocated_population",
                    )
                )
            zero_pct = em.get("underserved_scenarios", {}).get("zero_access_15m", {}).get("pct_of_valid_population")
            if area_id == "obour_city":
                warnings.append(
                    DataQualityWarning(
                        code="OBOUR_QISM_SCOPE_AND_OSM_SPARSITY",
                        severity="high",
                        message=(
                            f"Obour City covers administrative Qism EG1413 only (not full NUCA boundary, which is pending_boundary) "
                            f"with sparse OSM POIs (19 POIs, 3/5 categories, {zero_pct}% zero mapped 15m access). "
                            "Missing OSM POIs do not prove real-world service absence."
                        ),
                        affected_area=area_id,
                        affected_metric="accessibility,walkability,equity",
                    )
                )

        # Walkability & OSM warnings
        if walk_path.exists():
            wk = _read_json_cached(str(walk_path))
            infra = wk.get("infrastructure_diagnostic", {})
            warnings.append(
                DataQualityWarning(
                    code="OSM_SIDEWALK_TAGS_MISSING",
                    severity="warning",
                    message=(
                        f"Pedestrian infrastructure is excluded from composite score: sidewalk observed on "
                        f"{infra.get('sidewalk_observed_pct', 0.0)}% and surface on {infra.get('surface_observed_pct', 0.0)}% "
                        "of physical edges. Missing OSM tags do not mean infrastructure is absent."
                    ),
                    affected_area=area_id,
                    affected_metric="walkability_score",
                )
            )

        # Snap & Isochrone methodology warnings
        if snap_path.exists():
            sn = _read_json_cached(str(snap_path))
            unsnapped = sn.get("unsnapped_pois", 0)
            if unsnapped:
                warnings.append(
                    DataQualityWarning(
                        code="UNSNAPPED_POIS_EXCLUDED",
                        severity="info",
                        message=(
                            f"{unsnapped} POIs exceeded max snapping distance (100m) and were retained in metadata "
                            "but excluded from network routing. Euclidean snapping does not verify physical barriers."
                        ),
                        affected_area=area_id,
                        affected_metric="accessibility",
                    )
                )

        if iso_path.exists():
            iso = _read_json_cached(str(iso_path))
            if iso.get("was_sampled"):
                warnings.append(
                    DataQualityWarning(
                        code="ISOCHRONE_ORIGIN_SAMPLE",
                        severity="info",
                        message=(
                            f"Isochrone polygons are generated for a deterministic spatial sample of "
                            f"{iso.get('origins_processed')} of {iso.get('total_valid_origins')} valid origins "
                            "using 35m buffered network corridors."
                        ),
                        affected_area=area_id,
                        affected_metric="isochrones",
                    )
                )
        return warnings

    def get_walkability(self, area_id: str) -> WalkabilityResponse:
        self._require_active_area(area_id)
        wk = _read_json_cached(str(self.data_dir / "processed" / "walkability" / f"{area_id}_walkability_summary.json"))
        return WalkabilityResponse(
            area_id=area_id,
            name=wk["name"],
            governorate=wk["governorate"],
            total_origins=wk["total_origins"],
            complete_score_origins=wk["complete_score_origins"],
            incomplete_score_origins=wk["incomplete_score_origins"],
            score_completeness_pct=wk["score_completeness_pct"],
            mean_walkability_score=wk.get("mean_walkability_score"),
            median_walkability_score=wk.get("median_walkability_score"),
            std_walkability_score=wk.get("std_walkability_score"),
            min_walkability_score=wk.get("min_walkability_score"),
            max_walkability_score=wk.get("max_walkability_score"),
            dimension_averages=wk["dimension_averages"],
            classification_distribution=wk["classification_distribution"],
            dimension_weights={"accessibility": 0.40, "connectivity": 0.20, "service_diversity": 0.20, "network_density": 0.20},
            infrastructure_excluded_from_composite=True,
            infrastructure_diagnostic=wk.get("infrastructure_diagnostic", {}),
            warnings=self.build_warnings(area_id),
        )

    def get_accessibility(self, area_id: str) -> AccessibilityResponse:
        cfg = self._require_active_area(area_id)
        acc = _read_json_cached(str(self.data_dir / "processed" / "accessibility" / f"{area_id}_accessibility_summary.json"))
        snap_path = self.data_dir / "reports" / "phase3" / f"{area_id}_snapping_report.json"
        snap = _read_json_cached(str(snap_path)) if snap_path.exists() else {}
        return AccessibilityResponse(
            area_id=area_id,
            name=cfg["name"],
            walking_speed_kmh=acc["walking_speed_kmh"],
            thresholds_min=acc["thresholds_min"],
            total_origins=acc["total_origins"],
            valid_origins=acc["valid_origins"],
            origins_with_no_reachable_services=acc["origins_with_no_reachable_services"],
            avg_reachable_pois_cumulative=acc["avg_reachable_pois"],
            by_category=acc["by_category"],
            sensitivity_excluding_duplicate_candidates=acc.get("sensitivity_excluding_duplicate_candidates"),
            poi_snapping_summary={
                "total_pois": snap.get("total_pois"),
                "snapped_pois": snap.get("snapped_pois"),
                "unsnapped_pois": snap.get("unsnapped_pois"),
                "mean_snap_distance_m": snap.get("mean_snap_distance_m"),
            },
            warnings=self.build_warnings(area_id),
        )

    def get_equity(self, area_id: str) -> EquityResponse:
        self._require_active_area(area_id)
        eq = _read_json_cached(str(self.data_dir / "processed" / "equity" / f"{area_id}_equity_summary.json"))
        pv = eq["population_validation"]
        pa = eq["population_allocation"]
        em = eq["equity_metrics"]
        ws = em["walkability_score_comparison"]
        ineq = em["inequality"]
        theil = ineq["theil_accessibility_score"]
        under = em["underserved_scenarios"]
        zero_sc = under.get("zero_access_15m", {})
        low_sc = under.get("low_accessibility_score", {})

        return EquityResponse(
            area_id=area_id,
            name=eq["name"],
            admin_definition=eq["admin_definition"],
            population_source=str(pv.get("source_id", "worldpop_2020_constrained")),
            population_reference_year=int(pv.get("reference_year", 2020)),
            total_boundary_population=pa["total_boundary_population"],
            valid_allocated_population=pa["allocated_to_valid_origins"],
            unassigned_population=pa["unassigned_population"],
            unassigned_population_pct=pa["unassigned_pct"],
            population_weighted_walkability_score=ws.get("population_weighted_mean"),
            unweighted_origin_walkability_score=ws.get("unweighted_origin_mean"),
            score_population_coverage_pct=ws["score_population_coverage_pct"],
            population_weighted_accessibility_score=em.get("population_weighted_accessibility_score"),
            population_weighted_reachable_pois=em["population_weighted_reachable_pois"],
            population_coverage=em["population_coverage"],
            gini_accessibility_score=ineq.get("gini_accessibility_score"),
            gini_reachable_pois_15m=ineq.get("gini_reachable_pois_15m"),
            standard_theil_t=theil.get("theil_t"),
            theil_positive_access_only=theil.get("theil_positive_access_only"),
            zero_access_population=zero_sc.get("underserved_population", 0.0),
            zero_access_population_pct=zero_sc.get("pct_of_valid_population", theil.get("zero_value_pop_pct", 0.0)),
            low_accessibility_population=low_sc.get("underserved_population"),
            low_accessibility_population_pct=low_sc.get("pct_of_valid_population"),
            atkinson_eps_0_5=ineq.get("atkinson_eps_0_5"),
            atkinson_eps_1_0=ineq.get("atkinson_eps_1_0"),
            quantile_gap_accessibility_20pct=ineq.get("quantile_gap_accessibility_20pct", {}),
            underserved_scenarios=under,
            warnings=self.build_warnings(area_id),
        )

    def list_layers(self, area_id: str) -> list[SpatialLayerMetadata]:
        self._require_active_area(area_id)
        layers: list[SpatialLayerMetadata] = []
        for layer_name, spec in LAYER_SPECS.items():
            file_path = self.data_dir / spec["rel_pattern"].format(area_id=area_id)
            available = file_path.exists()
            layers.append(
                SpatialLayerMetadata(
                    layer_name=layer_name,
                    description=spec["description"],
                    geometry_type=spec["geometry_type"],
                    crs="EPSG:4326",
                    feature_count=None,
                    available=available,
                )
            )
        return layers

    def get_layer_geojson(self, area_id: str, layer_name: str) -> dict[str, Any]:
        self._require_active_area(area_id)
        if layer_name not in LAYER_SPECS:
            raise LayerNotFoundError(
                f"Unknown spatial layer '{layer_name}'. Valid layers: {sorted(LAYER_SPECS.keys())}"
            )
        spec = LAYER_SPECS[layer_name]
        file_path = (self.data_dir / spec["rel_pattern"].format(area_id=area_id)).resolve()
        data_root = self.data_dir.resolve()
        if not str(file_path).startswith(str(data_root)):
            raise LayerNotFoundError("Invalid layer path.")
        if not file_path.exists():
            raise DatasetMissingError(f"Spatial layer '{layer_name}' is missing for area '{area_id}'.")

        if spec["format"] == "geojson":
            return _sanitize_json_value(json.loads(file_path.read_text(encoding="utf-8")))
        return _read_gpkg_as_geojson(file_path)

    def get_area_overview(self, area_id: str) -> AreaOverviewResponse:
        self._require_active_area(area_id)
        area_summary = next(a for a in self.list_areas() if a.area_id == area_id)
        wk = self.get_walkability(area_id)
        acc = self.get_accessibility(area_id)
        eq = self.get_equity(area_id)
        layers = self.list_layers(area_id)
        return AreaOverviewResponse(
            area=area_summary,
            walkability={
                "mean_walkability_score": wk.mean_walkability_score,
                "median_walkability_score": wk.median_walkability_score,
                "dimension_averages": wk.dimension_averages,
                "score_completeness_pct": wk.score_completeness_pct,
                "classification_distribution": wk.classification_distribution,
            },
            accessibility={
                "walking_speed_kmh": acc.walking_speed_kmh,
                "avg_reachable_pois_cumulative": acc.avg_reachable_pois_cumulative,
                "valid_origins": acc.valid_origins,
                "origins_with_no_reachable_services": acc.origins_with_no_reachable_services,
            },
            population={
                "source": eq.population_source,
                "reference_year": eq.population_reference_year,
                "total_boundary_population": eq.total_boundary_population,
                "valid_allocated_population": eq.valid_allocated_population,
                "unassigned_population": eq.unassigned_population,
                "unassigned_population_pct": eq.unassigned_population_pct,
            },
            equity={
                "population_weighted_walkability_score": eq.population_weighted_walkability_score,
                "population_weighted_accessibility_score": eq.population_weighted_accessibility_score,
                "gini_accessibility_score": eq.gini_accessibility_score,
                "standard_theil_t": eq.standard_theil_t,
                "theil_positive_access_only": eq.theil_positive_access_only,
                "zero_access_population_pct": eq.zero_access_population_pct,
                "low_accessibility_population_pct": eq.low_accessibility_population_pct,
            },
            available_layers=layers,
            warnings=eq.warnings,
        )


@lru_cache(maxsize=1)
def get_data_service() -> DataService:
    """Return a cached DataService instance for FastAPI dependency injection."""
    return DataService()
