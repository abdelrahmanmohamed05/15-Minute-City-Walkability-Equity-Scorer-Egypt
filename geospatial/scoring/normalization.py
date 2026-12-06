"""Reusable reference-threshold normalization utilities for Phase 4 scoring."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd


def capped_ratio_score(value: Any, threshold: float) -> float | None:
    """Normalize `value` to [0, 100] via `min(value / threshold, 1.0) * 100`.

    Returns `None` for missing/NaN inputs so missing indicators are never silently
    imputed as zero. Raises `ValueError` for non-positive thresholds or negative values.
    """
    if threshold <= 0 or not math.isfinite(threshold):
        raise ValueError(f"Normalization threshold must be positive and finite, got {threshold}")
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num):
        return None
    if num < 0:
        raise ValueError(f"Indicator value cannot be negative, got {num}")
    return round(min(num / threshold, 1.0) * 100.0, 4)


def capped_ratio_series(series: pd.Series, threshold: float) -> pd.Series:
    """Vectorized-safe `capped_ratio_score` preserving NaNs for missing values."""
    return series.apply(lambda v: capped_ratio_score(v, threshold)).astype(float)
