# Phase 8.2 — Feature Quality Analysis & Distribution Profiling

**Project:** 15-Minute City Walkability & Equity Scorer — Egypt  
**Generated (UTC):** 2026-12-12T16:11:35.448245+00:00  
**Active study areas:** heliopolis, nasr_city, obour_city

This is a descriptive, non-modelling stage. It inspects the validated
Phase 8.1 feature matrices only; it does not train models, impute,
scale, remove outliers, or modify any upstream dataset.

## 1. Methodology and thresholds

Two independent feature profiles are analysed separately and are never
merged:

- **Dimension level** (4 features): accessibility_score, connectivity_score, service_diversity_score, network_density_score
- **Indicator level** (11 features): acc_band_5m_score, acc_band_10m_score, acc_band_15m_score, local_real_nodes, local_intersections_3plus, intersection_density_per_sqkm, three_way_plus_pct, non_dead_end_pct, local_physical_length_km, local_network_density_km_per_sqkm, active_categories_15m

| Analysis | Method | Threshold / parameter |
| --- | --- | --- |
| Distribution | count/missing/mean/median/std/variance/min/max/q25/q75/IQR/skew/kurt/nunique/zero | n/a |
| Constant | unique count | <= 1 |
| Near-constant | dominant-value frequency | >= 0.95 |
| Low unique ratio | nunique / n | <= 0.01 |
| Very low variance | variance | <= 1.0e-12 |
| Outlier (IQR) | Tukey fences | k = 1.5 (extreme k = 3.0) |
| Outlier (Z-score) | |z| > threshold, n >= 30 | z = 3.0 |
| High correlation | |r| | >= 0.8 |

**Undefined statistics** (e.g. skewness with <3 samples, kurtosis with
<4 samples, variance with <2 samples) are reported as *n/a*, never
fabricated. Missing values are excluded from statistics and counted, never
replaced with zero.

## 2. Inputs and sample sizes

| Study area | Rows (dimension) | Rows (indicator) |
| --- | --- | --- |
| heliopolis | 140 | 140 |
| nasr_city | 1045 | 1045 |
| obour_city | 217 | 217 |

## 3. Per-area findings

### 3.1 heliopolis

#### dimension_level

| Feature | n | mean | median | std | IQR | skew | zero% | nunique | flags | IQR out% | Z out% |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| accessibility_score | 140 | 64.2095 | 71.1667 | 24.6726 | 31.7501 | -0.9645 | 2.86 | 85 | - | 2.86 | 0.00 |
| connectivity_score | 140 | 97.1872 | 100.0000 | 9.4354 | 1.3826 | -5.6417 | 0.00 | 57 | - | 17.86 | 2.14 |
| service_diversity_score | 140 | 70.0941 | 79.0049 | 26.4224 | 22.7111 | -1.5139 | 7.86 | 122 | - | 11.43 | 0.00 |
| network_density_score | 140 | 77.8784 | 82.7875 | 22.6711 | 33.9605 | -0.9770 | 0.00 | 105 | - | 2.14 | 0.00 |

No features were flagged as constant, near-constant, very-low-variance or low-uniqueness.

Highly correlated pairs (|r| >= 0.8):

- accessibility_score ~ service_diversity_score (pearson): r = 0.8594 — potential multicollinearity (not causation; pair retained).
- accessibility_score ~ network_density_score (pearson): r = 0.8150 — potential multicollinearity (not causation; pair retained).
- accessibility_score ~ network_density_score (spearman): r = 0.8082 — potential multicollinearity (not causation; pair retained).

#### indicator_level

