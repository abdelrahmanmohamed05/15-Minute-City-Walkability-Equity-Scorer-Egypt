"""Phase 8.1 — ML feature matrix construction and feature hygiene.

This module builds two independent, leak-free, origin-level feature profiles
from the existing Phase 2–5 processed datasets:

- a **dimension-level** profile: the four analytical dimension scores
  (accessibility, connectivity, service diversity, network density);
- an **indicator-level** profile: the underlying indicators *without* their
  parent dimension scores.

The two profiles are deliberately kept separate and are never merged into a
single matrix. Each profile has its **own independent completeness gate**:
an origin that is complete in one profile is still included there even if it is
incomplete in the other.

Scope guardrails (Phase 8.1):

- This layer only *prepares features*. It does not train models, generate
  cluster assignments, or perform supervised prediction.
- It does not scale, normalize, impute, or fit any transformer.
- It never modifies the Phase 2–5 source datasets and never touches the
  existing walkability formula or weights.
- ``walkability_score`` (and any other derived/target column) is treated as
  forbidden and can never enter a feature matrix.
"""

from __future__ import annotations

import json
import platform
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from geospatial.config.loader import get_project_root

ORIGIN_ID = "origin_id"

#: Project validity marker used across Phase 3–5 outputs.
VALID_ORIGIN_STATUS = "valid"

#: The only accepted eligibility marker values for origins.
#: ``origins.gpkg`` stores validity in a ``status`` column; other Phase 4/5
#: tables store it in ``origin_status``.
_ORIGIN_STATUS_ALIASES = ("origin_status", "status")

#: Study areas explicitly permitted for Phase 8.1 feature-matrix construction.
ALLOWED_STUDY_AREAS: tuple[str, ...] = ("heliopolis", "nasr_city", "obour_city")

#: Study areas that are known but must be rejected (boundary still pending).
UNAVAILABLE_STUDY_AREAS: tuple[str, ...] = ("obour_city_nuca",)

#: Dimension-level profile: the four high-level analytical dimensions.
DIMENSION_FEATURES: tuple[str, ...] = (
    "accessibility_score",
    "connectivity_score",
    "service_diversity_score",
    "network_density_score",
)

#: Indicator-level profile: underlying indicators without parent dimensions.
INDICATOR_FEATURES: tuple[str, ...] = (
    "acc_band_5m_score",
    "acc_band_10m_score",
    "acc_band_15m_score",
    "local_real_nodes",
    "local_intersections_3plus",
    "intersection_density_per_sqkm",
    "three_way_plus_pct",
    "non_dead_end_pct",
    "local_physical_length_km",
    "local_network_density_km_per_sqkm",
    "active_categories_15m",
)

#: Contextual / metadata columns: never model features.
METADATA_COLUMNS: tuple[str, ...] = (
    "origin_id",
    "study_area_id",
    "origin_status",
    "orig_lon",
    "orig_lat",
    "snap_distance_m",
    "snapped_node_id",
    "allocated_population",
)

#: Columns that must never appear in a clustering feature profile. This list
#: covers the composite target, derived classifications, data-quality
#: descriptors, identifier/context columns, and equity classification flags.
FORBIDDEN_FEATURE_COLUMNS: frozenset[str] = frozenset(
    {
        # Composite target / derived outputs (formula reconstruction risk).
        "walkability_score",
        "walkability_class",
        # Data-quality / provenance descriptors.
        "score_completeness",
        "missing_dimensions",
        "active_weights",
        "data_confidence",
        "origin_status",
        "status",
        "method",
        # Identifiers / coordinates / context (belong in metadata, not features).
        "origin_id",
        "study_area_id",
        "orig_lon",
        "orig_lat",
        "snap_distance_m",
        "snapped_node_id",
        "allocated_population",
        # Equity classification flags (rule-derived, not observed).
        "is_zero_access_15m",
        "is_below_3_pois_15m",
        "is_low_acc_score",
    }
)

#: Per-profile inclusion status labels recorded in the metadata audit table.
STATUS_INCLUDED = "included"
STATUS_EXCLUDED_MISSING = "excluded_missing_feature_values"
STATUS_EXCLUDED_ABSENT = "excluded_absent_from_source_profile"
STATUS_NOT_ELIGIBLE = "not_eligible"


class FeatureMatrixError(ValueError):
    """Base class for Phase 8.1 feature-matrix failures."""


class MissingSourceColumnError(FeatureMatrixError):
    """Raised when an expected source column is absent or renamed."""


class DuplicateOriginError(FeatureMatrixError):
    """Raised when a source table contains duplicate ``origin_id`` values."""


class MissingOriginIdError(FeatureMatrixError):
    """Raised when a source table contains null ``origin_id`` values."""


