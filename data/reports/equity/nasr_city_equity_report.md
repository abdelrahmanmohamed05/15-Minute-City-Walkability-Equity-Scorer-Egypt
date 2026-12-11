# Spatial Equity Report: Nasr City (`nasr_city`)

- **Admin Definition**: Union of official Egyptian ADM2 units 'قسم أول مدينة نصر' (EG0126) and 'قسم ثان مدينة نصر' (EG0127)
- **Valid Allocated Population**: 624,115.83
- **Pop-Weighted Reachable POIs (5 / 10 / 15m)**: {'5m': 4.595, '10m': 18.148, '15m': 42.806}
- **Pop-Weighted Accessibility Score (0–100)**: 45.967
- **Pop-Weighted vs. Unweighted Walkability Score**: 65.123 vs. 53.292 (score pop coverage: 100.0%)

## Population Coverage
- **5m**: 66.05% >=1 POI | 41.87% >=3 POIs
- **10m**: 83.58% >=1 POI | 75.62% >=3 POIs
- **15m**: 89.84% >=1 POI | 84.2% >=3 POIs

## Inequality Metrics (Accessibility Score)
- **Gini (Accessibility Score)**: 0.3287 | **Gini (15m POIs)**: 0.5776
- **Standard Population-Weighted Theil T**: 0.223398 (Zero-Access Population: 10.16%; Positive-Access-Only Theil T (Conditional Diagnostic): 0.116288)
- **Atkinson (eps=0.5 / 1.0)**: 0.1607 / None
- **Bottom 20% vs. Top 20% Mean (Gap)**: {'bottom_mean': 5.209, 'top_mean': 78.246, 'abs_gap': 73.037, 'top_to_bottom_ratio': 15.022}

## Underserved Population Scenarios
- **zero_access_15m**: 63,394 people (10.16%, 232 origins)
- **below_minimum_service_target**: 98,599 people (15.8%, 327 origins)
- **low_accessibility_score**: 184,266 people (29.52%, 544 origins)
- **low_walkability_and_poor_access**: 83,371 people (13.36%, 319 origins)
