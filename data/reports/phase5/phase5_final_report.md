# Phase 5 Final Spatial Equity Comparison Report

> **Methodological Caveats**: Results reflect 2020 modeled WorldPop counts linked to OSM facilities. Obour City (`EG1413`) reflects only the administrative Qism with 19 mapped POIs; low mapped accessibility does not prove real-world absence. Comparisons are descriptive, not causal.

| Study Area | Allocated Pop | PW Walkability (vs Unweighted) | PW 15m POIs | 15m >=1 POI (%) | Gini (Acc) | Standard Theil T | Positive-Access-Only Theil T (Conditional Diagnostic) | Zero-Access Pop (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Nasr City | 624,116 | 65.123 (53.292) | 42.806 | 89.84% | 0.3287 | 0.223398 | 0.116288 | 10.16% |
| Heliopolis (Misr El Gedida) | 126,178 | 76.572 (74.716) | 45.033 | 98.25% | 0.191 | 0.079863 | 0.062234 | 1.75% |
| Obour City | 53,549 | 39.919 (40.8) | 2.026 | 73.93% | 0.5255 | 0.506396 | 0.204344 | 26.07% |

> **Theil T Note**: Standard Population-Weighted Theil T retains zero-access population in the total population denominator $W = \sum w_i$ and mean $\mu$ (with $0 \cdot \ln(0) = 0$). `Positive-Access-Only Theil T` is a conditional diagnostic computed strictly over $v_i > 0$ and must not be interpreted as population-wide inequality.