| Feature | n | mean | median | std | IQR | skew | zero% | nunique | flags | IQR out% | Z out% |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| acc_band_5m_score | 140 | 28.4048 | 26.6667 | 20.4211 | 36.6667 | 0.2531 | 15.00 | 19 | - | 0.00 | 0.00 |
| acc_band_10m_score | 140 | 61.7619 | 66.6667 | 29.5407 | 46.6667 | -0.4672 | 3.57 | 23 | - | 0.00 | 0.00 |
| acc_band_15m_score | 140 | 80.0000 | 93.3333 | 27.3211 | 30.8333 | -1.4655 | 2.86 | 19 | - | 7.86 | 0.00 |
| local_real_nodes | 140 | 227.1357 | 215.0000 | 93.8228 | 94.5000 | 0.7343 | 0.00 | 104 | - | 8.57 | 0.00 |
| local_intersections_3plus | 140 | 205.2000 | 192.5000 | 94.0906 | 113.0000 | 0.7832 | 0.00 | 111 | - | 3.57 | 0.71 |
| intersection_density_per_sqkm | 140 | 261.2688 | 245.0985 | 119.7998 | 143.8760 | 0.7832 | 0.00 | 111 | - | 3.57 | 0.71 |
| three_way_plus_pct | 140 | 88.2363 | 90.5900 | 7.9943 | 8.9925 | -2.2910 | 0.00 | 131 | - | 2.14 | 2.14 |
| non_dead_end_pct | 140 | 89.1046 | 91.4650 | 7.7066 | 8.0925 | -2.2300 | 0.00 | 137 | - | 3.57 | 1.43 |
| local_physical_length_km | 140 | 15.9716 | 16.2553 | 5.3026 | 6.7538 | -0.3624 | 0.00 | 140 | - | 2.14 | 0.00 |
| local_network_density_km_per_sqkm | 140 | 20.3356 | 20.6970 | 6.7515 | 8.5992 | -0.3624 | 0.00 | 140 | - | 2.14 | 0.00 |
| active_categories_15m | 140 | 4.2357 | 5.0000 | 1.3709 | 1.0000 | -1.7608 | 2.86 | 6 | - | 15.00 | 2.86 |

No features were flagged as constant, near-constant, very-low-variance or low-uniqueness.

Highly correlated pairs (|r| >= 0.8):

- local_intersections_3plus ~ intersection_density_per_sqkm (pearson): r = 1.0000 — potential multicollinearity (not causation; pair retained).
- local_physical_length_km ~ local_network_density_km_per_sqkm (pearson): r = 1.0000 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ intersection_density_per_sqkm (spearman): r = 1.0000 — potential multicollinearity (not causation; pair retained).
- local_physical_length_km ~ local_network_density_km_per_sqkm (spearman): r = 1.0000 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_intersections_3plus (pearson): r = 0.9957 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ intersection_density_per_sqkm (pearson): r = 0.9957 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_intersections_3plus (spearman): r = 0.9907 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ intersection_density_per_sqkm (spearman): r = 0.9907 — potential multicollinearity (not causation; pair retained).
- three_way_plus_pct ~ non_dead_end_pct (pearson): r = 0.9850 — potential multicollinearity (not causation; pair retained).
- acc_band_15m_score ~ active_categories_15m (pearson): r = 0.9707 — potential multicollinearity (not causation; pair retained).
- three_way_plus_pct ~ non_dead_end_pct (spearman): r = 0.9634 — potential multicollinearity (not causation; pair retained).
- acc_band_10m_score ~ acc_band_15m_score (spearman): r = 0.8555 — potential multicollinearity (not causation; pair retained).
- acc_band_15m_score ~ active_categories_15m (spearman): r = 0.8500 — potential multicollinearity (not causation; pair retained).
- acc_band_10m_score ~ acc_band_15m_score (pearson): r = 0.8490 — potential multicollinearity (not causation; pair retained).
- intersection_density_per_sqkm ~ local_physical_length_km (spearman): r = 0.8452 — potential multicollinearity (not causation; pair retained).
- intersection_density_per_sqkm ~ local_network_density_km_per_sqkm (spearman): r = 0.8452 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ local_physical_length_km (spearman): r = 0.8452 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ local_network_density_km_per_sqkm (spearman): r = 0.8452 — potential multicollinearity (not causation; pair retained).
- intersection_density_per_sqkm ~ local_physical_length_km (pearson): r = 0.8397 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ local_physical_length_km (pearson): r = 0.8397 — potential multicollinearity (not causation; pair retained).
- intersection_density_per_sqkm ~ local_network_density_km_per_sqkm (pearson): r = 0.8397 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ local_network_density_km_per_sqkm (pearson): r = 0.8397 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_physical_length_km (pearson): r = 0.8338 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_network_density_km_per_sqkm (pearson): r = 0.8338 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_physical_length_km (spearman): r = 0.8330 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_network_density_km_per_sqkm (spearman): r = 0.8330 — potential multicollinearity (not causation; pair retained).
- acc_band_10m_score ~ local_physical_length_km (spearman): r = 0.8021 — potential multicollinearity (not causation; pair retained).
- acc_band_10m_score ~ local_network_density_km_per_sqkm (spearman): r = 0.8021 — potential multicollinearity (not causation; pair retained).


### 3.2 nasr_city

#### dimension_level

