"""Phase 8.3 — Spatially aware validation design for upcoming clustering.

This module is a **design + reusable-utility** layer. It does **not** train,
fit, or evaluate any clustering model, and it does **not** modify the Phase 8.1
feature matrices or any Phase 2–5 dataset.

The project documents very strong spatial autocorrelation in the deterministic
`walkability_score` (Moran's I kNN k=8: nasr_city 0.852, obour_city 0.688,
heliopolis 0.550 — see :data:`MORAN_I_REFERENCE`). Those values describe the
*previous* Walkability score, **not** every individual feature, and they are
recorded here as documented evidence, not recomputed.

Because geographically adjacent origins are strongly dependent, ordinary
random origin-level splitting would leak information across validation
subsets. This module therefore provides:

- a spatial **block assignment** utility (metric grid cells);
- a deterministic **spatial fold** construction that assigns whole blocks to
  folds (so adjacent origins never straddle a fold boundary);
- **fold feasibility diagnostics** that evaluate several candidate block sizes
  rather than arbitrarily choosing one;
- **repeated spatial block subsampling** for stability experiments;
- **label-invariant** clustering comparison utilities (ARI / NMI) that operate
  on the intersection of origin sets;
- explicit **leakage-prevention assertions**.

Scope guardrails (Phase 8.3):

- No clustering model is fit; no synthetic labels; no fitted preprocessing.
- Missing coordinates are reported and excluded from block assignment; they are
  never imputed.
- The two feature profiles (dimension / indicator) remain independent.
- Study-area allowlisting is enforced *before* any filesystem access.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from geospatial.clustering.feature_matrix import (
    ORIGIN_ID,
    assert_allowed_area,
)
from geospatial.config.loader import get_project_root

# ---------------------------------------------------------------------------
# Coordinate / CRS assumptions
# ---------------------------------------------------------------------------
#: Project-wide metric CRS (WGS 84 / UTM zone 36N) — from ``study_areas.yaml``.
METRIC_CRS: str = "EPSG:32636"

#: Project-wide storage CRS. Phase 8.1 ``orig_lon``/``orig_lat`` are stored here.
STORAGE_CRS: str = "EPSG:4326"

#: Longitude / latitude column names as written by Phase 2 origins and Phase 8.1.
LONGITUDE_COLUMN: str = "orig_lon"
LATITUDE_COLUMN: str = "orig_lat"

#: Derived metric-coordinate column names (metres, EPSG:32636).
METRIC_X_COLUMN: str = "x_metric_m"
METRIC_Y_COLUMN: str = "y_metric_m"

#: Spatial block and fold identifier column names.
BLOCK_ID_COLUMN: str = "spatial_block_id"
FOLD_ID_COLUMN: str = "spatial_fold_id"

#: Documented origin grid spacing (``accessibility.yaml`` -> ``origins.grid_spacing_m``).
#: A block smaller than the origin spacing cannot improve spatial separation.
ORIGIN_GRID_SPACING_M: float = 250.0

#: Documented spatial-dependence evidence (Phase 8.0 audit). These describe the
#: deterministic ``walkability_score`` (kNN k=8), NOT individual features, and
#: are **not** recomputed here.
MORAN_I_REFERENCE: dict[str, float] = {
    "nasr_city": 0.852,
    "obour_city": 0.688,
    "heliopolis": 0.550,
}

#: Documented per-area eligible-origin counts (Phase 8.1 / 8.2 outputs). Recorded
#: as reference context only; feasibility is always recomputed from coordinates.
DOCUMENTED_ELIGIBLE_ORIGINS: dict[str, int] = {
    "heliopolis": 140,
    "nasr_city": 1045,
    "obour_city": 217,
}

#: Human-readable legend for how a statement was established.
EVIDENCE_KINDS: tuple[str, ...] = (
    "verified_by_source_inspection",
    "from_existing_report",
    "design_recommendation",
    "requires_manual_runtime_verification",
)

# ---------------------------------------------------------------------------
# Phase 8.1 eligible / per-profile cohort resolution
# ---------------------------------------------------------------------------
#: Phase 8.1 metadata columns describing eligibility and per-profile inclusion.
ELIGIBILITY_STATUS_COLUMN: str = "eligibility_status"
ELIGIBLE_STATUS_VALUE: str = "eligible"
DIMENSION_INCLUSION_COLUMN: str = "included_in_dimension_matrix"
INDICATOR_INCLUSION_COLUMN: str = "included_in_indicator_matrix"

#: The two Phase 8.1 feature profiles, kept strictly separate (values match
#: ``feature_quality`` so the whole package speaks one profile vocabulary).
PROFILE_DIMENSION: str = "dimension"
PROFILE_INDICATOR: str = "indicator"

#: Profile key -> the metadata column marking inclusion in that profile's matrix.
PROFILE_INCLUSION_COLUMNS: dict[str, str] = {
    PROFILE_DIMENSION: DIMENSION_INCLUSION_COLUMN,
    PROFILE_INDICATOR: INDICATOR_INCLUSION_COLUMN,
}

#: Human-readable profile labels used inside the diagnostics payloads.
PROFILE_LABELS: dict[str, str] = {
    PROFILE_DIMENSION: "dimension_level",
    PROFILE_INDICATOR: "indicator_level",
}

#: Columns required to resolve a Phase 8.1 eligible/profile cohort. If any is
#: absent, Phase 8.3 refuses to proceed rather than falling back to *all* origins.
COHORT_REQUIRED_COLUMNS: tuple[str, ...] = (
    ORIGIN_ID,
    LONGITUDE_COLUMN,
    LATITUDE_COLUMN,
    ELIGIBILITY_STATUS_COLUMN,
    DIMENSION_INCLUSION_COLUMN,
    INDICATOR_INCLUSION_COLUMN,
)

#: Reference separation used to normalise the observed inter-fold gap. Two origin
#: grid cells (2 x 250 m) is the smallest walking-relevant separation we are
#: willing to treat as "fully separated"; it is a documented design choice, not a
#: mandated exclusion distance, and it is never enforced by dropping origins.
SEPARATION_REFERENCE_M: float = 2.0 * ORIGIN_GRID_SPACING_M

#: Weights for the transparent Phase 8.3 configuration score (they sum to 1.0).
#: Each component is documented in :func:`_score_configuration`.
RECOMMENDATION_WEIGHTS: dict[str, float] = {
    "fold_utilization": 0.20,
    "fold_balance": 0.25,
    "block_coarseness": 0.25,
    "fold_separation": 0.20,
    "sample_size_adequacy": 0.10,
}

#: Documented, evidence-based *candidate* spatial-gap values (metres) for the
#: optional train/validation separation buffer (Phase 8.3.1). They are candidates
#: for review and are never applied automatically. Justification (verified by
#: source inspection):
#:
#: * ``0``   — gap not enforced (default; legacy Phase 8.3 behaviour).
#: * ``250`` — one origin grid cell (``accessibility.yaml`` ->
#:             ``origins.grid_spacing_m`` = 250 m). Below this, "separation" is
#:             indistinguishable from ordinary nearest-neighbour spacing.
#: * ``500`` — the local analysis buffer radius (``walkability.yaml`` ->
#:             ``local_buffer_radius_m`` = 500 m), i.e. two grid cells: the same
#:             500 m neighbourhood every local feature describes.
#:
#: The project has no directly measured autocorrelation range for the *features*
#: themselves — the documented Moran's I (:data:`MORAN_I_REFERENCE`) describes only
#: the composite ``walkability_score`` — so no single value is authoritative.
#: Enforcement is therefore opt-in and the limitation is reported
#: (:func:`_separation_limitations`).
SPATIAL_GAP_CANDIDATES_M: tuple[int, ...] = (0, 250, 500)


class SpatialValidationError(ValueError):
    """Base class for Phase 8.3 spatial-validation failures."""


class MissingCoordinateError(SpatialValidationError):
    """Raised when required coordinate columns are absent or non-numeric."""


class CohortResolutionError(SpatialValidationError):
    """Raised when the Phase 8.1 eligible/profile cohort cannot be resolved.

    In particular this is raised instead of silently substituting *all* metadata
    origins when the eligibility / profile-inclusion columns are unavailable.
    """


class InsufficientBlocksError(SpatialValidationError):
    """Raised when there are too few spatial blocks for the requested folds."""


class FoldAssignmentError(SpatialValidationError):
    """Raised when a fold assignment violates a leakage-prevention invariant."""


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class SpatialValidationConfig:
    """Documented, configurable settings for the Phase 8.3 spatial design.

    ``candidate_block_sizes_m`` are *design alternatives* to be evaluated, not a
    hard-coded answer. The final recommendation is derived per area from the
    actual coordinate extent, origin spacing and sample size.
    """

    metric_crs: str = METRIC_CRS
    storage_crs: str = STORAGE_CRS

    # --- Candidate spatial block sizes (metres) ----------------------------
    candidate_block_sizes_m: tuple[int, ...] = (250, 500, 750, 1000, 2000)

    # --- Fold design -------------------------------------------------------
    min_folds: int = 2
    max_folds: int = 10
    min_origins_per_fold: int = 20
    min_blocks_per_fold: int = 1

    # --- Spatial separation (Phase 8.3.1) ---------------------------------
    #: Optional minimum train/validation spatial gap (metres). ``0`` (the default)
    #: preserves the legacy Phase 8.3 behaviour exactly: no origin is ever excluded
    #: from a training partition, so the eligible cohort is unchanged. A value
    #: ``> 0`` *enforces* the gap by **excluding** (never moving, never imputing)
    #: training origins that lie within the gap of the held-out validation fold;
    #: those origins are dropped from that fold's training partition only.
    #: See :data:`SPATIAL_GAP_CANDIDATES_M` for the evidence-based candidate
    #: values and their limitations.
    spatial_gap_min_m: float = 0.0

    #: Minimum fraction of candidate training origins that must survive the
    #: spatial-gap exclusion for a configuration to remain feasible (consulted
    #: only when ``spatial_gap_min_m > 0``). Guards against "achieving" separation
    #: by discarding an unreasonable proportion of the study area.
    min_retained_training_fraction: float = 0.5

    # --- Repeated spatial subsampling -------------------------------------
    bootstrap_repeats: int = 20
    bootstrap_subset_fraction: float = 0.6

    # --- Determinism -------------------------------------------------------
    random_seed: int = 20260101

    def as_dict(self) -> dict[str, Any]:
        """Return the configuration as a plain mapping (for JSON summaries)."""
        return asdict(self)


DEFAULT_SPATIAL_CONFIG = SpatialValidationConfig()


# ---------------------------------------------------------------------------
# Path / loading helpers
# ---------------------------------------------------------------------------
def resolve_origin_metadata_path(area_id: str, root: Path | None = None) -> Path:
    """Return the Phase 8.1 metadata CSV path for one area (no I/O).

    Rejects any area outside the Phase 8.1 allowlist *before* touching disk.
    """
    assert_allowed_area(area_id)
    base = (root or get_project_root()) / "data" / "processed" / "ml"
    return base / f"{area_id}_feature_metadata.csv"


def resolve_validation_output_dir(root: Path | None = None) -> Path:
    """Return the Phase 8.3 diagnostics output directory (no I/O)."""
    return (root or get_project_root()) / "data" / "processed" / "ml" / "spatial_validation"


def load_origin_coordinates(area_id: str, root: Path | None = None) -> pd.DataFrame:
    """Load ``origin_id``, ``orig_lon``, ``orig_lat`` for one area.

    Coordinates are returned in :data:`STORAGE_CRS` (EPSG:4326) exactly as
    stored; no reprojection, rounding or imputation is performed here.
    """
    assert_allowed_area(area_id)
    path = resolve_origin_metadata_path(area_id, root)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing Phase 8.1 feature metadata for {area_id}: {path}"
        )

    df = pd.read_csv(path)
    required = [ORIGIN_ID, LONGITUDE_COLUMN, LATITUDE_COLUMN]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise MissingCoordinateError(
            f"{area_id}: feature metadata is missing coordinate column(s) {missing}. "
            f"Present columns: {list(df.columns)}"
        )
    for col in (LONGITUDE_COLUMN, LATITUDE_COLUMN):
        if not pd.api.types.is_numeric_dtype(df[col]):
            raise MissingCoordinateError(
                f"{area_id}: coordinate column '{col}' is not numeric "
                f"(dtype={df[col].dtype})."
            )
    out = df.loc[:, [ORIGIN_ID, LONGITUDE_COLUMN, LATITUDE_COLUMN]].copy()
    return out.sort_values(ORIGIN_ID).reset_index(drop=True)


def split_valid_coordinates(
    coords: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split coordinates into (valid, excluded) rows.

    Missing or non-finite coordinates are **excluded** from block assignment and
    returned separately so callers can report them. They are never imputed,
    dropped silently, or assigned to an arbitrary block.
    """
    lon = pd.to_numeric(coords[LONGITUDE_COLUMN], errors="coerce")
    lat = pd.to_numeric(coords[LATITUDE_COLUMN], errors="coerce")
    valid_mask = lon.notna() & lat.notna() & np.isfinite(lon) & np.isfinite(lat)
    return coords.loc[valid_mask].reset_index(drop=True), coords.loc[~valid_mask].reset_index(drop=True)


