**Normalisations: certified (frozen parameters) vs observed (recomputed).**

| configuration | evidence_type | kendall_tau_b_vs_canonical | certified_dominance | inconclusive_directed | robust_top3 | robust_top10_size | mean_rank_interval_width |
|---|---|---|---|---|---|---|---|
| N0_minmax_fixed_balanced | certified (exact) | 0.882 | 494.000 | 0.000 | 26;27;28 | 10 | 0.125 |
| N1_theoretical_[0,1] | certified (exact) | 0.846 | 495.000 | 0.000 | 26;27;28 | 10 | 0.062 |
| N2_percentile_fixed_reference | certified (exact) | 0.900 | 484.000 | 3.000 | 26;28 | 9 | 1.094 |
| N3_Q05_Q95_balanced (canonical) | certified (exact) | 1.000 | 488.000 | 0.000 | 26;27;28 | 10 | 0.438 |
| N4_robust_z_fixed | certified (exact) | 0.930 | 491.000 | 1.000 | 26;27;28 | 9 | 0.312 |
| N5_policy_value_fixed | certified (exact) | 0.963 | 492.000 | 0.000 | 19;26;28 | 10 | 0.250 |
| N0_minmax_recomputed_per_allocation | observed on 10,000 admissible samples (not certified) |  |  |  | 26;27;28 | 10 | 0.062 |
| N2_percentile_recomputed_per_allocation | observed on 10,000 admissible samples (not certified) |  |  |  | 19;26;27;28 | 10 | 0.438 |
| N3_Q05_Q95_recomputed_per_allocation | observed on 10,000 admissible samples (not certified) |  |  |  | 26;27;28 | 10 | 0.188 |