class NonNumericFeatureError(FeatureMatrixError):
    """Raised when a feature column is not numeric."""


class ForbiddenFeatureError(FeatureMatrixError):
    """Raised when a forbidden/derived column would enter a feature profile."""


class DisallowedStudyAreaError(FeatureMatrixError):
    """Raised when a study area is not on the Phase 8.1 allowlist."""


@dataclass
class FeatureMatrixResult:
    """Container for one study area's Phase 8.1 feature-matrix artifacts."""

    area_id: str
    dimension_features: pd.DataFrame
    indicator_features: pd.DataFrame
    metadata: pd.DataFrame
    quality: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Study-area allowlist
# ---------------------------------------------------------------------------
def assert_allowed_area(area_id: str) -> None:
    """Raise ``DisallowedStudyAreaError`` if ``area_id`` is not permitted.

    This is called *before* any filesystem access so that unknown IDs and
    ``obour_city_nuca`` are rejected up front.
    """
    if area_id not in ALLOWED_STUDY_AREAS:
        raise DisallowedStudyAreaError(
            f"Study area '{area_id}' is not permitted for Phase 8.1 feature-matrix "
            f"construction. Allowed areas: {list(ALLOWED_STUDY_AREAS)}."
        )


# ---------------------------------------------------------------------------
# Generic validation helpers
# ---------------------------------------------------------------------------
def validate_required_columns(
    df: pd.DataFrame, required: tuple[str, ...] | list[str], table_name: str
) -> None:
    """Raise if any required column is missing from ``df``."""
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise MissingSourceColumnError(
            f"Table '{table_name}' is missing required column(s): {missing}. "
            f"Present columns: {list(df.columns)}"
        )


def assert_unique_origin_ids(df: pd.DataFrame, table_name: str) -> None:
    """Raise if ``origin_id`` is null or duplicated in ``df``."""
    validate_required_columns(df, [ORIGIN_ID], table_name)
    if df[ORIGIN_ID].isna().any():
        n_missing = int(df[ORIGIN_ID].isna().sum())
        raise MissingOriginIdError(
            f"Table '{table_name}' contains {n_missing} null origin_id value(s)."
        )
    dupes = df[ORIGIN_ID][df[ORIGIN_ID].duplicated()]
    if not dupes.empty:
        sample = sorted(map(str, dupes.unique()))[:5]
        raise DuplicateOriginError(
            f"Table '{table_name}' contains {int(dupes.size)} duplicate origin_id value(s); "
            f"examples: {sample}."
        )


def assert_no_forbidden_columns(columns: list[str], profile_name: str) -> None:
    """Raise if any forbidden/derived column is present in a profile selection."""
    offenders = sorted(set(columns) & FORBIDDEN_FEATURE_COLUMNS)
    if offenders:
        raise ForbiddenFeatureError(
            f"Profile '{profile_name}' contains forbidden/derived column(s): {offenders}."
        )


def assert_numeric_features(df: pd.DataFrame, features: list[str], profile_name: str) -> None:
    """Raise if any selected feature column is not numeric."""
    non_numeric = [c for c in features if not pd.api.types.is_numeric_dtype(df[c])]
    if non_numeric:
        raise NonNumericFeatureError(
            f"Profile '{profile_name}' contains non-numeric feature column(s): {non_numeric}."
        )


def assert_no_infinite_values(df: pd.DataFrame, features: list[str], profile_name: str) -> None:
    """Raise if any selected feature holds +/-inf (NaN is handled separately)."""
    for col in features:
        values = df[col].to_numpy(dtype="float64", copy=False)
        if np.isinf(values).any():
            raise FeatureMatrixError(
                f"Profile '{profile_name}' column '{col}' contains infinite values."
            )


# ---------------------------------------------------------------------------
# Profile selection
# ---------------------------------------------------------------------------
def select_dimension_features(dim_df: pd.DataFrame) -> pd.DataFrame:
    """Return ``origin_id`` + the four dimension scores for one area.

    Raises if a required dimension column is missing or if a forbidden column
    is (accidentally) selected. The output is deterministic: rows are sorted by
    ``origin_id`` and columns follow :data:`DIMENSION_FEATURES` order.
    """
    table = "dimension_scores"
    validate_required_columns(dim_df, [ORIGIN_ID, *DIMENSION_FEATURES], table)
    assert_unique_origin_ids(dim_df, table)
    assert_no_forbidden_columns(list(DIMENSION_FEATURES), "dimension")
    assert_numeric_features(dim_df, list(DIMENSION_FEATURES), "dimension")
    assert_no_infinite_values(dim_df, list(DIMENSION_FEATURES), "dimension")

    out = dim_df.loc[:, [ORIGIN_ID, *DIMENSION_FEATURES]].copy()
    out = out.sort_values(ORIGIN_ID).reset_index(drop=True)
    return out


