"""Baselines B0-B5 and ablation A0-A4 on the real (suppressed) Rio data.

No reference values exist for the suppressed cells, so errors are NOT computed here;
metrics are admissibility (constraint violations, points outside the identified set),
ranking agreement, interval widths and certified decisions.
"""
import json
import sys
import time
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from tcus.baselines import (b0_zero, b1_complete_case, b2_raking, b3_independent, b4_balanced,  # noqa: E402
                            lp_region_bounds)
from tcus.data import canonical_anchors, canonical_spec, float_tcus, load_base, load_ips  # noqa: E402
from tcus.model import CATS, VARS, build_feasible_set, load_sector_table, sidra_totals  # noqa: E402

OUT = ROOT / "results" / "baselines"


def comp_rank(s):
    s = np.asarray(s, float)
    return np.array([1 + (s > v + 1e-12).sum() for v in s])


def cmp(ref, s, label_ref, label):
    rr, rs = comp_rank(ref), comp_rank(s)
    t5r, t5s = set(np.flatnonzero(rr <= 5)), set(np.flatnonzero(rs <= 5))
    t10r, t10s = set(np.flatnonzero(rr <= 10)), set(np.flatnonzero(rs <= 10))
    return {"reference": label_ref, "compared": label, "spearman": spearmanr(ref, s)[0],
            "kendall_tau_b": kendalltau(ref, s)[0], "jaccard_top5": len(t5r & t5s) / len(t5r | t5s),
            "jaccard_top10": len(t10r & t10s) / len(t10r | t10s), "mean_abs_rank_shift": np.abs(rr - rs).mean(),
            "max_abs_rank_shift": int(np.abs(rr - rs).max()), "n_changed": int((rr != rs).sum())}


