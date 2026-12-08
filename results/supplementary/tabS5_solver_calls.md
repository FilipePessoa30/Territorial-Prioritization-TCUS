**Solver calls by strategy.**

| strategy | solver_calls_total | solver_calls_rate_extremes | solver_calls_pairwise | pairs_by_marginal_bounds | pairs_needing_lp | inconclusive | classification_counts | identical_to_hybrid |
|---|---|---|---|---|---|---|---|---|
| bounds_only | 192 | 192.000 | 0.000 | 0.000 | 0.000 | 502.000 | {"inconclusive": 502, "dominance_candidate_without_strict_witness": 488, "weak_or_equality": 2} | False |
| hybrid | 197 | 192.000 | 5.000 | 490.000 | 2.000 | 0.000 | {"dominance_certified": 488, "nondominance_demonstrated_by_witness": 488, "incomparability_by_feasible_reversal": 14, "equality_certified": 2} | True |
| direct | 1248 | 192.000 | 1056.000 | 490.000 | 2.000 | 0.000 | {"dominance_certified": 488, "nondominance_demonstrated_by_witness": 488, "incomparability_by_feasible_reversal": 14, "equality_certified": 2} | True |
| weight_sweep_21_without_reuse | 4146 |  |  |  |  |  |  |  |
| weight_sweep_21_with_reuse | 258 |  |  |  |  |  |  |  |