def select_indicator_features(ind_df: pd.DataFrame) -> pd.DataFrame:
    """Return ``origin_id`` + the 11 indicator columns for one area.

    Raises if an expected indicator is missing/renamed. The four parent
    dimension scores are intentionally excluded.
    """
    table = "indicator_values"
    validate_required_columns(ind_df, [ORIGIN_ID, *INDICATOR_FEATURES], table)
    assert_unique_origin_ids(ind_df, table)
    assert_no_forbidden_columns(list(INDICATOR_FEATURES), "indicator")
    assert_numeric_features(ind_df, list(INDICATOR_FEATURES), "indicator")
    assert_no_infinite_values(ind_df, list(INDICATOR_FEATURES), "indicator")

    out = ind_df.loc[:, [ORIGIN_ID, *INDICATOR_FEATURES]].copy()
    out = out.sort_values(ORIGIN_ID).reset_index(drop=True)
    return out


def _resolve_origin_status_column(df: pd.DataFrame, table_name: str) -> str:
    """Return the eligibility column name (``origin_status`` or legacy ``status``)."""
    for candidate in _ORIGIN_STATUS_ALIASES:
        if candidate in df.columns:
            return candidate
    raise MissingSourceColumnError(
        f"Table '{table_name}' has no origin-status column; expected one of "
        f"{list(_ORIGIN_STATUS_ALIASES)}. Present columns: {list(df.columns)}"
    )


def _assert_population_dtype(pop: pd.DataFrame) -> None:
    """Raise if ``allocated_population`` exists but is not numeric."""
    if "allocated_population" in pop.columns and not pd.api.types.is_numeric_dtype(
        pop["allocated_population"]
    ):
        raise NonNumericFeatureError(
            "Population table 'allocated_population' column is not numeric "
            f"(dtype={pop['allocated_population'].dtype})."
        )