| Feature | n | mean | median | std | IQR | skew | zero% | nunique | flags | IQR out% | Z out% |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| accessibility_score | 1045 | 32.1295 | 27.3333 | 27.0364 | 51.6667 | 0.3556 | 22.20 | 208 | - | 0.00 | 0.00 |
| connectivity_score | 1045 | 90.7871 | 98.0603 | 16.7343 | 7.1149 | -2.2926 | 0.10 | 772 | - | 15.79 | 2.58 |
| service_diversity_score | 1045 | 33.5460 | 31.0918 | 32.5519 | 63.1604 | 0.3530 | 36.65 | 503 | - | 0.00 | 0.00 |
| network_density_score | 1045 | 77.8695 | 91.8159 | 27.7795 | 40.2192 | -1.0472 | 0.00 | 612 | - | 0.00 | 0.00 |

No features were flagged as constant, near-constant, very-low-variance or low-uniqueness.

Highly correlated pairs (|r| >= 0.8):

- accessibility_score ~ service_diversity_score (spearman): r = 0.8414 — potential multicollinearity (not causation; pair retained).
- connectivity_score ~ network_density_score (pearson): r = 0.8330 — potential multicollinearity (not causation; pair retained).
- accessibility_score ~ service_diversity_score (pearson): r = 0.8062 — potential multicollinearity (not causation; pair retained).

#### indicator_level

| Feature | n | mean | median | std | IQR | skew | zero% | nunique | flags | IQR out% | Z out% |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| acc_band_5m_score | 1045 | 12.2520 | 6.6667 | 15.1988 | 20.0000 | 1.2631 | 48.61 | 23 | - | 1.53 | 1.15 |
| acc_band_10m_score | 1045 | 28.5263 | 20.0000 | 27.5310 | 50.0000 | 0.6659 | 30.43 | 29 | - | 0.00 | 0.00 |
| acc_band_15m_score | 1045 | 42.2424 | 40.0000 | 34.2048 | 66.6667 | 0.2133 | 22.20 | 29 | - | 0.00 | 0.00 |
| local_real_nodes | 1045 | 260.1512 | 228.0000 | 168.6646 | 229.0000 | 0.7772 | 0.00 | 496 | - | 1.72 | 0.77 |
| local_intersections_3plus | 1045 | 220.0431 | 195.0000 | 145.8884 | 195.0000 | 0.7741 | 0.10 | 450 | - | 1.63 | 0.57 |
| intersection_density_per_sqkm | 1045 | 280.1675 | 248.2820 | 185.7509 | 248.2820 | 0.7741 | 0.10 | 450 | - | 1.63 | 0.57 |
| three_way_plus_pct | 1045 | 82.2090 | 84.1500 | 11.0425 | 11.7200 | -1.6616 | 0.10 | 853 | - | 5.74 | 1.24 |
| non_dead_end_pct | 1045 | 82.6826 | 84.4200 | 10.5375 | 10.9200 | -1.7314 | 0.10 | 850 | - | 4.69 | 1.72 |
| local_physical_length_km | 1045 | 17.2678 | 18.0280 | 7.6429 | 10.7770 | -0.1329 | 0.00 | 1042 | - | 0.00 | 0.00 |
| local_network_density_km_per_sqkm | 1045 | 21.9861 | 22.9540 | 9.7312 | 13.7220 | -0.1329 | 0.00 | 1026 | - | 0.00 | 0.00 |
| active_categories_15m | 1045 | 2.4699 | 2.0000 | 1.8581 | 3.0000 | 0.0207 | 22.20 | 6 | low_unique_ratio | 0.00 | 0.00 |

Variability flags and reasons:

- **active_categories_15m** → `low_unique_ratio`
  - Unique-value ratio 6/1045 = 0.005742 is below the threshold 0.01; effective variety is very low.

Highly correlated pairs (|r| >= 0.8):

