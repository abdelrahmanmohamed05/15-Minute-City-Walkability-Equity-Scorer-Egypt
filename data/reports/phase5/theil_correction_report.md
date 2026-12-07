# Phase 5 — Theil T Mathematical Correction Report

**Date**: 2026-12-07  
**Final Verdict**: **PASS**

---

## 1. Original Implementation & Mathematical Interpretation
The original `weighted_theil()` in `geospatial/equity/inequality.py` filtered out zero-access observations (`v_i == 0`) and renormalized weights over positive observations only (`wp = w[v > 0] / sum(w[v > 0])`). That computed a **conditional positive-access Theil** rather than the standard population-wide Theil T, understating inequality whenever zero-access population existed.

## 2. Corrected Standard Weighted Theil T Formula
For all valid observations (retaining `v_i == 0` in $W = \sum_i w_i$ and $\mu = \frac{\sum_i w_i v_i}{W}$, and excluding only missing/NaN observations):
$$T = \sum_{i: v_i > 0} \frac{w_i}{W} \frac{v_i}{\mu} \ln\left(\frac{v_i}{\mu}\right)$$
with zero-valued observations contributing `0` via $\lim_{x \to 0^+} x \ln(x) = 0$. The old conditional metric is now exposed separately as `theil_positive_access_only`, alongside `zero_value_pop_pct`.

## 3. Independent Mathematical Reference Tests (`tests/test_phase5_pipeline.py`)
- **Equal values** (`[50, 50, 50]`, weights `[100, 200, 300]`): `theil_t == 0.0` — **PASSED**
- **Unequal with zero access** (`[0, 20, 80, 100]`, equal weights `[100, 100, 100, 100]`): `theil_t == 0.442946` (within `1e-5` of analytical `0.442946`), `zero_value_pop_pct == 25.0%` — **PASSED**
- **Unequal without zero access** (`[20, 80, 100]`, weights `[100, 200, 100]`): matches exact analytical value (`mu = 70.0`) — **PASSED**
- **Weight scaling invariance** (`weights * 7.5`): `theil_t` invariant to `1e-6` — **PASSED**
- **Missing values (`np.nan`, weight `500`)**: excluded consistently without being treated as zero — **PASSED**

## 4. Corrected Area Theil T Values (Recomputed Read-Only from Existing CSVs)

| Study Area | Zero-Access Pop (%) | **Corrected Standard Theil T** | Previous Conditional `theil_positive_access_only` |
| --- | ---: | ---: | ---: |
| **Nasr City** | 10.16% | **0.223398** | 0.116288 |
| **Heliopolis** | 1.75% | **0.079863** | 0.062234 |
| **Obour City** | 26.07% | **0.506396** | 0.204344 |

*(Computed directly from existing `data/processed/equity/{area}_population_weighted_accessibility.csv` without rerunning the Phase 5 pipeline.)*

## 5. Files Modified
- `geospatial/equity/inequality.py`
- `tests/test_phase5_pipeline.py`
- `docs/phase5_methodology.md`
- `data/reports/phase5/phase5_methodology.md`
- `data/reports/phase5/phase5_independent_audit.md`
- `data/reports/phase5/theil_correction_report.md` (new report)

## 6. Test Results
Ran `geospatial\.venv\Scripts\python.exe -m pytest tests\test_phase2_pipeline.py tests\test_phase3_pipeline.py tests\test_phase4_pipeline.py tests\test_phase5_pipeline.py -v`:
- **33 passed in 9.01s** (0 failed, 0 skipped).

## 7. Data Integrity Confirmation
- **Phase 2–4 processed files**: `75/75` SHA-256 checksums verified (`0` mismatches).
- **Phase 5 population allocation & equity GeoPackages/CSVs**: Untouched (full Phase 5 pipeline was not rerun).
- **Other inequality metrics**: `weighted_gini`, `lorenz_curve_df`, `weighted_atkinson`, and `quantile_gap` were not modified.