# ---------------------------------------------------------------------------
# Metadata assembly
# ---------------------------------------------------------------------------
def build_origin_metadata(
    area_id: str,
    inventory_df: pd.DataFrame,
    population_df: pd.DataFrame,
    velocity_status_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Build the contextual metadata table plus eligibility/comparison fields.

    ``inventory_df`` is the canonical origin inventory (``origins.gpkg``).
    ``population_df`` supplies ``allocated_population`` (left join, nulls
    preserved). ``velocity_status_df`` (optional) supplies the ``origin_status``
    recorded by the Phase 4/5 tables so the audit can cross-check status
    consistency.

    The full origin inventory is always preserved; no origin is dropped and no
    value is imputed. The status cross-check distinguishes three categories:
    ``consistent``, ``inconsistent`` and ``no_comparison_record``.
    """
    inv = inventory_df.copy()
    validate_required_columns(inv, [ORIGIN_ID], "origins")
    assert_unique_origin_ids(inv, "origins")

    status_col = _resolve_origin_status_column(inv, "origins")
    inv = inv.rename(columns={status_col: "origin_status"})

    pop = population_df.copy()
    validate_required_columns(pop, [ORIGIN_ID], "population_by_origin")
    assert_unique_origin_ids(pop, "population_by_origin")
    _assert_population_dtype(pop)

    has_population = "allocated_population" in pop.columns
    pop_cols = [ORIGIN_ID] + (["allocated_population"] if has_population else [])
    # ``assert_unique_origin_ids`` already guarantees one row per origin_id, so
    # the join below is one-to-one without silently de-duplicating anything.
    merged = inv.merge(
        pop.loc[:, pop_cols], on=ORIGIN_ID, how="left", validate="one_to_one"
    )
    if not has_population:
        merged["allocated_population"] = pd.NA

    # --- Status cross-check (three categories) -----------------------------
    if velocity_status_df is not None and not velocity_status_df.empty:
        v = velocity_status_df.copy()
        validate_required_columns(v, [ORIGIN_ID], "walkability")
        # Validate unique + non-null IDs rather than dropping duplicates.
        assert_unique_origin_ids(v, "walkability")
        vcol = _resolve_origin_status_column(v, "walkability")
        v = v.rename(columns={vcol: "origin_status_phase4"})
        merged = merged.merge(
            v.loc[:, [ORIGIN_ID, "origin_status_phase4"]],
            on=ORIGIN_ID,
            how="left",
            validate="one_to_one",
        )
    else:
        merged["origin_status_phase4"] = pd.NA

    inv_status_s = merged["origin_status"].astype("string")
    cmp_status_s = merged["origin_status_phase4"].astype("string")
    has_record = merged["origin_status_phase4"].notna()

    consistent_flag = (inv_status_s == cmp_status_s).astype("boolean")
    consistent_flag[~has_record] = pd.NA
    merged["status_consistent_with_phase4"] = consistent_flag

    comparison = pd.Series("no_comparison_record", index=merged.index, dtype="object")
    comparison[has_record & (inv_status_s == cmp_status_s)] = "consistent"
    comparison[has_record & (inv_status_s != cmp_status_s)] = "inconsistent"
    merged["status_comparison"] = comparison

    # --- Eligibility -------------------------------------------------------
    is_valid = inv_status_s.eq(VALID_ORIGIN_STATUS).fillna(False).astype(bool)
    merged["eligibility_status"] = np.where(is_valid, "eligible", "ineligible")

    merged["study_area_id"] = area_id

    ordered = [c for c in METADATA_COLUMNS if c in merged.columns]
    ordered += [
        c
        for c in (
            "origin_status_phase4",
            "status_comparison",
            "status_consistent_with_phase4",
            "eligibility_status",
        )
        if c in merged.columns
    ]
    extra = [c for c in merged.columns if c not in ordered]
    meta = merged.loc[:, ordered + extra].copy()
    meta = meta.sort_values(ORIGIN_ID).reset_index(drop=True)
    return meta


# ---------------------------------------------------------------------------
# Area-level assembly
# ---------------------------------------------------------------------------
def _profile_status_series(
    metadata: pd.DataFrame,
    present_ids: set[str],
    included_ids: set[str],
    eligible_ids: set[str],
) -> pd.Series:
    """Classify each origin for one profile: included / missing / absent / ineligible."""
    status = pd.Series(STATUS_NOT_ELIGIBLE, index=metadata.index, dtype="object")
    is_eligible = metadata[ORIGIN_ID].isin(eligible_ids)
    is_present = metadata[ORIGIN_ID].isin(present_ids)
    is_included = metadata[ORIGIN_ID].isin(included_ids)

    status[is_eligible & is_present & is_included] = STATUS_INCLUDED
    status[is_eligible & is_present & ~is_included] = STATUS_EXCLUDED_MISSING
    status[is_eligible & ~is_present] = STATUS_EXCLUDED_ABSENT
    return status


def build_area_feature_matrices(
    area_id: str,
    dimension_df: pd.DataFrame,
    indicator_df: pd.DataFrame,
    inventory_df: pd.DataFrame,
    population_df: pd.DataFrame,
    source_paths: dict[str, str] | None = None,
    source_limitation_context: list[str] | None = None,
) -> FeatureMatrixResult:
    """Assemble both profiles plus metadata for a single study area.

    Each profile has an **independent completeness gate**:

    - the dimension matrix includes every eligible origin with all four
      dimension features present;
    - the indicator matrix includes every eligible origin with all eleven
      indicator features present.

    An origin that is complete in one profile is kept there even if it is
    incomplete in the other. Missing values are never imputed, and eligible
    origins that are dropped from a profile are counted and reported (never
    silently discarded).
    """
    assert_allowed_area(area_id)

    dim_all = select_dimension_features(dimension_df)
    ind_all = select_indicator_features(indicator_df)

    # Eligibility comes from the canonical inventory.
    inv = inventory_df.copy()
    status_col = _resolve_origin_status_column(inv, "origins")
    inv_status = inv.loc[:, [ORIGIN_ID, status_col]].rename(columns={status_col: "origin_status"})
    assert_unique_origin_ids(inv_status, "origins")
    inventory_ids = set(inv_status[ORIGIN_ID])
    eligible_ids = set(
        inv_status.loc[
            inv_status["origin_status"].astype("string").eq(VALID_ORIGIN_STATUS).fillna(False),
            ORIGIN_ID,
        ]
    )

    # Join-cardinality validation: profile origins must be a subset of inventory.
    for name, df in (("dimension", dim_all), ("indicator", ind_all)):
        unknown = set(df[ORIGIN_ID]) - inventory_ids
        if unknown:
            raise FeatureMatrixError(
                f"Profile '{name}' contains {len(unknown)} origin_id(s) absent from the "
                f"origins inventory (examples: {sorted(map(str, unknown))[:5]})."
            )

    # --- Independent eligibility + completeness gates ----------------------
    dim_elig = dim_all[dim_all[ORIGIN_ID].isin(eligible_ids)].copy()
    ind_elig = ind_all[ind_all[ORIGIN_ID].isin(eligible_ids)].copy()

    dim_complete_mask = ~dim_elig.loc[:, list(DIMENSION_FEATURES)].isna().any(axis=1)
    ind_complete_mask = ~ind_elig.loc[:, list(INDICATOR_FEATURES)].isna().any(axis=1)

    dim_included = dim_elig.loc[dim_complete_mask].reset_index(drop=True)
    ind_included = ind_elig.loc[ind_complete_mask].reset_index(drop=True)

    dim_included_ids = set(dim_included[ORIGIN_ID])
    ind_included_ids = set(ind_included[ORIGIN_ID])
    dim_present_ids = set(dim_all[ORIGIN_ID])
    ind_present_ids = set(ind_all[ORIGIN_ID])

    # Metadata (full inventory, no rows dropped).
    velocity_df = dimension_df if "origin_status" in dimension_df.columns else None
    metadata = build_origin_metadata(area_id, inventory_df, population_df, velocity_df)

    metadata["dimension_matrix_status"] = _profile_status_series(
        metadata, dim_present_ids, dim_included_ids, eligible_ids
    )
    metadata["indicator_matrix_status"] = _profile_status_series(
        metadata, ind_present_ids, ind_included_ids, eligible_ids
    )
    metadata["included_in_dimension_matrix"] = (
        metadata["dimension_matrix_status"] == STATUS_INCLUDED
    )
    metadata["included_in_indicator_matrix"] = (
        metadata["indicator_matrix_status"] == STATUS_INCLUDED
    )
    # Documented meaning: included in BOTH profiles (dimension AND indicator).
    metadata["included_in_feature_matrices"] = (
        metadata["included_in_dimension_matrix"] & metadata["included_in_indicator_matrix"]
    )

    # Exclusion reasons (informational; never used to drop rows silently).
    is_eligible = metadata[ORIGIN_ID].isin(eligible_ids)
    dim_ok = metadata["included_in_dimension_matrix"]
    ind_ok = metadata["included_in_indicator_matrix"]
    reason = pd.Series("omitted_missing_dimension_features", index=metadata.index, dtype="object")
    reason[dim_ok & ~ind_ok] = "omitted_missing_indicator_features"
    reason[~dim_ok & ~ind_ok] = "omitted_missing_features_both_profiles"
    reason[dim_ok & ind_ok] = "included"
    reason[~is_eligible] = (
        "origin_status=" + metadata["origin_status"].astype("string").fillna("<null>")
    )
    metadata["exclusion_reason"] = reason

    quality = _build_area_quality(
        area_id=area_id,
        dimension_all=dim_all,
        indicator_all=ind_all,
        dimension_eligible=dim_elig,
        indicator_eligible=ind_elig,
        dimension_included=dim_included,
        indicator_included=ind_included,
        metadata=metadata,
        eligible_ids=eligible_ids,
        inventory_ids=inventory_ids,
        inventory_df=inventory_df,
        population_df=population_df,
        source_paths=source_paths or {},
        source_limitation_context=source_limitation_context or [],
    )

    return FeatureMatrixResult(
        area_id=area_id,
        dimension_features=dim_included,
        indicator_features=ind_included,
        metadata=metadata,
        quality=quality,
    )


def _missingness_report(df: pd.DataFrame, features: tuple[str, ...]) -> dict[str, Any]:
    """Per-feature missing counts/percentages, computed before completeness filtering."""
    n = int(len(df))
    report: dict[str, Any] = {}
    for col in features:
        n_missing = int(df[col].isna().sum())
        report[col] = {
            "dtype": str(df[col].dtype),
            "missing": n_missing,
            "missing_pct": round(100.0 * n_missing / n, 4) if n else 0.0,
            "present": n - n_missing,
        }
    return report


def _profile_accounting(
    all_df: pd.DataFrame,
    eligible_df: pd.DataFrame,
    included_df: pd.DataFrame,
    features: tuple[str, ...],
    eligible_ids: set[str],
    inventory_ids: set[str],
) -> dict[str, Any]:
    """Row accounting + coverage for one profile (identities guaranteed)."""
    eligible_rows = int(len(eligible_df))
    included_rows = int(len(included_df))
    excluded_missing_rows = int(
        eligible_df.loc[:, list(features)].isna().any(axis=1).sum()
    ) if eligible_rows else 0

    eligible_present = set(eligible_df[ORIGIN_ID])
    present_all = set(all_df[ORIGIN_ID])

    return {
        "total_source_rows": int(len(all_df)),
        "eligible_profile_rows": eligible_rows,
        "eligible_rows_with_missing_features": excluded_missing_rows,
        "included_rows": included_rows,
        "excluded_missing_rows": excluded_missing_rows,
        "coverage": {
            "eligible_origins": int(len(eligible_ids)),
            "eligible_origins_present_in_profile": int(len(eligible_present)),
            "eligible_origins_absent_from_profile": int(len(eligible_ids - eligible_present)),
            "inventory_origins_present_in_profile": int(len(present_all & inventory_ids)),
            "inventory_origins_absent_from_profile": int(len(inventory_ids - present_all)),
        },
        "per_feature_missingness_before_filtering": _missingness_report(eligible_df, features),
    }


def _population_coverage(
    inventory_ids: set[str], population_df: pd.DataFrame
) -> dict[str, int]:
    """Report coverage of the population join without filling missing values."""
    pop = population_df.copy()
    pop_ids = set(pop[ORIGIN_ID])
    has_col = "allocated_population" in pop.columns
    if has_col:
        n_null = int(pop["allocated_population"].isna().sum())
        n_valid = int(pop["allocated_population"].notna().sum())
    else:
        n_null = int(len(pop))
        n_valid = 0
    return {
        "inventory_origins_with_population_record": int(len(inventory_ids & pop_ids)),
        "inventory_origins_without_population_record": int(len(inventory_ids - pop_ids)),
        "population_records_with_null_allocated_population": n_null,
        "population_records_with_valid_allocated_population": n_valid,
    }


def _observed_source_counts(
    area_id: str,
    inventory_df: pd.DataFrame,
    dimension_df: pd.DataFrame,
    indicator_df: pd.DataFrame,
    population_df: pd.DataFrame,
) -> dict[str, Any]:
    """Current observed counts read from the actual source tables (per run)."""
    inv = inventory_df.copy()
    status_col = _resolve_origin_status_column(inv, "origins")
    status_counts = (
        inv[status_col].astype("string").fillna("<null>").value_counts().to_dict()
    )
    return {
        "inventory_total_origins": int(len(inv)),
        "inventory_status_counts": {str(k): int(v) for k, v in status_counts.items()},
        "dimension_profile_source_rows": int(len(dimension_df)),
        "indicator_profile_source_rows": int(len(indicator_df)),
        "population_records": int(len(population_df)),
    }


def _build_area_quality(
    area_id: str,
    dimension_all: pd.DataFrame,
    indicator_all: pd.DataFrame,
    dimension_eligible: pd.DataFrame,
    indicator_eligible: pd.DataFrame,
    dimension_included: pd.DataFrame,
    indicator_included: pd.DataFrame,
    metadata: pd.DataFrame,
    eligible_ids: set[str],
    inventory_ids: set[str],
    inventory_df: pd.DataFrame,
    population_df: pd.DataFrame,
    source_paths: dict[str, str],
    source_limitation_context: list[str],
) -> dict[str, Any]:
    total = int(len(metadata))
    n_eligible = int(len(eligible_ids))
    n_excluded = total - n_eligible

    exclusion_reasons: dict[str, int] = {}
    for reason in metadata.loc[metadata["exclusion_reason"] != "included", "exclusion_reason"]:
        exclusion_reasons[str(reason)] = exclusion_reasons.get(str(reason), 0) + 1

    status_counts = (
        metadata["status_comparison"].value_counts().to_dict()
        if "status_comparison" in metadata.columns
        else {}
    )

    dim_accounting = _profile_accounting(
        dimension_all, dimension_eligible, dimension_included, DIMENSION_FEATURES,
        eligible_ids, inventory_ids,
    )
    ind_accounting = _profile_accounting(
        indicator_all, indicator_eligible, indicator_included, INDICATOR_FEATURES,
        eligible_ids, inventory_ids,
    )

    return {
        "study_area_id": area_id,
        "profiles": {
            "dimension_level": {
                "features": list(DIMENSION_FEATURES),
                "definition": "Four analytical dimension scores (no composite).",
                "completeness_gate": "all four dimension features present",
            },
            "indicator_level": {
                "features": list(INDICATOR_FEATURES),
                "definition": "Underlying indicators only; parent dimension scores excluded.",
                "completeness_gate": "all eleven indicator features present",
            },
        },
        "allowed_study_areas": list(ALLOWED_STUDY_AREAS),
        "forbidden_feature_columns": sorted(FORBIDDEN_FEATURE_COLUMNS),
        "origin_counts": {
            "total_origins": total,
            "eligible_origins": n_eligible,
            "excluded_origins": n_excluded,
            "dimension_feature_rows": int(len(dimension_included)),
            "indicator_feature_rows": int(len(indicator_included)),
            "eligible_origins_with_missing_dimension_feature": int(
                dim_accounting["excluded_missing_rows"]
            ),
            "eligible_origins_with_missing_indicator_feature": int(
                ind_accounting["excluded_missing_rows"]
            ),
        },
        "row_accounting": {
            "dimension_level": dim_accounting,
            "indicator_level": ind_accounting,
        },
        "duplicate_origin_ids": {
            "dimension_scores": int(dimension_all[ORIGIN_ID].duplicated().sum()),
            "indicator_values": int(indicator_all[ORIGIN_ID].duplicated().sum()),
        },
        "exclusion_reasons": exclusion_reasons,
        "status_comparison": {
            "consistent": int(status_counts.get("consistent", 0)),
            "inconsistent": int(status_counts.get("inconsistent", 0)),
            "no_comparison_record": int(status_counts.get("no_comparison_record", 0)),
        },
        "population_coverage": _population_coverage(inventory_ids, population_df),
        "missingness": {
            "dimension_level": dim_accounting["per_feature_missingness_before_filtering"],
            "indicator_level": ind_accounting["per_feature_missingness_before_filtering"],
        },
        "validation": {
            "unique_origin_ids": True,
            "join_subset_of_inventory": True,
            "forbidden_columns_absent": True,
            "features_numeric": True,
            "no_imputation_applied": True,
            "no_scaling_applied": True,
        },
        "source_paths": source_paths,
        "source_limitations": {
            "documented_context": list(source_limitation_context),
            "observed_source_counts": _observed_source_counts(
                area_id, inventory_df, dimension_all, indicator_all, population_df
            ),
        },
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "software_versions": _software_versions(),
    }


def _software_versions() -> dict[str, str]:
    import geopandas

    versions = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "geopandas": geopandas.__version__,
    }
    return versions


# ---------------------------------------------------------------------------
# Output writing
# ---------------------------------------------------------------------------
def write_area_outputs(result: FeatureMatrixResult, out_dir: Path) -> dict[str, Path]:
    """Write the four per-area artifacts; never touches Phase 2–5 outputs."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "dimension_features": out_dir / f"{result.area_id}_dimension_features.csv",
        "indicator_features": out_dir / f"{result.area_id}_indicator_features.csv",
        "feature_metadata": out_dir / f"{result.area_id}_feature_metadata.csv",
        "feature_quality": out_dir / f"{result.area_id}_feature_quality.json",
    }
    result.dimension_features.to_csv(paths["dimension_features"], index=False)
    result.indicator_features.to_csv(paths["indicator_features"], index=False)
    result.metadata.to_csv(paths["feature_metadata"], index=False)
    paths["feature_quality"].write_text(
        json.dumps(result.quality, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return paths


def write_cross_area_summary(
    results: list[FeatureMatrixResult], out_dir: Path
) -> tuple[Path, Path]:
    """Write the cross-area JSON + Markdown summary of both feature profiles."""
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {
        "phase": "8.1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "software_versions": _software_versions(),
        "profiles": {
            "dimension_level": list(DIMENSION_FEATURES),
            "indicator_level": list(INDICATOR_FEATURES),
        },
        "forbidden_feature_columns": sorted(FORBIDDEN_FEATURE_COLUMNS),
        "study_areas": [],
    }
    for res in sorted(results, key=lambda r: r.area_id):
        oc = res.quality["origin_counts"]
        limitations = res.quality.get("source_limitations", {})
        summary["study_areas"].append(
            {
                "study_area_id": res.area_id,
                "total_origins": oc["total_origins"],
                "eligible_origins": oc["eligible_origins"],
                "excluded_origins": oc["excluded_origins"],
                "dimension_feature_rows": oc["dimension_feature_rows"],
                "indicator_feature_rows": oc["indicator_feature_rows"],
                "exclusion_reasons": res.quality["exclusion_reasons"],
                "source_limitations": limitations,
            }
        )

    json_path = out_dir / "feature_matrix_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        "# Phase 8.1 — ML Feature Matrix Cross-Area Summary",
        "",
        "> Two independent feature profiles are built: a **dimension-level** profile "
        "(four analytical dimension scores) and an **indicator-level** profile "
        "(underlying indicators, no parent dimensions). The composite "
        "`walkability_score` is never used as a feature. Each profile uses its own "
        "independent completeness gate.",
        "",
        "| Study Area | Total Origins | Eligible | Excluded | Dimension Rows | Indicator Rows |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for a in summary["study_areas"]:
        lines.append(
            f"| {a['study_area_id']} | {a['total_origins']:,} | {a['eligible_origins']:,} | "
            f"{a['excluded_origins']:,} | {a['dimension_feature_rows']:,} | "
            f"{a['indicator_feature_rows']:,} |"
        )
    lines += ["", "## Exclusion Reasons", ""]
    for a in summary["study_areas"]:
        reasons = a["exclusion_reasons"]
        pretty = ", ".join(f"{k}: {v}" for k, v in reasons.items()) if reasons else "none"
        lines.append(f"- **{a['study_area_id']}**: {pretty}")

    lines += ["", "## Source Limitations & Observed Counts", ""]
    for a in summary["study_areas"]:
        lines.append(f"### {a['study_area_id']}")
        limitations = a.get("source_limitations") or {}
        documented = limitations.get("documented_context") or ["(none recorded)"]
        lines.append("")
        lines.append("Documented context (Phase 8.0; not newly verified at runtime):")
        lines.append("")
        for lim in documented:
            lines.append(f"- {lim}")
        observed = limitations.get("observed_source_counts")
        lines.append("")
        lines.append("Observed source counts (this run):")
        lines.append("")
        if observed:
            for key, value in observed.items():
                lines.append(f"- {key}: {value}")
        else:
            lines.append("- (not available)")
        lines.append("")

    lines += [
        "---",
        "",
        "No clustering model was trained. No supervised model was trained. "
        "No prediction target was created. The existing walkability formula and "
        "Phase 2–5 outputs remain unchanged.",
        "",
    ]
    md_path = out_dir / "feature_matrix_summary.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path


# ---------------------------------------------------------------------------
# Source loading + orchestration for a study area
# ---------------------------------------------------------------------------
def resolve_area_source_paths(area_id: str, root: Path | None = None) -> dict[str, Path]:
    """Return the Phase 8.1 source file paths for one study area (no I/O).

    Rejects any area not on the Phase 8.1 allowlist *before* touching disk.
    """
    assert_allowed_area(area_id)
    base = root or get_project_root()
    return {
        "dimension_scores": base / "data" / "processed" / "walkability" / f"{area_id}_dimension_scores.csv",
        "indicator_values": base / "data" / "processed" / "walkability" / f"{area_id}_indicator_values.csv",
        "origins": base / "data" / "processed" / "origins" / f"{area_id}_origins.gpkg",
        "population_by_origin": base / "data" / "processed" / "population" / f"{area_id}_population_by_origin.gpkg",
    }


#: Previously documented Phase 8.0 limitations, preserved as *documented
#: context* — these are NOT freshly verified runtime measurements.
SOURCE_LIMITATION_CONTEXT: dict[str, list[str]] = {
    "nasr_city": [
        "[Documented Phase 8.0 context, not a freshly verified runtime measurement] "
        "409 unsnapped origins are recorded in the full 1,454-origin grid.",
        "[Documented Phase 8.0 context, not a freshly verified runtime measurement] "
        "Isochrones were sampled at 250 of 1,045 valid origins; complete isochrone "
        "coverage is NOT claimed.",
    ],
    "obour_city": [
        "[Documented Phase 8.0 context, not a freshly verified runtime measurement] "
        "Only 19 mapped POIs across 3/5 categories were present in the OSM extract.",
        "Low accessibility may reflect incomplete OSM mapping, not an actual absence "
        "of services.",
        "Missing education or public-transport POIs must not be read as proof that "
        "these services do not exist.",
    ],
    "heliopolis": [
        "[Documented Phase 8.0 context, not a freshly verified runtime measurement] "
        "Smaller sample size; report the actual number of eligible origins.",
        "Results must not be assumed to generalize automatically to larger areas.",
    ],
}


def build_area_from_disk(
    area_id: str,
    root: Path | None = None,
) -> FeatureMatrixResult:
    """Load the raw sources for one area and build its feature matrices."""
    import geopandas as gpd

    assert_allowed_area(area_id)

    paths = resolve_area_source_paths(area_id, root)
    for name, path in paths.items():
        if not path.exists():
            raise FileNotFoundError(f"Missing Phase 8.1 source for {area_id} ({name}): {path}")

    dimension_df = pd.read_csv(paths["dimension_scores"])
    indicator_df = pd.read_csv(paths["indicator_values"])
    inventory_df = gpd.read_file(paths["origins"])
    population_df = gpd.read_file(paths["population_by_origin"])

    if "geometry" in getattr(inventory_df, "columns", []):
        inventory_df = pd.DataFrame(inventory_df.drop(columns="geometry"))
    if "geometry" in getattr(population_df, "columns", []):
        population_df = pd.DataFrame(population_df.drop(columns="geometry"))

    readable_paths = {k: str(v.relative_to(root or get_project_root())) for k, v in paths.items()}
    return build_area_feature_matrices(
        area_id=area_id,
        dimension_df=dimension_df,
        indicator_df=indicator_df,
        inventory_df=inventory_df,
        population_df=population_df,
        source_paths=readable_paths,
        source_limitation_context=SOURCE_LIMITATION_CONTEXT.get(area_id, []),
    )