- local_intersections_3plus ~ intersection_density_per_sqkm (pearson): r = 1.0000 — potential multicollinearity (not causation; pair retained).
- local_physical_length_km ~ local_network_density_km_per_sqkm (pearson): r = 1.0000 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ intersection_density_per_sqkm (spearman): r = 1.0000 — potential multicollinearity (not causation; pair retained).
- local_physical_length_km ~ local_network_density_km_per_sqkm (spearman): r = 1.0000 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_intersections_3plus (spearman): r = 0.9898 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ intersection_density_per_sqkm (spearman): r = 0.9898 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_intersections_3plus (pearson): r = 0.9887 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ intersection_density_per_sqkm (pearson): r = 0.9887 — potential multicollinearity (not causation; pair retained).
- three_way_plus_pct ~ non_dead_end_pct (spearman): r = 0.9859 — potential multicollinearity (not causation; pair retained).
- three_way_plus_pct ~ non_dead_end_pct (pearson): r = 0.9770 — potential multicollinearity (not causation; pair retained).
- acc_band_15m_score ~ active_categories_15m (spearman): r = 0.9761 — potential multicollinearity (not causation; pair retained).
- acc_band_15m_score ~ active_categories_15m (pearson): r = 0.9736 — potential multicollinearity (not causation; pair retained).
- intersection_density_per_sqkm ~ local_network_density_km_per_sqkm (spearman): r = 0.9530 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ local_network_density_km_per_sqkm (spearman): r = 0.9530 — potential multicollinearity (not causation; pair retained).
- intersection_density_per_sqkm ~ local_physical_length_km (spearman): r = 0.9530 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ local_physical_length_km (spearman): r = 0.9530 — potential multicollinearity (not causation; pair retained).
- intersection_density_per_sqkm ~ local_physical_length_km (pearson): r = 0.9313 — potential multicollinearity (not causation; pair retained).
- intersection_density_per_sqkm ~ local_network_density_km_per_sqkm (pearson): r = 0.9313 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ local_physical_length_km (pearson): r = 0.9313 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ local_network_density_km_per_sqkm (pearson): r = 0.9313 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_network_density_km_per_sqkm (spearman): r = 0.9292 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_physical_length_km (spearman): r = 0.9292 — potential multicollinearity (not causation; pair retained).
- acc_band_10m_score ~ acc_band_15m_score (spearman): r = 0.9181 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_physical_length_km (pearson): r = 0.9126 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_network_density_km_per_sqkm (pearson): r = 0.9126 — potential multicollinearity (not causation; pair retained).
- acc_band_10m_score ~ acc_band_15m_score (pearson): r = 0.9038 — potential multicollinearity (not causation; pair retained).
- acc_band_10m_score ~ active_categories_15m (spearman): r = 0.8827 — potential multicollinearity (not causation; pair retained).
- acc_band_10m_score ~ active_categories_15m (pearson): r = 0.8543 — potential multicollinearity (not causation; pair retained).


### 3.3 obour_city

#### dimension_level

| Feature | n | mean | median | std | IQR | skew | zero% | nunique | flags | IQR out% | Z out% |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| accessibility_score | 217 | 12.2135 | 8.0000 | 11.3174 | 15.3334 | 1.0169 | 17.51 | 47 | - | 2.30 | 0.00 |
| connectivity_score | 217 | 96.5603 | 100.0000 | 8.4210 | 1.2023 | -3.4550 | 0.00 | 68 | - | 22.58 | 2.77 |
| service_diversity_score | 217 | 19.1687 | 0.0000 | 25.4279 | 43.0677 | 0.7202 | 61.75 | 16 | - | 0.00 | 0.00 |
| network_density_score | 217 | 81.0936 | 90.3278 | 21.4949 | 33.9272 | -1.0137 | 0.00 | 144 | - | 0.46 | 0.46 |

No features were flagged as constant, near-constant, very-low-variance or low-uniqueness.

No feature pair reached |r| >= 0.8 for this profile.

#### indicator_level

| Feature | n | mean | median | std | IQR | skew | zero% | nunique | flags | IQR out% | Z out% |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| acc_band_5m_score | 217 | 2.4117 | 0.0000 | 5.5898 | 0.0000 | 2.6263 | 80.18 | 7 | - | 19.82 | 4.15 |
| acc_band_10m_score | 217 | 9.3548 | 6.6667 | 11.8371 | 16.6667 | 1.6314 | 42.86 | 10 | - | 2.30 | 2.30 |
| acc_band_15m_score | 217 | 17.8495 | 10.0000 | 15.9566 | 20.0000 | 0.8790 | 17.51 | 14 | - | 0.46 | 0.00 |
| local_real_nodes | 217 | 189.9447 | 177.0000 | 84.7742 | 129.0000 | 0.1353 | 0.00 | 163 | - | 0.00 | 0.00 |
| local_intersections_3plus | 217 | 176.8341 | 168.0000 | 81.8398 | 131.0000 | 0.1864 | 0.00 | 153 | - | 0.00 | 0.00 |
| intersection_density_per_sqkm | 217 | 225.1522 | 213.9040 | 104.2017 | 166.7940 | 0.1864 | 0.00 | 153 | - | 0.00 | 0.00 |
| three_way_plus_pct | 217 | 92.3959 | 94.0100 | 7.1763 | 10.2600 | -1.1034 | 0.00 | 180 | - | 1.38 | 0.92 |
| non_dead_end_pct | 217 | 94.1896 | 95.1700 | 5.4642 | 6.9600 | -1.3476 | 0.00 | 175 | - | 2.77 | 0.46 |
| local_physical_length_km | 217 | 17.0463 | 17.7358 | 5.4922 | 7.9917 | -0.2831 | 0.00 | 217 | - | 0.00 | 0.00 |
| local_network_density_km_per_sqkm | 217 | 21.7041 | 22.5820 | 6.9928 | 10.1760 | -0.2831 | 0.00 | 213 | - | 0.00 | 0.00 |
| active_categories_15m | 217 | 1.3963 | 1.0000 | 0.9952 | 1.0000 | 0.4180 | 17.51 | 5 | - | 0.92 | 0.00 |

