"""Analysis of the masking benchmark following experiments/baselines/experimental_protocol.yaml.

Unit = one masking draw (mechanism, level, seed); methods are paired within a draw.
Wilcoxon signed-rank (two-sided) on paired differences per (mechanism, level); Holm
correction within each hypothesis family; effect sizes = median paired difference with
95% percentile bootstrap CI (10,000 resamples of draws) and matched-pairs rank-biserial r.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "baselines"


def holm(p):
    p = np.asarray(p, float); m = len(p); order = np.argsort(p); adj = np.empty(m)
    run = 0.0
    for k, i in enumerate(order):
        run = max(run, (m - k) * p[i]); adj[i] = min(1.0, run)
    return adj


def rank_biserial(d):
    d = d[d != 0]
    if len(d) == 0:
        return 0.0
    from scipy.stats import rankdata
    r = rankdata(np.abs(d))
    return float((r[d > 0].sum() - r[d < 0].sum()) / r.sum())


def boot_ci(d, rng, B=10_000):
    if len(d) == 0:
        return np.nan, np.nan
    idx = rng.integers(0, len(d), (B, len(d)))
    med = np.median(d[idx], axis=1)
    return float(np.percentile(med, 2.5)), float(np.percentile(med, 97.5))


def main():
    recs = [json.loads(l) for f in sorted(OUT.glob("masking_runs*.jsonl")) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    done_ids = {r["run_id"] for r in recs if "error" not in r and "infeasible" not in r}
    err_all = [r for r in recs if "error" in r]
    err = [r for r in err_all if r["run_id"] not in done_ids]          # unresolved errors only
    err_rerun = sorted({r["run_id"] for r in err_all if r["run_id"] in done_ids})
    infeasible = sorted({(r["mechanism"], r["level"], r["seed"]) for r in recs if "infeasible" in r})
    df = pd.DataFrame([r for r in recs if "error" not in r and "infeasible" not in r])
    df.to_csv(OUT / "masking_validation.csv", index=False)
    seeds = df.groupby(["mechanism", "level"])["seed"].nunique().rename("n_seeds")
    metrics = ["rate_MAE", "rate_RMSE", "tcus_MAE", "kendall_tau_b", "spearman", "jaccard_top5", "jaccard_top10",
               "mean_abs_rank_shift", "max_abs_rank_shift", "coverage_N", "coverage_H", "coverage_rate",
               "rate_interval_mean_width", "tcus_interval_mean_width", "certified_share_of_true_order",
               "false_certifications", "inconclusive_directed", "time_s"]
    g = df.groupby(["mechanism", "level", "method"])
    summ = g[[m for m in metrics if m in df.columns]].agg(["median", lambda x: x.quantile(.25), lambda x: x.quantile(.75), "mean"])
    summ.columns = [f"{a}_{'q25' if b == '<lambda_0>' else 'q75' if b == '<lambda_1>' else b}" for a, b in summ.columns]
    summ = summ.reset_index().merge(seeds.reset_index(), on=["mechanism", "level"])
    summ.to_csv(OUT / "masking_summary.csv", index=False)
    overall = df.groupby("method")[[m for m in metrics if m in df.columns]].agg(["median", "mean", "max", "min"])
    overall.columns = [f"{a}_{b}" for a, b in overall.columns]
    overall.to_csv(OUT / "baseline_metrics.csv")

    # paired hypotheses
    rng = np.random.default_rng(20261207)
    fam = {"H3_rateMAE_B4_vs_B0": ("rate_MAE", "B4_point_reconciliation", "B0_zero", "less"),
           "H3_rateMAE_B4_vs_B1": ("rate_MAE", "B4_point_reconciliation", "B1_complete_case", "less"),
           "H3_rateMAE_B4_vs_B2": ("rate_MAE", "B4_point_reconciliation", "B2_raking", "less"),
           "H4_certshare_B5_vs_B3": ("certified_share_of_true_order", "B5_coupled_certified", "B3_independent_intervals", "greater"),
           "H5_kendall_B4_vs_B0": ("kendall_tau_b", "B4_point_reconciliation", "B0_zero", "greater"),
           "H5_kendall_B4_vs_B2": ("kendall_tau_b", "B4_point_reconciliation", "B2_raking", "greater")}
    # B4 runs stopped by the MILP time limit (feasible, admissible incumbent; optimality not proven)
    b4tl = sorted(df[(df.method == "B4_point_reconciliation") & (df.milp_status == 1)].run_id)

    def run_tests(data):
        out = []
        for hname, (met, a, b, direction) in fam.items():
            rows = []
            for (mech, lvl), sub in data.groupby(["mechanism", "level"]):
                pa = sub[sub.method == a].set_index("seed")[met]; pb = sub[sub.method == b].set_index("seed")[met]
                common = pa.index.intersection(pb.index)
                d = (pa.loc[common] - pb.loc[common]).to_numpy(float)
                d = d[~np.isnan(d)]
                if len(d) >= 5 and np.any(d != 0):
                    p = wilcoxon(d, alternative="two-sided", zero_method="wilcox").pvalue
                else:
                    p = np.nan
                lo, hi = boot_ci(d, rng)
                rows.append({"hypothesis": hname, "metric": met, "method_a": a, "method_b": b,
                             "expected_direction_a_minus_b": "<0" if direction == "less" else ">0",
                             "mechanism": mech, "level": lvl, "n_pairs": len(d), "median_diff": float(np.median(d)) if len(d) else np.nan,
                             "ci95_low": lo, "ci95_high": hi, "rank_biserial": rank_biserial(d) if len(d) else np.nan,
                             "share_pairs_in_expected_direction": float(np.mean(d < 0) if direction == "less" else np.mean(d > 0)) if len(d) else np.nan,
                             "p_wilcoxon": p})
            r = pd.DataFrame(rows)
            ok = r.p_wilcoxon.notna()
            r.loc[ok, "p_holm"] = holm(r.loc[ok, "p_wilcoxon"])
            r["supported_at_0.05_holm"] = (r.p_holm < 0.05) & (np.sign(r.median_diff) == (-1 if direction == "less" else 1))
            out.append(r)
        return pd.concat(out)

    t = run_tests(df)
    t_sens = run_tests(df[~df.run_id.isin(b4tl)])
    t_sens.to_csv(OUT / "statistical_tests_excluding_B4_time_limited.csv", index=False)
    t.to_csv(OUT / "statistical_tests.csv", index=False)
    t[["hypothesis", "mechanism", "level", "n_pairs", "median_diff", "ci95_low", "ci95_high", "rank_biserial",
       "share_pairs_in_expected_direction"]].to_csv(OUT / "effect_sizes.csv", index=False)
    # H1, H2 (deterministic properties)
    b5 = df[df.method == "B5_coupled_certified"]
    h12 = {"H1_min_coverage_B5": float(b5[["coverage_N", "coverage_H", "coverage_rate"]].min().min()),
           "H2_total_false_certifications_B5": int(b5.false_certifications.sum()),
           "B3_total_false_certifications": int(df[df.method == "B3_independent_intervals"].false_certifications.sum()),
           "runs_completed": int(df.run_id.nunique()), "runs_with_errors": len(err),
           "runs_errored_then_rerun_successfully": err_rerun,
           "B4_runs_stopped_at_time_limit_feasible_incumbent": b4tl,
           "runs_structurally_infeasible": len(infeasible),
           "infeasible_configurations": sorted({f"{m}|{l}" for m, l, _ in infeasible}),
           "seeds_per_configuration": seeds.reset_index().to_dict("records")}
    (OUT / "masking_hypotheses_H1_H2.json").write_text(json.dumps(h12, indent=1, default=float))
    print(json.dumps({k: v for k, v in h12.items() if k != "seeds_per_configuration"}, indent=1))
    print(t.groupby("hypothesis")["supported_at_0.05_holm"].agg(["sum", "count"]))
    print("sensitivity (excluding B4 time-limited runs):")
    print(t_sens.groupby("hypothesis")["supported_at_0.05_holm"].agg(["sum", "count"]))


if __name__ == "__main__":
    main()
