"""Weight sensitivity analysis for Phase 4 Walkability Scoring."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from geospatial.config.loader import WalkabilityConfig
from geospatial.scoring.composite import compute_composite_scores


def run_sensitivity_analysis(
    dim_df: pd.DataFrame,
    walk_cfg: WalkabilityConfig,
) -> pd.DataFrame:
    """Evaluate configured weight scenarios and compute Spearman rank correlation vs baseline."""
    scenarios = walk_cfg.sensitivity_scenarios
    if "baseline" not in scenarios:
        raise ValueError("sensitivity_scenarios must include 'baseline'")

    base_res = compute_composite_scores(dim_df, walk_cfg, weights_override=scenarios["baseline"])
    base_scores = base_res["walkability_score"]
    valid_mask = base_scores.notna()

    rows: list[dict[str, Any]] = []
    for name, weights in scenarios.items():
        res = compute_composite_scores(dim_df, walk_cfg, weights_override=weights)
        s = res["walkability_score"]
        s_valid = s[valid_mask]
        b_valid = base_scores[valid_mask]

        if len(s_valid) >= 3 and s_valid.std() > 0 and b_valid.std() > 0:
            rho, pval = spearmanr(b_valid.to_numpy(), s_valid.to_numpy())
            rho_val = round(float(rho), 4)
            pval_val = round(float(pval), 6)
        else:
            rho_val = 1.0 if name == "baseline" else np.nan
            pval_val = 0.0 if name == "baseline" else np.nan

        mean_abs_delta = float((s_valid - b_valid).abs().mean()) if not s_valid.empty else np.nan
        max_abs_delta = float((s_valid - b_valid).abs().max()) if not s_valid.empty else np.nan

        rows.append(
            {
                "scenario": name,
                "w_accessibility": weights["accessibility"],
                "w_connectivity": weights["connectivity"],
                "w_service_diversity": weights["service_diversity"],
                "w_network_density": weights["network_density"],
                "valid_origins": int(len(s_valid)),
                "mean_score": round(float(s_valid.mean()), 3) if not s_valid.empty else None,
                "median_score": round(float(s_valid.median()), 3) if not s_valid.empty else None,
                "std_score": round(float(s_valid.std()), 3) if not s_valid.empty else None,
                "min_score": round(float(s_valid.min()), 3) if not s_valid.empty else None,
                "max_score": round(float(s_valid.max()), 3) if not s_valid.empty else None,
                "mean_abs_delta_vs_baseline": round(mean_abs_delta, 3) if not np.isnan(mean_abs_delta) else None,
                "max_abs_delta_vs_baseline": round(max_abs_delta, 3) if not np.isnan(max_abs_delta) else None,
                "spearman_rho_vs_baseline": rho_val if not (isinstance(rho_val, float) and np.isnan(rho_val)) else None,
                "spearman_p_value": pval_val if not (isinstance(pval_val, float) and np.isnan(pval_val)) else None,
            }
        )

    return pd.DataFrame(rows)
