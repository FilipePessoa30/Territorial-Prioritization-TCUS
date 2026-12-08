**Scalability measurements.**

| scale | units | rep | directed_pairs | variables | time_extremes_s | time_dominance_s | time_ranks_s | solver_calls | inconclusive | rank_endpoints_unattained | excluded_units_zero_households | classification_counts | tract_rows | lp_time_median_s | lp_time_max_s | exact_certificate_ok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| administrative_regions | 8 | 0 | 56.000 | 4979 | 25.268 | 0.021 | 0.039 | 48.000 | 0.000 | 0.000 |  |  |  |  |  |  |
| administrative_regions | 8 | 1 | 56.000 | 4979 | 28.931 | 0.021 | 0.043 | 48.000 | 0.000 | 0.000 |  |  |  |  |  |  |
| administrative_regions | 8 | 2 | 56.000 | 4979 | 23.578 | 0.023 | 0.021 | 48.000 | 0.000 | 0.000 |  |  |  |  |  |  |
| administrative_regions | 16 | 0 | 240.000 | 4979 | 41.272 | 2.046 | 1.527 | 104.000 | 0.000 | 0.000 |  |  |  |  |  |  |
| administrative_regions | 16 | 1 | 240.000 | 4979 | 48.083 | 2.847 | 0.129 | 101.000 | 0.000 | 0.000 |  |  |  |  |  |  |
| administrative_regions | 16 | 2 | 240.000 | 4979 | 46.329 | 0.092 | 0.092 | 96.000 | 0.000 | 0.000 |  |  |  |  |  |  |
| administrative_regions | 24 | 0 | 552.000 | 4979 | 70.651 | 2.354 | 0.245 | 149.000 | 0.000 | 0.000 |  |  |  |  |  |  |
| administrative_regions | 24 | 1 | 552.000 | 4979 | 62.942 | 2.394 | 1.530 | 152.000 | 0.000 | 0.000 |  |  |  |  |  |  |
| administrative_regions | 24 | 2 | 552.000 | 4979 | 65.922 | 2.768 | 0.240 | 149.000 | 0.000 | 0.000 |  |  |  |  |  |  |
| administrative_regions | 32 | 0 | 992.000 | 4979 | 90.436 | 2.690 | 1.739 | 200.000 | 0.000 | 0.000 |  |  |  |  |  |  |
| neighbourhoods (stress test; SPI inherited from region) | 161 | 0 | 25760.000 | 4979 | 546.607 | 27.580 | 44.261 | 997.000 | 0.000 | 0.000 | 0.000 | {"nondominance_demonstrated_by_witness": 12604, "dominance_certified": 12604, "equality_certified": 318, "incomparability_by_feasible_reversal": 234} |  |  |  |  |
| masked_public_instance_5pct | 32 | 0 |  | 2829 |  |  |  |  |  |  |  |  | 2484.000 | 0.066 | 0.074 | True |
| masked_public_instance_10pct | 32 | 0 |  | 5657 |  |  |  |  |  |  |  |  | 4406.000 | 0.132 | 0.151 | True |
| masked_public_instance_20pct | 32 | 0 |  | 11315 |  |  |  |  |  |  |  |  | 6945.000 | 0.446 | 0.460 | True |
| masked_public_instance_30pct | 32 | 0 |  | 16972 |  |  |  |  |  |  |  |  | 8316.000 | 1.273 | 1.585 | True |
| real_suppressed_instance | 32 | 0 |  | 4979 |  |  |  |  |  |  |  |  | 4045.000 |  |  |  |
