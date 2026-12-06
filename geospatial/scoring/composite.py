"""Composite Walkability Score calculation, classification, and missing-data policy."""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np
import pandas as pd

from geospatial.config.loader import WalkabilityConfig

DIMENSION_COLUMN_MAP = {
    "accessibility": "accessibility_score",
    "connectivity": "connectivity_score",
    "service_diversity": "service_diversity_score",
    "network_density": "network_density_score",
}


def classify_score(score: float | None, classifications: list[dict[str, Any]]) -> str:
    """Classify a 0–100 walkability score into configured categories."""
    if score is None or not math.isfinite(score):
        return "Incomplete"
    for band in classifications:
        if float(band["min_score"]) <= score <= float(band["max_score"]):
            return str(band["label"])
    return "Unclassified"


def compute_composite_scores(
    dim_df: pd.DataFrame,
    walk_cfg: WalkabilityConfig,
    weights_override: dict[str, float] | None = None,
) -> pd.DataFrame:
    """Compute composite walkability score under conservative missing-data policy."""
    weights = weights_override or walk_cfg.dimension_weights
    dim_names = list(weights.keys())
    weights_json = json.dumps(weights, sort_keys=True)

    scores: list[float] = []
    classes: list[str] = []
    completeness: list[str] = []
    missing_dims_col: list[str] = []
    active_weights_col: list[str] = []

    for _, row in dim_df.iterrows():
        missing = []
        vals: dict[str, float] = {}
        for d in dim_names:
            col = DIMENSION_COLUMN_MAP[d]
            val = row.get(col)
            if val is None or not (isinstance(val, (int, float, np.number)) and math.isfinite(float(val))):
                missing.append(d)
            else:
                vals[d] = float(val)

        if missing:
            scores.append(np.nan)
            classes.append("Incomplete")
            completeness.append("incomplete")
            missing_dims_col.append(",".join(missing))
            active_weights_col.append(json.dumps({k: weights[k] for k in dim_names if k not in missing}, sort_keys=True))
        else:
            comp = sum(weights[d] * vals[d] for d in dim_names)
            comp = round(min(max(comp, 0.0), 100.0), 4)
            scores.append(comp)
            classes.append(classify_score(comp, walk_cfg.classifications))
            completeness.append("complete")
            missing_dims_col.append("")
            active_weights_col.append(weights_json)

    return pd.DataFrame(
        {
            "walkability_score": scores,
            "walkability_class": classes,
            "score_completeness": completeness,
            "missing_dimensions": missing_dims_col,
            "active_weights": active_weights_col,
        },
        index=dim_df.index,
    )
