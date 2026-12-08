**Ablation on real data: one component changed at a time.**

| comparison | kendall_tau_b | jaccard_top10 | mean_abs_rank_shift | n_changed |
|---|---|---|---|---|
| legacy denominator/specification -> corrected published data, S0 | 1.000 | 1.000 | 0.000 | 0 |
| data quality only (published -> reconciled point) | 0.988 | 1.000 | 0.188 | 4 |
| index specification only (4 criteria -> rate+vulnerability, both N0) | 0.585 | 0.538 | 4.875 | 30 |
| normalisation only (N0 -> N3 fixed anchors) | 0.882 | 0.818 | 1.406 | 20 |
| data quality only under TCUS | 0.992 | 1.000 | 0.125 | 4 |
| A0 -> A3 (all changes) | 0.563 | 0.429 | 5.406 | 31 |