def reproject_to_metric(
    coords: pd.DataFrame,
    storage_crs: str = STORAGE_CRS,
    metric_crs: str = METRIC_CRS,
) -> pd.DataFrame:
    """Reproject lon/lat coordinates to the project metric CRS.

    Metric distances must never be computed directly from lon/lat degrees, so
    every distance-based operation in this module consumes the outputs of this
    function. Requires geopandas/pyproj (project dependencies).
    """
    import geopandas as gpd  # local import: keeps module import cheap

    valid, _ = split_valid_coordinates(coords)
    if valid.empty:
        out = coords.copy()
        out[METRIC_X_COLUMN] = np.nan
        out[METRIC_Y_COLUMN] = np.nan
        return out

    geometry = gpd.points_from_xy(valid[LONGITUDE_COLUMN], valid[LATITUDE_COLUMN])
    gdf = gpd.GeoDataFrame(valid.copy(), geometry=geometry, crs=storage_crs).to_crs(metric_crs)
    out = coords.copy()
    out.loc[valid.index, METRIC_X_COLUMN] = gdf.geometry.x.to_numpy()
    out.loc[valid.index, METRIC_Y_COLUMN] = gdf.geometry.y.to_numpy()
    return out


def load_origin_coordinates_metric(
    area_id: str,
    root: Path | None = None,
    config: SpatialValidationConfig = DEFAULT_SPATIAL_CONFIG,
) -> pd.DataFrame:
    """Load one area's origins and add metric (EPSG:32636) coordinate columns."""
    coords = load_origin_coordinates(area_id, root)
    return reproject_to_metric(coords, config.storage_crs, config.metric_crs)


# ---------------------------------------------------------------------------
# Phase 8.1 eligible / per-profile cohort loading (Issue: wrong cohort)
# ---------------------------------------------------------------------------
def _coerce_bool_series(series: pd.Series) -> pd.Series:
    """Coerce a metadata inclusion flag to a strict boolean (never all-True)."""
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False).astype(bool)
    text = series.astype("string").str.strip().str.lower()
    return text.isin({"true", "1", "yes"}).fillna(False)


