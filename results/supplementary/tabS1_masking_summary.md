**Masking validation: medians by mechanism, level and method (RULE_k at 30% is structurally infeasible and absent). B5-conservative is the benchmark variant of B5 (conservative rate bounds), not B5-full.**

| mechanism | level | method_id | method | n_seeds | rate_MAE_median | kendall_tau_b_median | jaccard_top10_median | coverage_rate_median | certified_share_of_true_order_median | false_certifications_mean |
|---|---|---|---|---|---|---|---|---|---|---|
| MAR_tract | 0.050 | B0 zero substitution | B0_zero | 30 | 0.000 | 0.992 | 1.000 |  |  |  |
| MAR_tract | 0.050 | B1 complete case | B1_complete_case | 30 | 0.002 | 0.958 | 1.000 |  |  |  |
| MAR_tract | 0.050 | B2 raking | B2_raking | 30 | 0.000 | 0.992 | 1.000 |  |  |  |
| MAR_tract | 0.050 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.832 | 0.000 |
| MAR_tract | 0.050 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.000 | 0.990 | 1.000 |  |  |  |
| MAR_tract | 0.050 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.907 | 0.000 |
| MAR_tract | 0.100 | B0 zero substitution | B0_zero | 30 | 0.001 | 0.978 | 1.000 |  |  |  |
| MAR_tract | 0.100 | B1 complete case | B1_complete_case | 30 | 0.003 | 0.939 | 0.818 |  |  |  |
| MAR_tract | 0.100 | B2 raking | B2_raking | 30 | 0.001 | 0.978 | 1.000 |  |  |  |
| MAR_tract | 0.100 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.410 | 0.000 |
| MAR_tract | 0.100 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.001 | 0.984 | 1.000 |  |  |  |
| MAR_tract | 0.100 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.729 | 0.000 |
| MAR_tract | 0.200 | B0 zero substitution | B0_zero | 30 | 0.001 | 0.964 | 1.000 |  |  |  |
| MAR_tract | 0.200 | B1 complete case | B1_complete_case | 30 | 0.004 | 0.875 | 0.818 |  |  |  |
| MAR_tract | 0.200 | B2 raking | B2_raking | 30 | 0.001 | 0.968 | 1.000 |  |  |  |
| MAR_tract | 0.200 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.164 | 0.000 |
| MAR_tract | 0.200 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.001 | 0.969 | 1.000 |  |  |  |
| MAR_tract | 0.200 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.313 | 0.000 |
| MAR_tract | 0.300 | B0 zero substitution | B0_zero | 30 | 0.002 | 0.949 | 1.000 |  |  |  |
| MAR_tract | 0.300 | B1 complete case | B1_complete_case | 30 | 0.007 | 0.822 | 0.667 |  |  |  |
| MAR_tract | 0.300 | B2 raking | B2_raking | 30 | 0.002 | 0.949 | 0.909 |  |  |  |
| MAR_tract | 0.300 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.132 | 0.000 |
| MAR_tract | 0.300 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.002 | 0.959 | 1.000 |  |  |  |
| MAR_tract | 0.300 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.205 | 0.000 |
| MCAR | 0.050 | B0 zero substitution | B0_zero | 30 | 0.001 | 0.988 | 1.000 |  |  |  |
| MCAR | 0.050 | B1 complete case | B1_complete_case | 30 | 0.002 | 0.951 | 0.818 |  |  |  |
| MCAR | 0.050 | B2 raking | B2_raking | 30 | 0.001 | 0.988 | 1.000 |  |  |  |
| MCAR | 0.050 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.841 | 0.000 |
| MCAR | 0.050 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.000 | 0.993 | 1.000 |  |  |  |
| MCAR | 0.050 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.922 | 0.000 |
| MCAR | 0.100 | B0 zero substitution | B0_zero | 30 | 0.001 | 0.980 | 1.000 |  |  |  |
| MCAR | 0.100 | B1 complete case | B1_complete_case | 30 | 0.003 | 0.914 | 0.818 |  |  |  |
| MCAR | 0.100 | B2 raking | B2_raking | 30 | 0.001 | 0.980 | 1.000 |  |  |  |
| MCAR | 0.100 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.356 | 0.000 |
| MCAR | 0.100 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.001 | 0.983 | 1.000 |  |  |  |
| MCAR | 0.100 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.695 | 0.000 |
| MCAR | 0.200 | B0 zero substitution | B0_zero | 30 | 0.002 | 0.952 | 0.818 |  |  |  |
| MCAR | 0.200 | B1 complete case | B1_complete_case | 30 | 0.006 | 0.822 | 0.667 |  |  |  |
| MCAR | 0.200 | B2 raking | B2_raking | 30 | 0.002 | 0.945 | 0.818 |  |  |  |
| MCAR | 0.200 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.142 | 0.000 |
| MCAR | 0.200 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.002 | 0.963 | 1.000 |  |  |  |
| MCAR | 0.200 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.282 | 0.000 |
| MCAR | 0.300 | B0 zero substitution | B0_zero | 30 | 0.002 | 0.938 | 0.818 |  |  |  |
| MCAR | 0.300 | B1 complete case | B1_complete_case | 30 | 0.009 | 0.786 | 0.667 |  |  |  |
| MCAR | 0.300 | B2 raking | B2_raking | 30 | 0.002 | 0.937 | 0.818 |  |  |  |
| MCAR | 0.300 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.111 | 0.000 |
| MCAR | 0.300 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.003 | 0.949 | 0.909 |  |  |  |
| MCAR | 0.300 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.172 | 0.000 |
| MNAR_size | 0.050 | B0 zero substitution | B0_zero | 30 | 0.000 | 1.000 | 1.000 |  |  |  |
| MNAR_size | 0.050 | B1 complete case | B1_complete_case | 30 | 0.002 | 0.953 | 0.818 |  |  |  |
| MNAR_size | 0.050 | B2 raking | B2_raking | 30 | 0.000 | 1.000 | 1.000 |  |  |  |
| MNAR_size | 0.050 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.996 | 0.000 |
| MNAR_size | 0.050 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.000 | 1.000 | 1.000 |  |  |  |
| MNAR_size | 0.050 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.998 | 0.000 |
| MNAR_size | 0.100 | B0 zero substitution | B0_zero | 30 | 0.000 | 1.000 | 1.000 |  |  |  |
| MNAR_size | 0.100 | B1 complete case | B1_complete_case | 30 | 0.004 | 0.915 | 0.818 |  |  |  |
| MNAR_size | 0.100 | B2 raking | B2_raking | 30 | 0.000 | 1.000 | 1.000 |  |  |  |
| MNAR_size | 0.100 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.990 | 0.000 |
| MNAR_size | 0.100 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.000 | 0.996 | 1.000 |  |  |  |
| MNAR_size | 0.100 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.990 | 0.000 |
| MNAR_size | 0.200 | B0 zero substitution | B0_zero | 30 | 0.000 | 0.996 | 1.000 |  |  |  |
| MNAR_size | 0.200 | B1 complete case | B1_complete_case | 30 | 0.007 | 0.838 | 0.667 |  |  |  |
| MNAR_size | 0.200 | B2 raking | B2_raking | 30 | 0.000 | 0.996 | 1.000 |  |  |  |
| MNAR_size | 0.200 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.957 | 0.000 |
| MNAR_size | 0.200 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.000 | 0.996 | 1.000 |  |  |  |
| MNAR_size | 0.200 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.974 | 0.000 |
| MNAR_size | 0.300 | B0 zero substitution | B0_zero | 30 | 0.000 | 0.996 | 1.000 |  |  |  |
| MNAR_size | 0.300 | B1 complete case | B1_complete_case | 30 | 0.012 | 0.751 | 0.538 |  |  |  |
| MNAR_size | 0.300 | B2 raking | B2_raking | 30 | 0.000 | 0.996 | 1.000 |  |  |  |
| MNAR_size | 0.300 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.875 | 0.000 |
| MNAR_size | 0.300 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.000 | 0.996 | 1.000 |  |  |  |
| MNAR_size | 0.300 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.937 | 0.000 |
| RULE_k | 0.050 | B0 zero substitution | B0_zero | 30 | 0.001 | 0.968 | 1.000 |  |  |  |
| RULE_k | 0.050 | B1 complete case | B1_complete_case | 30 | 0.005 | 0.935 | 0.818 |  |  |  |
| RULE_k | 0.050 | B2 raking | B2_raking | 30 | 0.002 | 0.980 | 1.000 |  |  |  |
| RULE_k | 0.050 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.970 | 0.000 |
| RULE_k | 0.050 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.000 | 0.988 | 1.000 |  |  |  |
| RULE_k | 0.050 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.978 | 0.000 |
| RULE_k | 0.100 | B0 zero substitution | B0_zero | 30 | 0.004 | 0.915 | 1.000 |  |  |  |
| RULE_k | 0.100 | B1 complete case | B1_complete_case | 30 | 0.009 | 0.825 | 0.818 |  |  |  |
| RULE_k | 0.100 | B2 raking | B2_raking | 30 | 0.006 | 0.875 | 0.818 |  |  |  |
| RULE_k | 0.100 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.695 | 0.000 |
| RULE_k | 0.100 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.001 | 0.951 | 0.818 |  |  |  |
| RULE_k | 0.100 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.762 | 0.000 |
| RULE_k | 0.200 | B0 zero substitution | B0_zero | 30 | 0.008 | 0.833 | 1.000 |  |  |  |
| RULE_k | 0.200 | B1 complete case | B1_complete_case | 30 | 0.012 | 0.813 | 0.667 |  |  |  |
| RULE_k | 0.200 | B2 raking | B2_raking | 30 | 0.008 | 0.805 | 0.818 |  |  |  |
| RULE_k | 0.200 | B3 independent intervals | B3_independent_intervals | 30 |  |  |  | 1.000 | 0.228 | 0.000 |
| RULE_k | 0.200 | B4 point reconciliation | B4_point_reconciliation | 30 | 0.004 | 0.877 | 0.818 |  |  |  |
| RULE_k | 0.200 | B5-conservative (benchmark certifier) | B5_coupled_certified | 30 |  |  |  | 1.000 | 0.376 | 0.000 |