No features were flagged as constant, near-constant, very-low-variance or low-uniqueness.

Highly correlated pairs (|r| >= 0.8):

- local_intersections_3plus ~ intersection_density_per_sqkm (pearson): r = 1.0000 — potential multicollinearity (not causation; pair retained).
- local_physical_length_km ~ local_network_density_km_per_sqkm (pearson): r = 1.0000 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ intersection_density_per_sqkm (spearman): r = 1.0000 — potential multicollinearity (not causation; pair retained).
- local_physical_length_km ~ local_network_density_km_per_sqkm (spearman): r = 1.0000 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_intersections_3plus (spearman): r = 0.9868 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ intersection_density_per_sqkm (spearman): r = 0.9868 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_intersections_3plus (pearson): r = 0.9860 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ intersection_density_per_sqkm (pearson): r = 0.9860 — potential multicollinearity (not causation; pair retained).
- three_way_plus_pct ~ non_dead_end_pct (spearman): r = 0.9268 — potential multicollinearity (not causation; pair retained).
- acc_band_15m_score ~ active_categories_15m (pearson): r = 0.9247 — potential multicollinearity (not causation; pair retained).
- intersection_density_per_sqkm ~ local_physical_length_km (spearman): r = 0.9242 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ local_physical_length_km (spearman): r = 0.9242 — potential multicollinearity (not causation; pair retained).
- intersection_density_per_sqkm ~ local_network_density_km_per_sqkm (spearman): r = 0.9241 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ local_network_density_km_per_sqkm (spearman): r = 0.9241 — potential multicollinearity (not causation; pair retained).
- acc_band_15m_score ~ active_categories_15m (spearman): r = 0.9181 — potential multicollinearity (not causation; pair retained).
- intersection_density_per_sqkm ~ local_physical_length_km (pearson): r = 0.9130 — potential multicollinearity (not causation; pair retained).
- intersection_density_per_sqkm ~ local_network_density_km_per_sqkm (pearson): r = 0.9130 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ local_physical_length_km (pearson): r = 0.9130 — potential multicollinearity (not causation; pair retained).
- local_intersections_3plus ~ local_network_density_km_per_sqkm (pearson): r = 0.9130 — potential multicollinearity (not causation; pair retained).
- three_way_plus_pct ~ non_dead_end_pct (pearson): r = 0.9126 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_physical_length_km (spearman): r = 0.8881 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_network_density_km_per_sqkm (spearman): r = 0.8880 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_physical_length_km (pearson): r = 0.8758 — potential multicollinearity (not causation; pair retained).
- local_real_nodes ~ local_network_density_km_per_sqkm (pearson): r = 0.8758 — potential multicollinearity (not causation; pair retained).


## 4. Cross-area comparison

Sample sizes differ by area and are reported alongside every statistic:

