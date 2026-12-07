"""Population-weighted spatial inequality metrics (Gini, Lorenz, Theil, Atkinson, quantile gaps)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd


def _clean_weighted_arrays(
    values: np.ndarray | pd.Series,
    weights: np.ndarray | pd.Series,
) -> tuple[np.ndarray, np.ndarray]:
    """Filter to finite non-negative values with strictly positive population weights."""
    v = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    mask = np.isfinite(v) & np.isfinite(w) & (w > 0) & (v >= 0)
    return v[mask], w[mask]


def weighted_mean(values: np.ndarray | pd.Series, weights: np.ndarray | pd.Series) -> float | None:
    """Compute population-weighted mean `sum(w * v) / sum(w)`."""
    v, w = _clean_weighted_arrays(values, weights)
    if len(v) == 0 or w.sum() <= 0:
        return None
    return float(np.sum(w * v) / np.sum(w))


def weighted_gini(values: np.ndarray | pd.Series, weights: np.ndarray | pd.Series) -> float | None:
    """Compute population-weighted Gini coefficient in [0, 1].

    Higher `values` represent better accessibility. Zero accessibility values are
    included; returns `None` if total weight <= 0, fewer than 2 observations, or mean <= 0.
    """
    v, w = _clean_weighted_arrays(values, weights)
    if len(v) < 2 or w.sum() <= 0:
        return None
    mu = float(np.sum(w * v) / np.sum(w))
    if mu <= 0:
        return None

    order = np.argsort(v, kind="mergesort")
    v_s = v[order]
    w_s = w[order]
    w_norm = w_s / np.sum(w_s)
    cum_w = np.cumsum(w_norm)
    cum_wv = np.cumsum(w_norm * v_s) / mu

    # Trapezoidal area under Lorenz curve: B = sum((cum_w[i] - cum_w[i-1]) * (cum_wv[i] + cum_wv[i-1]) / 2)
    x = np.concatenate(([0.0], cum_w))
    y = np.concatenate(([0.0], cum_wv))
    area_under_lorenz = float(np.sum((x[1:] - x[:-1]) * (y[1:] + y[:-1]) * 0.5))
    gini = 1.0 - 2.0 * area_under_lorenz
    return round(min(max(gini, 0.0), 1.0), 4)


def lorenz_curve_df(values: np.ndarray | pd.Series, weights: np.ndarray | pd.Series) -> pd.DataFrame:
    """Return sorted Lorenz curve coordinates (`cum_pop_share`, `cum_access_share`)."""
    v, w = _clean_weighted_arrays(values, weights)
    if len(v) == 0 or w.sum() <= 0 or np.sum(w * v) <= 0:
        return pd.DataFrame({"cum_pop_share": [0.0, 1.0], "cum_access_share": [0.0, 1.0]})

    order = np.argsort(v, kind="mergesort")
    v_s = v[order]
    w_s = w[order]
    cum_p = np.cumsum(w_s) / np.sum(w_s)
    cum_a = np.cumsum(w_s * v_s) / np.sum(w_s * v_s)
    return pd.DataFrame(
        {
            "cum_pop_share": np.concatenate(([0.0], np.round(cum_p, 6))),
            "cum_access_share": np.concatenate(([0.0], np.round(cum_a, 6))),
            "value_sorted": np.concatenate(([0.0], np.round(v_s, 4))),
        }
    )


def weighted_theil(
    values: np.ndarray | pd.Series,
    weights: np.ndarray | pd.Series,
) -> dict[str, Any]:
    """Compute standard population-weighted Theil T index across all valid observations.

    Zero-access observations (v_i == 0) are retained in the total population denominator
    W = sum(w_i) and weighted mean mu = sum(w_i * v_i) / W, and contribute 0 to the sum
    via lim_{x->0+} x * ln(x) = 0. Missing/NaN observations are excluded prior to weighting.
    Also reports `theil_positive_access_only` (conditional on v_i > 0) for diagnostics.
    """
    v, w = _clean_weighted_arrays(values, weights)
    total_w = float(w.sum()) if len(w) else 0.0
    pos = v > 0
    if total_w <= 0 or not np.any(pos):
        return {
            "theil_t": None,
            "theil_positive_access_only": None,
            "zero_value_pop_pct": 100.0 if total_w > 0 else None,
        }

    zero_pop_pct = round(100.0 * float(w[~pos].sum()) / total_w, 2)
    w_norm_all = w / total_w
    mu_all = float(np.sum(w_norm_all * v))
    if mu_all <= 0:
        return {
            "theil_t": None,
            "theil_positive_access_only": None,
            "zero_value_pop_pct": zero_pop_pct,
        }

    ratio_pos = v[pos] / mu_all
    theil_std = float(np.sum(w_norm_all[pos] * ratio_pos * np.log(ratio_pos)))

    # Conditional positive-access-only Theil (kept separately for diagnostic comparison)
    wp_norm = w[pos] / float(w[pos].sum())
    mu_pos = float(np.sum(wp_norm * v[pos]))
    ratio_cond = v[pos] / mu_pos
    theil_cond = float(np.sum(wp_norm * ratio_cond * np.log(ratio_cond)))

    return {
        "theil_t": round(max(theil_std, 0.0), 6),
        "theil_positive_access_only": round(max(theil_cond, 0.0), 6),
        "zero_value_pop_pct": zero_pop_pct,
    }


def weighted_atkinson(
    values: np.ndarray | pd.Series,
    weights: np.ndarray | pd.Series,
    epsilon: float = 0.5,
) -> float | None:
    """Compute population-weighted Atkinson inequality index for aversion `epsilon`."""
    v, w = _clean_weighted_arrays(values, weights)
    if len(v) == 0 or w.sum() <= 0:
        return None
    w_norm = w / np.sum(w)
    mu = float(np.sum(w_norm * v))
    if mu <= 0:
        return None

    if math.isclose(epsilon, 1.0):
        if np.any(v <= 0):
            return None  # Undefined / degenerate at zero for epsilon >= 1
        geom_mean = float(np.exp(np.sum(w_norm * np.log(v))))
        return round(min(max(1.0 - geom_mean / mu, 0.0), 1.0), 4)

    if epsilon > 1.0 and np.any(v <= 0):
        return None

    ede = float(np.sum(w_norm * (v ** (1.0 - epsilon))) ** (1.0 / (1.0 - epsilon)))
    return round(min(max(1.0 - ede / mu, 0.0), 1.0), 4)


def quantile_gap(
    values: np.ndarray | pd.Series,
    weights: np.ndarray | pd.Series,
    q: float = 0.20,
) -> dict[str, Any]:
    """Compute bottom-q and top-q population-weighted mean accessibility and gap."""
    v, w = _clean_weighted_arrays(values, weights)
    if len(v) < 2 or w.sum() <= 0:
        return {"bottom_mean": None, "top_mean": None, "abs_gap": None, "top_to_bottom_ratio": None}

    order = np.argsort(v, kind="mergesort")
    v_s, w_s = v[order], w[order]
    total_w = float(np.sum(w_s))
    target_w = total_w * q

    def _tail_mean(vals: np.ndarray, wts: np.ndarray, cap_w: float) -> float:
        acc_w = 0.0
        acc_wv = 0.0
        for val, wt in zip(vals, wts):
            if acc_w >= cap_w:
                break
            take = min(float(wt), cap_w - acc_w)
            acc_w += take
            acc_wv += take * float(val)
        return acc_wv / acc_w if acc_w > 0 else 0.0

    bottom_m = _tail_mean(v_s, w_s, target_w)
    top_m = _tail_mean(v_s[::-1], w_s[::-1], target_w)
    ratio = round(top_m / bottom_m, 3) if bottom_m > 0 else None
    return {
        "bottom_mean": round(bottom_m, 3),
        "top_mean": round(top_m, 3),
        "abs_gap": round(top_m - bottom_m, 3),
        "top_to_bottom_ratio": ratio,
    }