def load_origin_metadata(area_id: str, root: Path | None = None) -> pd.DataFrame:
    """Load the Phase 8.1 metadata table needed to resolve cohorts (no imputation).

    Enforces the allowlist before any disk access and raises
    :class:`CohortResolutionError` if the eligibility / profile-inclusion columns
    are missing or ``origin_id`` is not unique, so Phase 8.3 can never silently
    fall back to the *full* origin inventory.
    """
    assert_allowed_area(area_id)
    path = resolve_origin_metadata_path(area_id, root)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing Phase 8.1 feature metadata for {area_id}: {path}"
        )
    df = pd.read_csv(path)
    missing = [c for c in COHORT_REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise CohortResolutionError(
            f"{area_id}: Phase 8.1 feature metadata is missing cohort column(s) {missing}. "
            f"Phase 8.3 refuses to fall back to the full origin inventory."
        )
    if not df[ORIGIN_ID].is_unique:
        raise CohortResolutionError(
            f"{area_id}: feature metadata contains duplicate origin_id values; joining "
            f"eligible origins to coordinates would double-count rows."
        )
    return df


def profile_cohort_ids(metadata: pd.DataFrame, profile: str) -> set[str]:
    """Return the origin ids included in one Phase 8.1 profile's feature matrix."""
    if profile not in PROFILE_INCLUSION_COLUMNS:
        raise SpatialValidationError(
            f"Unknown profile '{profile}'; expected one of {list(PROFILE_INCLUSION_COLUMNS)}."
        )
    column = PROFILE_INCLUSION_COLUMNS[profile]
    included = _coerce_bool_series(metadata[column])
    return set(metadata.loc[included, ORIGIN_ID])


def cohort_accounting(metadata: pd.DataFrame, profile: str) -> dict[str, Any]:
    """Count total / eligible / profile-included / excluded origins for one profile."""
    total = int(len(metadata))
    eligible_mask = (
        metadata[ELIGIBILITY_STATUS_COLUMN]
        .astype("string")
        .str.strip()
        .str.lower()
        .eq(ELIGIBLE_STATUS_VALUE)
        .fillna(False)
    )
    eligible_ids = set(metadata.loc[eligible_mask, ORIGIN_ID])
    included_ids = profile_cohort_ids(metadata, profile)
    return {
        "profile": profile,
        "profile_label": PROFILE_LABELS[profile],
        "cohort_column": PROFILE_INCLUSION_COLUMNS[profile],
        "total_origins": total,
        "eligible_origins": int(len(eligible_ids)),
        "included_in_profile": int(len(included_ids)),
        "excluded_origins": total - int(len(included_ids)),
        "excluded_not_eligible": total - int(len(eligible_ids)),
    }


def profile_cohort_comparison(metadata: pd.DataFrame) -> dict[str, Any]:
    """Compare the eligible and per-profile cohorts (documents identity, not assumes)."""
    dim_ids = profile_cohort_ids(metadata, PROFILE_DIMENSION)
    ind_ids = profile_cohort_ids(metadata, PROFILE_INDICATOR)
    eligible_mask = (
        metadata[ELIGIBILITY_STATUS_COLUMN]
        .astype("string")
        .str.strip()
        .str.lower()
        .eq(ELIGIBLE_STATUS_VALUE)
        .fillna(False)
    )
    eligible_ids = set(metadata.loc[eligible_mask, ORIGIN_ID])
    return {
        "eligible_origins": len(eligible_ids),
        "dimension_level_included": len(dim_ids),
        "indicator_level_included": len(ind_ids),
        "profiles_have_identical_origin_ids": dim_ids == ind_ids,
        "dimension_only_ids": len(dim_ids - ind_ids),
        "indicator_only_ids": len(ind_ids - dim_ids),
        "eligible_equals_dimension": eligible_ids == dim_ids,
        "eligible_equals_indicator": eligible_ids == ind_ids,
    }


def load_origin_cohort_metric(
    area_id: str,
    profile: str,
    root: Path | None = None,
    config: SpatialValidationConfig = DEFAULT_SPATIAL_CONFIG,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load one area's **eligible/profile** cohort with metric coordinates.

    Returns ``(metric_frame, accounting)`` for origins included in the requested
    Phase 8.1 profile. By Phase 8.1's own gate this is exactly the eligible cohort.
    No origin outside the cohort is re-admitted; missing coordinates are left as
    null (never imputed) and reported separately by the caller. The profile
    cohorts are loaded independently and are never merged.
    """
    metadata = load_origin_metadata(area_id, root)
    included_ids = profile_cohort_ids(metadata, profile)
    cohort = metadata.loc[
        metadata[ORIGIN_ID].isin(included_ids),
        [ORIGIN_ID, LONGITUDE_COLUMN, LATITUDE_COLUMN],
    ].copy()
    for col in (LONGITUDE_COLUMN, LATITUDE_COLUMN):
        if not pd.api.types.is_numeric_dtype(cohort[col]):
            raise MissingCoordinateError(
                f"{area_id}: coordinate column '{col}' is not numeric "
                f"(dtype={cohort[col].dtype})."
            )
    cohort = cohort.sort_values(ORIGIN_ID).reset_index(drop=True)
    if not cohort[ORIGIN_ID].is_unique:
        raise CohortResolutionError(
            f"{area_id}: resolved {profile} cohort contains duplicate origin_id values."
        )
    metric = reproject_to_metric(cohort, config.storage_crs, config.metric_crs)
    accounting = cohort_accounting(metadata, profile)
    return metric, accounting


# ---------------------------------------------------------------------------
# Spatial block assignment (pure, no geopandas)
# ---------------------------------------------------------------------------
def _validate_block_size(block_size_m: float) -> float:
    if not math.isfinite(block_size_m) or block_size_m <= 0:
        raise SpatialValidationError(
            f"Block size must be a positive, finite number of metres, got {block_size_m!r}."
        )
    return float(block_size_m)


def assign_spatial_blocks(
    coords_metric: pd.DataFrame,
    block_size_m: float,
    *,
    x_col: str = METRIC_X_COLUMN,
    y_col: str = METRIC_Y_COLUMN,
    block_col: str = BLOCK_ID_COLUMN,
) -> pd.DataFrame:
    """Assign each origin to a square spatial block on the metric grid.

    The grid origin is the CRS false origin, so blocks are reproducible and
    independent of sample composition. Origins sharing a block are geographically
    close; the block, not the origin, is the atomic unit of the fold design.

    Rows with missing/non-finite metric coordinates keep a null block id (they
    must be excluded upstream and are never silently bucketed).
    """
    _validate_block_size(block_size_m)
    if x_col not in coords_metric.columns or y_col not in coords_metric.columns:
        raise MissingCoordinateError(
            f"Metric coordinate columns '{x_col}'/'{y_col}' are required; "
            f"present columns: {list(coords_metric.columns)}"
        )

    x = pd.to_numeric(coords_metric[x_col], errors="coerce").to_numpy(dtype="float64")
    y = pd.to_numeric(coords_metric[y_col], errors="coerce").to_numpy(dtype="float64")
    finite = np.isfinite(x) & np.isfinite(y)

    block_ids = np.full(len(coords_metric), None, dtype=object)
    if finite.any():
        ix = np.floor(x[finite] / block_size_m).astype("int64")
        iy = np.floor(y[finite] / block_size_m).astype("int64")
        block_ids[finite] = np.array([f"bx{a}_by{b}" for a, b in zip(ix, iy)], dtype=object)

    out = coords_metric.copy()
    out[block_col] = block_ids
    return out


# ---------------------------------------------------------------------------
# Spatial fold construction
# ---------------------------------------------------------------------------
def _serpentine_block_order(blocks: pd.DataFrame, block_size_m: float) -> list[str]:
    """Return a deterministic, spatially contiguous ordering of block ids.

    Blocks are grouped into horizontal bands of height ``block_size_m`` and
    ordered left-to-right on even bands and right-to-left on odd bands
    (a serpentine path). Contiguous spans along this path form geographically
    compact fold regions.
    """
    stats = blocks.groupby(BLOCK_ID_COLUMN, dropna=True).agg(
        cx=(METRIC_X_COLUMN, "mean"),
        cy=(METRIC_Y_COLUMN, "mean"),
    )
    band = np.floor(stats["cy"].to_numpy(dtype="float64") / block_size_m).astype("int64")
    stats = stats.assign(_band=band)
    ordered: list[str] = []
    for band_id, group in stats.groupby("_band", sort=True):
        ascending = (int(band_id) % 2) == 0
        ordered.extend(group.sort_values("cx", ascending=ascending).index.tolist())
    return ordered


def _fold_separation_metrics(
    assigned: pd.DataFrame,
    *,
    fold_col: str = FOLD_ID_COLUMN,
    x_col: str = METRIC_X_COLUMN,
    y_col: str = METRIC_Y_COLUMN,
) -> dict[str, float | None]:
    """Describe the geographic gap between folds (metres). Descriptive only.

    Reports, using **actual origin locations** (never representative points):

    - ``min_inter_fold_origin_distance_m`` — the closest cross-fold origin pair,
      i.e. the true minimum distance between the fold point sets. It is dominated
      by the fold *boundary*: whole-block folds are contiguous, so two origins on
      either side of a boundary are always ~one grid cell apart (~250 m). The value
      is therefore structurally near-constant across configurations and cannot, on
      its own, distinguish them.
    - ``mean_inter_fold_nearest_origin_distance_m`` — the mean, over all origins,
      of the distance to the nearest origin in a *different* fold. It is not
      boundary-dominated, so it varies with block size and fold count.
    - ``min_inter_fold_centroid_distance_m`` — the closest pair of fold centroids.
      Reported for context only: a centroid is a representative point, so a large
      centroid gap does **not** imply the fold geometries are actually separated.

    Whole-block assignment keeps blocks intact but does **not** by itself
    guarantee a positive gap between folds; these are evidence to review, not a
    guarantee.
    """
    frame = assigned.dropna(subset=[fold_col, x_col, y_col])
    if frame.empty:
        return {
            "min_inter_fold_origin_distance_m": None,
            "mean_inter_fold_nearest_origin_distance_m": None,
            "min_inter_fold_centroid_distance_m": None,
        }
    folds = frame[fold_col].to_numpy()
    xy = frame[[x_col, y_col]].to_numpy(dtype="float64")
    unique_folds = np.unique(folds)

    min_centroid: float | None = None
    if len(unique_folds) >= 2:
        centroids = np.array(
            [
                [xy[folds == f, 0].mean(), xy[folds == f, 1].mean()]
                for f in unique_folds
            ],
            dtype="float64",
        )
        cdiff = centroids[:, None, :] - centroids[None, :, :]
        cdist = np.sqrt((cdiff ** 2).sum(-1))
        np.fill_diagonal(cdist, np.inf)
        min_centroid = float(cdist.min())

    min_origin: float | None = None
    mean_origin: float | None = None
    if len(xy) >= 2:
        diff = xy[:, None, :] - xy[None, :, :]
        dist = np.sqrt((diff ** 2).sum(-1))
        same_fold = folds[:, None] == folds[None, :]
        dist[same_fold] = np.inf
        per_origin_nearest = dist.min(axis=1)
        min_origin = float(per_origin_nearest.min())
        if np.isfinite(per_origin_nearest).all():
            mean_origin = float(per_origin_nearest.mean())

    return {
        "min_inter_fold_origin_distance_m": min_origin,
        "mean_inter_fold_nearest_origin_distance_m": mean_origin,
        "min_inter_fold_centroid_distance_m": min_centroid,
    }


def build_spatial_folds(
    coords_with_blocks: pd.DataFrame,
    n_folds: int,
    block_size_m: float,
    *,
    block_col: str = BLOCK_ID_COLUMN,
    fold_col: str = FOLD_ID_COLUMN,
    origin_col: str = ORIGIN_ID,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Assign whole spatial blocks to ``n_folds`` folds.

    Blocks (not origins) are the atomic unit: every origin in a block receives
    the same fold, so geographically adjacent origins can never straddle a fold
    boundary. Folds are contiguous spans of the serpentine block order, which
    keeps them spatially separated while remaining deterministic.

    Returns ``(frame_with_fold_column, diagnostics)``.
    """
    if n_folds < 2:
        raise FoldAssignmentError(f"n_folds must be >= 2, got {n_folds}.")
    _validate_block_size(block_size_m)

    working = coords_with_blocks.dropna(subset=[block_col]).copy()
    if working.empty:
        raise InsufficientBlocksError("No origins carry a spatial block id.")

    order = _serpentine_block_order(working, block_size_m)
    n_blocks = len(order)
    if n_folds > n_blocks:
        raise InsufficientBlocksError(
            f"Requested {n_folds} folds but only {n_blocks} spatial block(s) exist "
            f"at block size {block_size_m:g} m."
        )

    # Contiguous chunks over the ordered block list.
    chunks = np.array_split(np.arange(n_blocks), n_folds)
    block_to_fold = {
        order[int(idx)]: fold_i for fold_i, chunk in enumerate(chunks) for idx in chunk
    }

    out = coords_with_blocks.copy()
    out[fold_col] = out[block_col].map(block_to_fold)

    counts = out.groupby(fold_col, dropna=True)[origin_col].count().to_dict()
    block_counts = (
        out.drop_duplicates(subset=[block_col]).dropna(subset=[fold_col])
        .groupby(fold_col, dropna=True)[block_col].count().to_dict()
    )
    block_members = out.dropna(subset=[block_col]).groupby(block_col)[origin_col].count()
    single_origin_blocks = int((block_members == 1).sum())
    multi_origin_blocks = int((block_members > 1).sum())
    separation = _fold_separation_metrics(
        out, fold_col=fold_col, x_col=METRIC_X_COLUMN, y_col=METRIC_Y_COLUMN
    )
    diagnostics = {
        "block_size_m": float(block_size_m),
        "n_folds": int(n_folds),
        "n_blocks": int(n_blocks),
        "origins_per_fold": {int(k): int(v) for k, v in counts.items()},
        "blocks_per_fold": {int(k): int(v) for k, v in block_counts.items()},
        "min_fold_size": int(min(counts.values())) if counts else 0,
        "max_fold_size": int(max(counts.values())) if counts else 0,
        "single_origin_block_count": single_origin_blocks,
        "multi_origin_block_count": multi_origin_blocks,
        "max_origins_per_block": int(block_members.max()) if len(block_members) else 0,
        "mean_origins_per_block": (
            float(block_members.mean()) if len(block_members) else 0.0
        ),
        **separation,
    }
    return out, diagnostics


# ---------------------------------------------------------------------------
# Optional train/validation spatial gap (Phase 8.3.1)
# ---------------------------------------------------------------------------
def _nearest_distances(from_xy: np.ndarray, to_xy: np.ndarray) -> np.ndarray:
    """Return the distance (m) from each ``from_xy`` point to the nearest ``to_xy``.

    Uses the actual origin locations in the metric CRS — never centroids or other
    representative points. Pure NumPy, so it does not require geopandas.
    """
    if from_xy.size == 0 or to_xy.size == 0:
        return np.full(len(from_xy), np.inf)
    diff = from_xy[:, None, :] - to_xy[None, :, :]
    return np.sqrt((diff ** 2).sum(-1)).min(axis=1)


def apply_spatial_gap(
    assigned: pd.DataFrame,
    gap_m: float,
    *,
    block_col: str = BLOCK_ID_COLUMN,
    fold_col: str = FOLD_ID_COLUMN,
    origin_col: str = ORIGIN_ID,
    x_col: str = METRIC_X_COLUMN,
    y_col: str = METRIC_Y_COLUMN,
) -> dict[str, Any]:
    """Apply an optional train/validation spatial gap by *excluding* origins.

    Whole-block fold membership is **never** changed. For each fold held out as
    validation, this reports which *training* origins are dropped from that fold's
    training partition because they lie within ``gap_m`` of a validation origin.
    Origins are excluded from one training partition — never moved to another fold,
    never imputed, never re-labelled. Consequently the same origin can never appear
    in both the training and validation partition of the same fold (fold membership
    is a partition, and training is its complement minus the gap exclusions).

    Parameters
    ----------
    assigned:
        Frame carrying a whole-block fold assignment (``fold_col``) and metric
        coordinates (``x_col``/``y_col``).
    gap_m:
        Requested minimum separation, in metres. ``gap_m <= 0`` disables the gap:
        it is inert and every fold keeps all candidate training origins (legacy
        Phase 8.3 behaviour).

    Returns
    -------
    dict
        ``gap_min_m``, ``applied``, a ``folds`` list with per-fold accounting
        (validation / candidate-training / retained-training / excluded-training
        counts, ``retention_fraction``, and the achieved
        ``retained_min_validation_distance_m`` after exclusion), and summary
        fields ``min_retention_fraction``, ``total_excluded_training_origins``,
        ``max_excluded_fraction``, ``min_retained_validation_distance_m`` and
        ``blocks_split_across_folds``.
    """
    if not math.isfinite(gap_m) or gap_m < 0:
        raise SpatialValidationError(
            f"spatial gap must be a finite, non-negative number of metres, got {gap_m!r}."
        )
    applied = gap_m > 0

    frame = assigned.dropna(subset=[fold_col]).copy()
    fold_values = frame[fold_col].to_numpy()
    xy = frame[[x_col, y_col]].to_numpy(dtype="float64")
    coords_ok = np.isfinite(xy).all(axis=1)

    # Block integrity is a separate property from geographic separation: a block
    # must never straddle folds. Report it as part of the same accounting.
    non_null = frame.dropna(subset=[block_col])
    blocks_split = int(
        (non_null.groupby(block_col)[fold_col].nunique() > 1).sum()
    ) if len(non_null) else 0

    fold_reports: list[dict[str, Any]] = []
    total_excluded = 0
    for fold_id in np.unique(fold_values):
        val_mask = fold_values == fold_id
        train_mask = ~val_mask
        val_xy = xy[val_mask & coords_ok]
        train_idx = np.where(train_mask & coords_ok)[0]
        train_xy = xy[train_idx]

        n_val = int(val_mask.sum())
        n_candidate = int(train_mask.sum())

        nearest = (
            _nearest_distances(train_xy, val_xy)
            if (val_xy.size and train_xy.size)
            else np.full(len(train_xy), np.inf)
        )
        keep = (nearest >= gap_m) if applied else np.ones(len(train_xy), dtype=bool)
        excluded_count = int((~keep).sum())
        total_excluded += excluded_count
        retained_min = (
            float(nearest[keep].min()) if (keep.any() and val_xy.size) else None
        )
        n_retained = int(keep.sum())
        retention = (n_retained / n_candidate) if n_candidate else 0.0
        fold_reports.append(
            {
                "fold_id": int(fold_id),
                "validation_origins": n_val,
                "candidate_training_origins": n_candidate,
                "retained_training_origins": n_retained,
                "excluded_training_origins": excluded_count,
                "retention_fraction": round(retention, 6),
                "retained_min_validation_distance_m": retained_min,
            }
        )

    retentions = [f["retention_fraction"] for f in fold_reports] or [0.0]
    retained_mins = [
        f["retained_min_validation_distance_m"]
        for f in fold_reports
        if f["retained_min_validation_distance_m"] is not None
    ]
    return {
        "gap_min_m": float(gap_m),
        "applied": applied,
        "folds": fold_reports,
        "min_retention_fraction": min(retentions),
        "max_excluded_fraction": round(1.0 - min(retentions), 6),
        "total_excluded_training_origins": total_excluded,
        "min_retained_validation_distance_m": (min(retained_mins) if retained_mins else None),
        "blocks_split_across_folds": blocks_split,
    }


# ---------------------------------------------------------------------------
# Fold feasibility + candidate evaluation
# ---------------------------------------------------------------------------
def evaluate_fold_configurations(
    coords_with_blocks: pd.DataFrame,
    block_size_m: float,
    config: SpatialValidationConfig = DEFAULT_SPATIAL_CONFIG,
    *,
    block_col: str = BLOCK_ID_COLUMN,
    origin_col: str = ORIGIN_ID,
) -> dict[str, Any]:
    """Evaluate candidate fold counts for a single block size.

    A fold count is marked *feasible* only when every fold holds at least
    ``config.min_origins_per_fold`` origins and each fold holds at least
    ``config.min_blocks_per_fold`` block(s). When ``config.spatial_gap_min_m > 0``
    a configuration must additionally retain at least
    ``config.min_retained_training_fraction`` of its candidate training origins
    after the gap exclusion (see :func:`apply_spatial_gap`). Infeasible
    configurations are reported with a reason rather than silently dropped.
    """
    working = coords_with_blocks.dropna(subset=[block_col])
    n_blocks = int(working[block_col].nunique())
    n_origins = int(len(working))

    results: list[dict[str, Any]] = []
    for n_folds in range(config.min_folds, config.max_folds + 1):
        entry: dict[str, Any] = {"n_folds": n_folds}
        if n_folds > n_blocks:
            entry.update(
                feasible=False,
                reason=f"only {n_blocks} block(s) available for {n_folds} folds",
            )
            results.append(entry)
            continue
        assigned, diag = build_spatial_folds(
            working, n_folds, block_size_m, block_col=block_col, origin_col=origin_col
        )
        min_blocks = min(diag["blocks_per_fold"].values()) if diag["blocks_per_fold"] else 0
        feasible = (
            diag["min_fold_size"] >= config.min_origins_per_fold
            and min_blocks >= config.min_blocks_per_fold
        )
        reason = ""
        if not feasible:
            if diag["min_fold_size"] < config.min_origins_per_fold:
                reason = (
                    f"smallest fold has {diag['min_fold_size']} origins "
                    f"(< {config.min_origins_per_fold})"
                )
            elif min_blocks < config.min_blocks_per_fold:
                reason = f"smallest fold has {min_blocks} block(s)"

        gap_info: dict[str, Any] | None = None
        if config.spatial_gap_min_m > 0:
            gap_info = apply_spatial_gap(
                assigned, config.spatial_gap_min_m, block_col=block_col, origin_col=origin_col
            )
            if feasible:
                min_retention = gap_info["min_retention_fraction"]
                if min_retention < config.min_retained_training_fraction:
                    feasible = False
                    reason = (
                        f"spatial gap {config.spatial_gap_min_m:g} m leaves only "
                        f"{min_retention:.3f} of training origins "
                        f"(< {config.min_retained_training_fraction}); folds are not "
                        f"geographically separated without discarding too much data"
                    )

        entry.update(feasible=feasible, reason=reason, diagnostics=diag)
        if gap_info is not None:
            entry["gap"] = gap_info
        results.append(entry)

    feasible_counts = [r["n_folds"] for r in results if r.get("feasible")]
    return {
        "block_size_m": float(block_size_m),
        "n_blocks": n_blocks,
        "n_origins": n_origins,
        "candidate_folds": results,
        "feasible_fold_counts": feasible_counts,
        "max_feasible_folds": max(feasible_counts) if feasible_counts else None,
    }


def evaluate_block_size_candidates(
    coords_metric: pd.DataFrame,
    config: SpatialValidationConfig = DEFAULT_SPATIAL_CONFIG,
) -> dict[str, Any]:
    """Evaluate every candidate block size; derived from the actual coordinates."""
    evaluations: list[dict[str, Any]] = []
    for size in config.candidate_block_sizes_m:
        blocks = assign_spatial_blocks(coords_metric, size)
        evaluations.append(
            evaluate_fold_configurations(blocks, size, config, block_col=BLOCK_ID_COLUMN)
        )
    return {
        "metric_crs": config.metric_crs,
        "candidate_block_sizes_m": list(config.candidate_block_sizes_m),
        "evaluations": evaluations,
    }


def _configuration_metrics(
    block: Mapping[str, Any],
    candidate: Mapping[str, Any],
) -> dict[str, Any]:
    """Collate the reviewable metrics for one feasible (block size, fold) config."""
    diag = candidate["diagnostics"]
    n_blocks = int(diag["n_blocks"])
    fold_sizes = list(diag["origins_per_fold"].values()) or [0]
    single_blocks = int(diag.get("single_origin_block_count", 0))
    single_fraction = (single_blocks / n_blocks) if n_blocks else 0.0
    gap = candidate.get("gap")
    return {
        "block_size_m": float(block["block_size_m"]),
        "n_folds": int(candidate["n_folds"]),
        "n_blocks": n_blocks,
        "n_origins": int(block["n_origins"]),
        "min_fold_size": int(diag["min_fold_size"]),
        "mean_fold_size": float(np.mean(fold_sizes)),
        "origins_per_fold": {int(k): int(v) for k, v in diag["origins_per_fold"].items()},
        "single_origin_block_count": single_blocks,
        "single_origin_block_fraction": round(single_fraction, 6),
        "mean_origins_per_block": diag.get("mean_origins_per_block", 0.0),
        "max_origins_per_block": diag.get("max_origins_per_block", 0),
        "min_inter_fold_origin_distance_m": diag.get("min_inter_fold_origin_distance_m"),
        "mean_inter_fold_nearest_origin_distance_m": diag.get(
            "mean_inter_fold_nearest_origin_distance_m"
        ),
        "min_inter_fold_centroid_distance_m": diag.get("min_inter_fold_centroid_distance_m"),
        "gap_min_m": float(gap["gap_min_m"]) if gap else 0.0,
        "min_retained_training_fraction": (
            float(gap["min_retention_fraction"]) if gap else None
        ),
        "gap_excluded_training_origins": (
            int(gap["total_excluded_training_origins"]) if gap else None
        ),
        "min_retained_validation_distance_m": (
            gap["min_retained_validation_distance_m"] if gap else None
        ),
    }


def _score_configuration(
    metrics: Mapping[str, Any],
    config: SpatialValidationConfig,
) -> tuple[dict[str, float], float]:
    """Score one configuration on documented, reviewable components (weighted sum).

    Components (each normalised to ``[0, 1]``; weights in
    :data:`RECOMMENDATION_WEIGHTS`):

    - ``fold_utilization``  — usable folds over ``max_folds`` (more folds → more
      independent spatial subsets).
    - ``fold_balance``      — ``min_fold_size / mean_fold_size`` (even fold sizes).
    - ``block_coarseness``  — ``1 - single_origin_block_fraction``; penalises the
      degenerate "one origin per block" case that provides no spatial coarsening.
    - ``fold_separation``   — with no enforced gap: the smallest cross-fold origin
      distance over :data:`SEPARATION_REFERENCE_M` (unchanged legacy formula, kept
      for backward compatibility; this is boundary-dominated and near-constant).
      With an enforced gap (``spatial_gap_min_m > 0``): the **minimum fold
      retention** after the gap exclusion, i.e. the fraction of training origins
      that survive — a configuration whose folds are intrinsically intermingled
      scores lower because it must discard more to achieve the same gap.
    - ``sample_size_adequacy`` — mean fold size relative to ``2 *
      min_origins_per_fold`` (stability of the smallest validation subsets).

    The score makes the trade-offs explicit so the choice can be independently
    reviewed; it deliberately does **not** hard-code a winning block size.
    """
    n_folds = int(metrics["n_folds"])
    fold_utilization = min(n_folds / config.max_folds, 1.0) if config.max_folds > 0 else 0.0

    mean_fold = float(metrics["mean_fold_size"])
    fold_balance = (metrics["min_fold_size"] / mean_fold) if mean_fold > 0 else 0.0

    block_coarseness = 1.0 - float(metrics["single_origin_block_fraction"])

    retention = metrics.get("min_retained_training_fraction")
    if config.spatial_gap_min_m > 0 and retention is not None:
        fold_separation = min(max(float(retention), 0.0), 1.0)
    else:
        observed_gap = metrics["min_inter_fold_origin_distance_m"]
        fold_separation = (
            min(float(observed_gap) / SEPARATION_REFERENCE_M, 1.0)
            if (observed_gap is not None and SEPARATION_REFERENCE_M > 0)
            else 0.0
        )

    reference_fold = 2.0 * max(config.min_origins_per_fold, 1)
    sample_size_adequacy = min(mean_fold / reference_fold, 1.0)

    components = {
        "fold_utilization": round(fold_utilization, 6),
        "fold_balance": round(fold_balance, 6),
        "block_coarseness": round(block_coarseness, 6),
        "fold_separation": round(fold_separation, 6),
        "sample_size_adequacy": round(sample_size_adequacy, 6),
    }
    total = sum(RECOMMENDATION_WEIGHTS[k] * components[k] for k in components)
    return components, round(total, 6)


def _separation_limitations(config: SpatialValidationConfig) -> list[str]:
    """Document the spatial-separation caveats that always apply."""
    notes = [
        "Whole-block fold assignment keeps each spatial block intact but does NOT by "
        "itself guarantee a positive geographic gap between folds; the reported "
        "'min_inter_fold_origin_distance_m' is the true closest cross-fold origin "
        "distance and is boundary-dominated (~one origin grid cell), so it is "
        "near-constant across configurations and is not, alone, evidence of separation.",
    ]
    if config.spatial_gap_min_m > 0:
        notes.append(
            f"A spatial gap of {config.spatial_gap_min_m:g} m is ENFORCED by excluding "
            "(never moving or imputing) training origins within that distance of each "
            "held-out validation fold; per-fold retained and excluded counts are reported. "
            "The gap value is a documented design choice, not a measured autocorrelation "
            "range for the features, so it remains a reviewable assumption."
        )
        notes.append(
            "No single spatial-gap value is authoritative: the project documents a "
            "Moran's I only for the composite walkability_score, not for individual "
            "features, so enforcement stays opt-in (default 0)."
        )
    else:
        notes.append(
            "No spatial gap is enforced (spatial_gap_min_m = 0): no origin is excluded "
            "and no arbitrary distance is introduced. A train/validation gap remains a "
            "documented, opt-in design option (see SPATIAL_GAP_CANDIDATES_M)."
        )
    return notes


def recommend_fold_configuration(
    evaluation: dict[str, Any],
    config: SpatialValidationConfig = DEFAULT_SPATIAL_CONFIG,
) -> dict[str, Any]:
    """Recommend (block size, fold count) from a multi-criteria score.

    Every *feasible* ``(block size, fold count)`` combination is scored with the
    transparent components in :func:`_score_configuration`; the highest-scoring
    configuration is returned together with all component scores, the weights and
    the list of scored candidates so the decision can be independently reviewed.
    No block size is hard-coded. Returns a rationale, not a mandate.
    """
    candidates: list[dict[str, Any]] = []
    for block in evaluation["evaluations"]:
        for candidate in block["candidate_folds"]:
            if not candidate.get("feasible"):
                continue
            metrics = _configuration_metrics(block, candidate)
            components, total = _score_configuration(metrics, config)
            candidates.append(
                {**metrics, "component_scores": components, "total_score": total}
            )

    if not candidates:
        return {
            "recommended": None,
            "weights": dict(RECOMMENDATION_WEIGHTS),
            "candidates": [],
            "rationale": (
                "No candidate block size produced a feasible fold configuration under "
                f"min_origins_per_fold={config.min_origins_per_fold}. Consider fewer folds, "
                "a smaller minimum fold size, or pooled multi-area validation."
            ),
            "limitations": _separation_limitations(config),
        }

    best = max(
        candidates,
        key=lambda c: (
            c["total_score"],
            c["component_scores"]["block_coarseness"],
            c["component_scores"]["fold_balance"],
            c["n_folds"],
            -c["block_size_m"],
        ),
    )
    if config.spatial_gap_min_m > 0:
        achieved = best.get("min_retained_validation_distance_m")
        best["meets_spatial_gap_min"] = bool(
            achieved is not None and achieved >= config.spatial_gap_min_m
        )
    else:
        best["meets_spatial_gap_min"] = None

    rationale = (
        f"Selected block_size_m={best['block_size_m']:g} with n_folds={best['n_folds']} "
        f"(score={best['total_score']:.3f}, coarseness="
        f"{best['component_scores']['block_coarseness']:.3f}, balance="
        f"{best['component_scores']['fold_balance']:.3f}) from the actual Phase 8.1 "
        f"eligible-cohort coordinates, not a hard-coded size. Separation component "
        f"({best['component_scores']['fold_separation']:.3f}) is "
        + (
            f"minimum fold retention under the enforced {config.spatial_gap_min_m:g} m gap."
            if config.spatial_gap_min_m > 0
            else "the legacy boundary-dominated cross-fold distance (no gap enforced)."
        )
    )
    return {
        "recommended": best,
        "weights": dict(RECOMMENDATION_WEIGHTS),
        "candidates": sorted(
            candidates,
            key=lambda c: (-c["total_score"], c["block_size_m"], c["n_folds"]),
        ),
        "rationale": rationale,
        "limitations": _separation_limitations(config),
    }


# ---------------------------------------------------------------------------
# Leakage-prevention assertions
# ---------------------------------------------------------------------------
def assert_no_origin_in_multiple_folds(
    folds: pd.DataFrame,
    *,
    origin_col: str = ORIGIN_ID,
    fold_col: str = FOLD_ID_COLUMN,
) -> None:
    """Raise if any origin appears in more than one fold."""
    assigned = folds.dropna(subset=[fold_col])
    duplicated = assigned[origin_col][assigned[origin_col].duplicated()]
    if not duplicated.empty:
        sample = sorted(map(str, duplicated.unique()))[:5]
        raise FoldAssignmentError(
            f"{int(duplicated.size)} origin(s) appear in multiple folds; examples: {sample}."
        )


def assert_blocks_within_single_fold(
    folds: pd.DataFrame,
    *,
    block_col: str = BLOCK_ID_COLUMN,
    fold_col: str = FOLD_ID_COLUMN,
) -> None:
    """Raise if any spatial block has members in more than one fold.

    This is the core spatial-leakage invariant: a block must never be split
    across folds, otherwise adjacent origins contaminate each other's subset.
    """
    assigned = folds.dropna(subset=[block_col, fold_col])
    per_block = assigned.groupby(block_col)[fold_col].nunique()
    split = per_block[per_block > 1]
    if not split.empty:
        raise FoldAssignmentError(
            f"{int(split.size)} spatial block(s) span multiple folds; examples: "
            f"{sorted(map(str, split.index))[:5]}."
        )


# ---------------------------------------------------------------------------
# Repeated spatial block subsampling
# ---------------------------------------------------------------------------
def spatial_block_subsets(
    coords_with_blocks: pd.DataFrame,
    config: SpatialValidationConfig = DEFAULT_SPATIAL_CONFIG,
    *,
    block_col: str = BLOCK_ID_COLUMN,
    origin_col: str = ORIGIN_ID,
) -> list[dict[str, Any]]:
    """Draw repeated spatially separated subsets by sampling **whole blocks**.

    Sampling blocks (not origins) preserves local spatial dependence within a
    subset and prevents adjacent origins being split across subset boundaries.
    Results are deterministic for a given ``config.random_seed``.
    """
    working = coords_with_blocks.dropna(subset=[block_col])
    block_ids = sorted(map(str, working[block_col].unique()))
    n_blocks = len(block_ids)
    if n_blocks == 0:
        return []

    frac = min(max(config.bootstrap_subset_fraction, 0.0), 1.0)
    n_draw = max(1, int(round(n_blocks * frac)))
    rng = np.random.default_rng(config.random_seed)

    blocks_by_id = {b: g[origin_col].tolist() for b, g in working.groupby(block_col)}
    subsets: list[dict[str, Any]] = []
    for repeat in range(config.bootstrap_repeats):
        chosen = rng.choice(np.array(block_ids, dtype=object), size=n_draw, replace=False)
        origins: list[str] = []
        for b in chosen:
            origins.extend(blocks_by_id[str(b)])
        subsets.append(
            {
                "repeat": repeat,
                "n_blocks": int(n_draw),
                "n_origins": int(len(origins)),
                "origin_ids": origins,
            }
        )
    return subsets


# ---------------------------------------------------------------------------
# Label-invariant clustering comparison (no model is fit here)
# ---------------------------------------------------------------------------
def compare_labelings(
    labels_a: Mapping[str, Any],
    labels_b: Mapping[str, Any],
) -> dict[str, Any]:
    """Compare two cluster labellings on their shared origins.

    Cluster labels are arbitrary identifiers, so the comparison is only
    meaningful on the intersection of origin ids and must be label-invariant.
    Both ARI and NMI are used; they are computed with scikit-learn (a project
    dependency) and never compare raw label values.

    Raises :class:`SpatialValidationError` if fewer than two origins are shared.
    """
    from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score

    common = sorted(set(labels_a) & set(labels_b))
    if len(common) < 2:
        raise SpatialValidationError(
            f"Label comparison needs >= 2 shared origins, found {len(common)}."
        )
    la = [labels_a[o] for o in common]
    lb = [labels_b[o] for o in common]
    return {
        "n_common_origins": len(common),
        "adjusted_rand_index": float(adjusted_rand_score(la, lb)),
        "normalized_mutual_info": float(normalized_mutual_info_score(la, lb)),
    }


def cluster_size_distribution(labels: Mapping[str, Any]) -> dict[str, int]:
    """Return cluster sizes (member counts), independent of label values."""
    counts: dict[str, int] = {}
    for value in labels.values():
        key = str(value)
        counts[key] = counts.get(key, 0) + 1
    return counts


def cluster_geographic_extent(
    coords_metric: pd.DataFrame,
    labels: Mapping[str, Any],
    *,
    origin_col: str = ORIGIN_ID,
) -> dict[str, dict[str, float]]:
    """Descriptive per-cluster geographic extent (centroid + bounding span).

    This is descriptive only. Spatial contiguity is *not* assumed to be
    desirable; the purpose is to observe whether clusters are spatially
    concentrated or fragmented.
    """
    frame = coords_metric.dropna(subset=[METRIC_X_COLUMN, METRIC_Y_COLUMN]).copy()
    frame["_label"] = frame[origin_col].map(labels)
    frame = frame.dropna(subset=["_label"])

    out: dict[str, dict[str, float]] = {}
    for label, group in frame.groupby("_label"):
        xs = group[METRIC_X_COLUMN].to_numpy(dtype="float64")
        ys = group[METRIC_Y_COLUMN].to_numpy(dtype="float64")
        out[str(label)] = {
            "n_origins": int(len(group)),
            "centroid_x_m": float(xs.mean()),
            "centroid_y_m": float(ys.mean()),
            "span_x_m": float(xs.max() - xs.min()) if len(xs) else 0.0,
            "span_y_m": float(ys.max() - ys.min()) if len(ys) else 0.0,
        }
    return out


# ---------------------------------------------------------------------------
# Diagnostics I/O
# ---------------------------------------------------------------------------
def write_validation_diagnostics(
    area_id: str,
    profile_sections: Mapping[str, Mapping[str, Any]],
    *,
    cohort_comparison: Mapping[str, Any] | None = None,
    spatial_gap_min_m: float = 0.0,
    min_retained_training_fraction: float = 0.5,
    out_dir: Path,
) -> dict[str, Path]:
    """Write one area's fold-feasibility diagnostics; never touches source data.

    ``profile_sections`` maps each Phase 8.1 profile (``dimension`` / ``indicator``)
    to a self-describing section built from that profile's **eligible cohort**
    (``load_origin_cohort_metric``). Each section names the profile it describes
    and reports total / eligible / profile-included / excluded origins and the
    missing-coordinate exclusions separately. The two profiles are stored side by
    side but are **never merged**: each section carries its own cohort, evaluation
    and recommendation.

    The optional ``spatial_gap_min_m`` records the enforced train/validation
    separation (Phase 8.3.1); ``<= 0`` means no gap is enforced. The file is
    rewritten on every run so a successful execution always refreshes the intended
    diagnostics; the dependency report is written *after* all areas succeed, so a
    failed run never leaves a dependency report that could be mistaken for a
    complete run.
    """
    assert_allowed_area(area_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "phase": "8.3",
        "phase_revision": "8.3.1",
        "study_area_id": area_id,
        "cohort_source": (
            "Phase 8.1 per-profile feature metadata "
            f"({ELIGIBILITY_STATUS_COLUMN} == '{ELIGIBLE_STATUS_VALUE}' and the "
            "profile inclusion flag)"
        ),
        "spatial_gap": {
            "enforced_gap_min_m": float(spatial_gap_min_m),
            "min_retained_training_fraction": float(min_retained_training_fraction),
            "candidate_gap_values_m": list(SPATIAL_GAP_CANDIDATES_M),
            "enforcement": (
                "exclude-only: training origins within the gap of a held-out fold are "
                "dropped from that fold's training partition; fold membership and block "
                "integrity are never changed and no origin is moved or imputed"
            ),
        },
        "profiles": {profile: dict(section) for profile, section in profile_sections.items()},
        "cohort_comparison": (
            dict(cohort_comparison) if cohort_comparison is not None else None
        ),
        "moran_i_reference": MORAN_I_REFERENCE,
        "documented_eligible_origins": DOCUMENTED_ELIGIBLE_ORIGINS.get(area_id),
    }
    path = out_dir / f"{area_id}_spatial_validation_diagnostics.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"diagnostics": path}


def build_profile_section(
    profile: str,
    cohort: Mapping[str, Any],
    excluded_missing_coordinates: int,
    evaluation: Mapping[str, Any],
    recommendation: Mapping[str, Any],
    *,
    spatial_gap_min_m: float = 0.0,
    min_retained_training_fraction: float = 0.5,
) -> dict[str, Any]:
    """Assemble one profile's self-describing diagnostics section.

    Combines the Phase 8.1 cohort accounting for ``profile`` with the
    coordinate-only fold evaluation/recommendation so the resulting section
    unambiguously states *which* profile and cohort it describes and reports the
    missing-coordinate exclusions separately from the not-eligible exclusions. The
    enforced spatial gap is recorded so a section is never ambiguous about whether
    separation was enforced.
    """
    if profile not in PROFILE_LABELS:
        raise SpatialValidationError(
            f"Unknown profile '{profile}'; expected one of {list(PROFILE_LABELS)}."
        )
    return {
        "profile": profile,
        "profile_label": PROFILE_LABELS[profile],
        "cohort_column": PROFILE_INCLUSION_COLUMNS[profile],
        "cohort": {
            "total_origins": int(cohort["total_origins"]),
            "eligible_origins": int(cohort["eligible_origins"]),
            "included_in_profile": int(cohort["included_in_profile"]),
            "excluded_origins": int(cohort["excluded_origins"]),
            "excluded_not_eligible": int(cohort["excluded_not_eligible"]),
            "excluded_missing_coordinates": int(excluded_missing_coordinates),
        },
        "separation": {
            "enforced_gap_min_m": float(spatial_gap_min_m),
            "min_retained_training_fraction": float(min_retained_training_fraction),
            "candidate_gap_values_m": list(SPATIAL_GAP_CANDIDATES_M),
        },
        "metric_crs": evaluation["metric_crs"],
        "candidate_block_sizes_m": evaluation["candidate_block_sizes_m"],
        "evaluations": list(evaluation["evaluations"]),
        "recommendation": dict(recommendation),
    }


__all__ = [
    "METRIC_CRS",
    "STORAGE_CRS",
    "LONGITUDE_COLUMN",
    "LATITUDE_COLUMN",
    "METRIC_X_COLUMN",
    "METRIC_Y_COLUMN",
    "BLOCK_ID_COLUMN",
    "FOLD_ID_COLUMN",
    "ORIGIN_GRID_SPACING_M",
    "MORAN_I_REFERENCE",
    "DOCUMENTED_ELIGIBLE_ORIGINS",
    "EVIDENCE_KINDS",
    "ELIGIBILITY_STATUS_COLUMN",
    "ELIGIBLE_STATUS_VALUE",
    "DIMENSION_INCLUSION_COLUMN",
    "INDICATOR_INCLUSION_COLUMN",
    "PROFILE_DIMENSION",
    "PROFILE_INDICATOR",
    "PROFILE_INCLUSION_COLUMNS",
    "PROFILE_LABELS",
    "COHORT_REQUIRED_COLUMNS",
    "SEPARATION_REFERENCE_M",
    "RECOMMENDATION_WEIGHTS",
    "SPATIAL_GAP_CANDIDATES_M",
    "SpatialValidationError",
    "MissingCoordinateError",
    "CohortResolutionError",
    "InsufficientBlocksError",
    "FoldAssignmentError",
    "SpatialValidationConfig",
    "DEFAULT_SPATIAL_CONFIG",
    "resolve_origin_metadata_path",
    "resolve_validation_output_dir",
    "load_origin_coordinates",
    "split_valid_coordinates",
    "reproject_to_metric",
    "load_origin_coordinates_metric",
    "load_origin_metadata",
    "profile_cohort_ids",
    "cohort_accounting",
    "profile_cohort_comparison",
    "load_origin_cohort_metric",
    "assign_spatial_blocks",
    "build_spatial_folds",
    "apply_spatial_gap",
    "evaluate_fold_configurations",
    "evaluate_block_size_candidates",
    "recommend_fold_configuration",
    "assert_no_origin_in_multiple_folds",
    "assert_blocks_within_single_fold",
    "spatial_block_subsets",
    "compare_labelings",
    "cluster_size_distribution",
    "cluster_geographic_extent",
    "build_profile_section",
    "write_validation_diagnostics",
]