def minmax(x):
    x = np.asarray(x, float)
    return (x - x.min()) / (x.max() - x.min())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sec, tot = load_sector_table(ROOT), sidra_totals(ROOT)
    fs = build_feasible_set(sec, tot)
    b = load_base(ROOT); ips = load_ips(ROOT); spec = canonical_spec(b); anchors = canonical_anchors(b)
    regs = list(b.index); allr = fs.regions; kk = [allr.index(r) for r in regs]
    vul = np.array([float(ips.loc[r, "vul_exact"]) for r in regs])
    raw = sec[list(VARS)]; mask = raw.eq("X").to_numpy()
    vals = raw.apply(lambda c: pd.to_numeric(c, errors="coerce")).fillna(0).astype(int).to_numpy()
    ra = sec["ra_code"].to_numpy()
    T = np.array([tot[c] for c in CATS])
    rows, pts, timing = [], {}, {}

    t = time.perf_counter(); pts["B0_zero"] = b0_zero(vals, mask, ra, allr); timing["B0_zero"] = time.perf_counter() - t
    t = time.perf_counter(); pts["B1_complete_case"] = b1_complete_case(vals, mask, ra, allr); timing["B1_complete_case"] = time.perf_counter() - t
    t = time.perf_counter(); pts["B2_raking"] = b2_raking(vals, mask, ra, allr, T); timing["B2_raking"] = time.perf_counter() - t
    t = time.perf_counter(); N4, H4, st = b4_balanced(fs); pts["B4_point_reconciliation"] = (N4, H4); timing["B4_point_reconciliation"] = time.perf_counter() - t
    t = time.perf_counter(); cb, calls = lp_region_bounds(fs); timing["B5_bounds"] = time.perf_counter() - t
    fs_dec = build_feasible_set(sec, tot, use_row_constraint=False)
    t = time.perf_counter(); db, _ = lp_region_bounds(fs_dec); timing["B3c_bounds"] = time.perf_counter() - t
    t = time.perf_counter(); ib = b3_independent(fs); timing["B3_independent_intervals"] = time.perf_counter() - t
    canon_bal = pd.read_csv(ROOT / "data/census_v2/feasible_balanced.csv", index_col=0, encoding="utf-8-sig")
    b4_equals_canonical = bool((np.asarray(N4)[kk] == canon_bal.loc[regs, "NoCollection"].to_numpy()).all()
                               and (np.asarray(H4)[kk] == canon_bal.loc[regs, "HH_occupied"].to_numpy()).all())

    ref_s = float_tcus(np.asarray(N4, float)[kk] / np.asarray(H4, float)[kk], vul, anchors)
    for name, (N, H) in pts.items():
        N = np.asarray(N, float); H = np.asarray(H, float)
        s = float_tcus(N[kk] / H[kk], vul, anchors)
        outside = sum(not (cb[r]["N_min"] - 1e-9 <= N[allr.index(r)] <= cb[r]["N_max"] + 1e-9
                           and cb[r]["H_min"] - 1e-9 <= H[allr.index(r)] <= cb[r]["H_max"] + 1e-9) for r in regs)
        integral = bool(np.allclose(N, np.round(N)) and np.allclose(H, np.round(H)))
        rows.append({"method": name, "households_total_32RA": float(H[kk].sum()),
                     "no_collection_total_32RA": float(N[kk].sum()),
                     "municipal_total_deviation_33RA": float(H.sum() - T.sum()),
                     "regions_outside_identified_set": int(outside), "integral": integral,
                     "time_s": round(timing[name], 3), **{k: v for k, v in cmp(ref_s, s, "B4", name).items()
                                                          if k not in ("reference", "compared")}})
    # interval methods
    vx = {r: ips.loc[r, "vul_exact"] for r in regs}
    for name, bd, tt in (("B3_independent_intervals", ib, timing["B3_independent_intervals"]),
                         ("B3c_category_totals_only", db, timing["B3c_bounds"]),
                         ("B5_coupled_set", cb, timing["B5_bounds"])):
        lo = [spec.score(Fraction(int(bd[r]["N_min"]), int(bd[r]["H_max"])), vx[r]) for r in regs]
        hi = [spec.score(Fraction(int(bd[r]["N_max"]), int(bd[r]["H_min"])), vx[r]) for r in regs]
        n = len(regs)
        dom = sum(1 for i in range(n) for j in range(n) if i != j and lo[i] >= hi[j] and hi[i] > lo[j])
        best = [1 + sum(lo[j] > hi[i] for j in range(n) if j != i) for i in range(n)]
        worst = [1 + sum(hi[j] > lo[i] for j in range(n) if j != i) for i in range(n)]
        rows.append({"method": name, "time_s": round(tt, 3),
                     "N_interval_total_width_32RA": float(sum(bd[r]["N_max"] - bd[r]["N_min"] for r in regs)),
                     "H_interval_total_width_32RA": float(sum(bd[r]["H_max"] - bd[r]["H_min"] for r in regs)),
                     "tcus_interval_mean_width": float(np.mean([float(h - l) for h, l in zip(hi, lo)])),
                     "interval_dominance_relations_conservative": dom,
                     "mean_rank_interval_width_conservative": float(np.mean(np.array(worst) - np.array(best))),
                     "robust_top10_size_conservative": int(sum(w <= 10 for w in worst))})
    p1 = json.loads((ROOT / "results/certification/summary.json").read_text())
    rows.append({"method": "B5_coupled_certified_exact (P1)", "certified_dominance": p1["fixed_vulnerability"]["n_dominance"],
                 "inconclusive": p1["fixed_vulnerability"]["inconclusive"]})
    base = pd.DataFrame(rows)
    base.to_csv(OUT / "baseline_results.csv", index=False)

    # ---------------- ablation A0..A4 (real data)
    pop = b["Population"].to_numpy(float)
    def s0(N, H):   # legacy-style SAW: 4 criteria, equal weights, sample min-max (N0)
        return 0.25 * (minmax(N / H) + minmax(vul) + minmax(pop) + minmax(N))
    def tcus(N, H):
        return float_tcus(N / H, vul, anchors)
    Npub, Hpub = (np.asarray(x, float)[kk] for x in pts["B0_zero"])
    Nbal, Hbal = np.asarray(N4, float)[kk], np.asarray(H4, float)[kk]
    legacy = pd.read_csv(ROOT / "data/legacy/base_priority_index.csv").set_index("RA").loc[regs]
    leg_score = -legacy["Rank"].to_numpy(float)
    configs = {"A_legacy_original_SAW (thesis v0; all-dwellings denominator)": leg_score,
               "A0_published_data + S0/N0 SAW": s0(Npub, Hpub),
               "A1_point_reconciliation + S0/N0 SAW": s0(Nbal, Hbal),
               "A1b_point_reconciliation + S3/N0 (2 criteria, sample min-max)": 0.5 * minmax(Nbal / Hbal) + 0.5 * minmax(vul),
               "A3_point_reconciliation + TCUS (S3/N3)": tcus(Nbal, Hbal),
               "A3p_published_data + TCUS (S3/N3)": tcus(Npub, Hpub)}
    abl = []
    keys = list(configs)
    pairs = [(keys[0], keys[1], "legacy denominator/specification -> corrected published data, S0"),
             (keys[1], keys[2], "data quality only (published -> reconciled point)"),
             (keys[2], keys[3], "index specification only (4 criteria -> rate+vulnerability, both N0)"),
             (keys[3], keys[4], "normalisation only (N0 -> N3 fixed anchors)"),
             (keys[5], keys[4], "data quality only under TCUS"),
             (keys[1], keys[4], "A0 -> A3 (all changes)")]
    for a, c, what in pairs:
        abl.append({"comparison": what, **cmp(configs[a], configs[c], a, c)})
    # uncertainty representation and certification (A2 vs A3 vs A4)
    npz = np.load(ROOT / "data/census_v2/feasible_allocations_ra_samples.npz")
    jj = [list(npz["ras"]).index(r) for r in regs]
    Ns, Hs = npz["NoCollection"][:, jj].astype(float), npz["HH_occupied"][:, jj].astype(float)
    S0s = np.vstack([s0(Ns[k], Hs[k]) for k in range(0, len(Ns), 10)])          # 1,000 thinned samples
    S3s = float_tcus(Ns / Hs, vul, anchors)
    def interval_stats(S):
        R = np.vstack([comp_rank(x) for x in S])
        w = R.max(0) - R.min(0)
        n = S.shape[1]
        dom_obs = sum(1 for i in range(n) for j in range(n) if i != j and (S[:, i] >= S[:, j] - 1e-12).all() and (S[:, i] > S[:, j] + 1e-12).any())
        return {"mean_rank_width_sampled": float(w.mean()), "regions_with_rank_change": int((w > 0).sum()),
                "robust_top10_sampled": int((R.max(0) <= 10).sum()), "observed_dominance_relations": dom_obs}
    rk = pd.read_csv(ROOT / "results/certification/rank_certificates.csv")
    rkA = rk[rk.setting == "fixed_vulnerability"]
    unc = [{"configuration": "A2_coupled_set + intervals (sampled) + S0/N0 (fixed anchors not used; sample min-max per allocation)", **interval_stats(S0s),
            "certified_dominance": None, "certified_rank_intervals": None},
           {"configuration": "A3_coupled_set + intervals (sampled) + TCUS", **interval_stats(S3s),
            "certified_dominance": None, "certified_rank_intervals": None},
           {"configuration": "A4_full framework: coupled set + TCUS + exact certification",
            "mean_rank_width_sampled": float((rkA.worst_rank_bound - rkA.best_rank_bound).mean()),
            "regions_with_rank_change": int((rkA.worst_rank_bound > rkA.best_rank_bound).sum()),
            "robust_top10_sampled": int((rkA.worst_rank_bound <= 10).sum()),
            "observed_dominance_relations": None,
            "certified_dominance": p1["fixed_vulnerability"]["n_dominance"],
            "certified_rank_intervals": int((rkA.best_attained & rkA.worst_attained).sum())}]
    pd.DataFrame(abl).to_csv(OUT / "ablation_results.csv", index=False)
    pd.DataFrame(unc).to_csv(OUT / "ablation_uncertainty_certification.csv", index=False)
    meta = {"b4_equals_canonical_balanced": b4_equals_canonical, "lp_calls_B5_bounds": calls, "timing_s": timing}
    (OUT / "real_data_meta.json").write_text(json.dumps(meta, indent=1, default=float))
    print(base.to_string()); print(pd.DataFrame(abl).to_string()); print(pd.DataFrame(unc).to_string()); print(meta)


if __name__ == "__main__":
    main()