| Profile | Feature | heliopolis mean | nasr_city mean | obour_city mean | mean range |
| --- | --- | --- | --- | --- | --- |
| dimension_level | accessibility_score | 64.2095 | 32.1295 | 12.2135 | 51.9960 |
| dimension_level | connectivity_score | 97.1872 | 90.7871 | 96.5603 | 6.4001 |
| dimension_level | service_diversity_score | 70.0941 | 33.5460 | 19.1687 | 50.9254 |
| dimension_level | network_density_score | 77.8784 | 77.8695 | 81.0936 | 3.2241 |
| indicator_level | acc_band_5m_score | 28.4048 | 12.2520 | 2.4117 | 25.9931 |
| indicator_level | acc_band_10m_score | 61.7619 | 28.5263 | 9.3548 | 52.4071 |
| indicator_level | acc_band_15m_score | 80.0000 | 42.2424 | 17.8495 | 62.1505 |
| indicator_level | local_real_nodes | 227.1357 | 260.1512 | 189.9447 | 70.2065 |
| indicator_level | local_intersections_3plus | 205.2000 | 220.0431 | 176.8341 | 43.2090 |
| indicator_level | intersection_density_per_sqkm | 261.2688 | 280.1675 | 225.1522 | 55.0154 |
| indicator_level | three_way_plus_pct | 88.2363 | 82.2090 | 92.3959 | 10.1869 |
| indicator_level | non_dead_end_pct | 89.1046 | 82.6826 | 94.1896 | 11.5071 |
| indicator_level | local_physical_length_km | 15.9716 | 17.2678 | 17.0463 | 1.2962 |
| indicator_level | local_network_density_km_per_sqkm | 20.3356 | 21.9861 | 21.7041 | 1.6505 |
| indicator_level | active_categories_15m | 4.2357 | 2.4699 | 1.3963 | 2.8394 |

- **dimension_level** sample sizes: heliopolis=140, nasr_city=1045, obour_city=217.
- **indicator_level** sample sizes: heliopolis=140, nasr_city=1045, obour_city=217.

## 5. Figures

Produced 20 figures under `data/processed/ml/feature_quality/figures/`.

- `heliopolis_dimension_distributions.png`
- `heliopolis_dimension_boxplots.png`
- `heliopolis_dimension_correlation_heatmaps.png`
- `heliopolis_indicator_distributions.png`
- `heliopolis_indicator_boxplots.png`
- `heliopolis_indicator_correlation_heatmaps.png`
- `nasr_city_dimension_distributions.png`
- `nasr_city_dimension_boxplots.png`
- `nasr_city_dimension_correlation_heatmaps.png`
- `nasr_city_indicator_distributions.png`
- `nasr_city_indicator_boxplots.png`
- `nasr_city_indicator_correlation_heatmaps.png`
- `obour_city_dimension_distributions.png`
- `obour_city_dimension_boxplots.png`
- `obour_city_dimension_correlation_heatmaps.png`
- `obour_city_indicator_distributions.png`
- `obour_city_indicator_boxplots.png`
- `obour_city_indicator_correlation_heatmaps.png`
- `cross_area_dimension_mean_comparison.png`
- `cross_area_indicator_mean_comparison.png`

## 6. Scientific limitations

- Outlier detection (IQR/Z-score) is descriptive only. Skewed and
  spatially heterogeneous distributions can generate observations that are
  statistically extreme yet entirely legitimate; outliers are **not**
  errors and are **not** removed, clipped or winsorized.
- Correlation is not causation, and these observations are spatially
  correlated; origins are **not** independent samples. Correlation
  structure must not be over-interpreted and no feature is removed on the
  basis of correlation alone.
- Cross-area differences reflect *measured/covered* data, not confirmed
  real-world differences. The following documented coverage limitations are
  preserved verbatim from the Phase 8.0 audit:

  - Heliopolis has a relatively small eligible sample; results must not be assumed to generalize automatically to larger areas.
  - Nasr City isochrone coverage is incomplete (sampled) and must not be assumed to cover every eligible origin.
  - Obour City has limited mapped POI coverage: 19 POIs across 3 of 5 categories. Low observed accessibility must not be interpreted as confirmed real-world service absence.

- No missing observations were fabricated and no unobserved service
  availability was inferred.

## 7. Recommendations for Phase 8.3 — Spatial Validation Design

1. Carry forward the variability flags so Phase 8.3 can decide — explicitly
   and with justification — whether flagged features enter clustering.
2. Treat any feature pair at or above the correlation threshold as a
   multicollinearity candidate for dimension-reduction or feature-choice
   discussion, not as an automatic removal.
3. Design clustering validation to respect spatial autocorrelation (e.g.
   spatially blocked resampling) rather than assuming independent origins.
4. Keep per-area sample sizes visible in all downstream comparisons; do not
   pool areas without accounting for unequal coverage (Heliopolis small,
   Nasr City partially sampled, Obour City sparse POI coverage).
5. Retain the descriptive outlier lists for sensitivity review, but do not
   delete or clip observations in the source matrices.

---

Phase 8.2 is a descriptive analytical stage. No models were trained, no
imputation/scaling was applied, no observations were removed, and no upstream
dataset or Phase 8.1 artifact was modified.
