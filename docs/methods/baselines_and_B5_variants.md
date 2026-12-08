# Baselines and the two B5 variants

This note fixes the method identifiers used in the results, figures, tables and documentation. Result files keep their original keys (column `method`); figures and tables show the standard identifier. The pre-registered protocol (`experiments/baselines/experimental_protocol.yaml`) is kept unchanged and uses the original keys.

| Standard identifier | Raw key(s) in result files | Definition | Where it is used |
|---|---|---|---|
| B0 zero substitution | `B0_zero` | suppressed cells set to 0 (equals the published subtotals) | real data, masking benchmark |
| B1 complete case | `B1_complete_case` | aggregate only tracts without suppressed cells | real data, masking benchmark |
| B2 raking | `B2_raking` | published region-category counts scaled to the SIDRA category totals (non-integral) | real data, masking benchmark |
| B3 independent intervals | `B3_independent_intervals` | cell intervals added independently (no totals, no tract coupling); interval dominance | real data, masking benchmark |
| B3c category totals only | `B3c_category_totals_only` | category totals without tract coupling (pre-correction model) | real data |
| B4 point reconciliation | `B4_point_reconciliation` | integer completion of the coupled set closest in L1 to the balanced target (MILP, HiGHS, 120 s limit) | real data, masking benchmark |
| **B5-full** | `B5_coupled_certified_exact (P1)` (the frozen label "(P1)" denotes the certification stage); all files in `results/certification/` | coupled identified set; exact rate extremes (Dinkelbach over the totally unimodular polytope), rational dual certificates, integer witnesses; exact rational comparison, no tolerance | **real data only** |
| **B5-conservative** | `B5_coupled_set` (real data); `B5_coupled_certified` (masking benchmark) | coupled identified set with exact count bounds but conservative rate bounds `N_min/H_max`, `N_max/H_min`; interval dominance on the real data; in the benchmark, the same bounds plus a witness-based certifier with LP relaxations | real data (P2.1), masking benchmark (P2.3) |

## Why the two B5 variants must not be mixed

- **B5-full** decides every one of the 992 directed comparisons on the real data: 488 certified dominance relations, 0 inconclusive (`results/certification/summary.json`).
- **B5-conservative** was used in the masking benchmark because the exact rational post-processing of B5-full is too slow for 450 runs. With conservative rate bounds it can leave comparisons undecided: at least one inconclusive comparison in 270 of the 450 runs, at most 9 of 992 per run (`results/baselines/masking_validation.csv`, column `inconclusive_directed`). Undecided comparisons are counted as not certified. The certified shares reported for the benchmark are therefore **lower bounds** for what B5-full would certify on the same draws; they are not results of B5-full.
- On the real data both variants give 488 relations; only B5-full proves that no comparison is left undecided and that every rank-interval endpoint is attained.

## B4 optimality status

B4 is defined as the L1-closest integer completion, but optimality is proven only when the MILP finishes. In the masking benchmark the MILP reached the 120 s limit in 15 of 450 runs (all at the 30% level; listed in `results/baselines/masking_hypotheses_H1_H2.json`, key `B4_runs_stopped_at_time_limit_feasible_incumbent`, and flagged by `milp_status = 1` in `masking_validation.csv`). In those runs B4 is a feasible point of the identified set (feasibility is checked in exact integer arithmetic before the record is written), but not a proven L1-closest point. The objective value and MIP gap of these runs were not recorded by the benchmark version that produced them; the current `masking_benchmark.py` records both for future runs. The main analysis includes these runs; `results/baselines/statistical_tests_excluding_B4_time_limited.csv` repeats every test without them (only H5 at MCAR 30% changes: it loses significance).
