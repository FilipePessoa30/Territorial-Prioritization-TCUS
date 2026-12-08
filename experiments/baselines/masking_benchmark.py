"""Masking validation on originally public cells (resumable, checkpointed).

Usage: python masking_benchmark.py [--seeds 0-9] [--workers 6]
Each run (mechanism, level, seed) appends one JSON line per method to
results/baselines/masking_runs.jsonl; completed run ids are skipped on restart.
The protocol is pre-registered in experiments/baselines/experimental_protocol.yaml.
"""
import argparse
import json
import sys
import time
import traceback
from fractions import Fraction
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

LEVELS = [0.05, 0.10, 0.20, 0.30]
OUT = ROOT / "results" / "baselines"
CKPT = OUT / "masking_runs.jsonl"
BASE_SEED = 20261207


def rank_metrics(s_true, s_hat):
    from scipy.stats import kendalltau, spearmanr
    rt = (-s_true).argsort().argsort(); rh = (-s_hat).argsort().argsort()
    # competition ranks
    rt = np.array([1 + (s_true > v).sum() for v in s_true]); rh = np.array([1 + (s_hat > v).sum() for v in s_hat])
    t5, h5 = set(np.flatnonzero(rt <= 5)), set(np.flatnonzero(rh <= 5))
    t10, h10 = set(np.flatnonzero(rt <= 10)), set(np.flatnonzero(rh <= 10))
    return {"spearman": float(spearmanr(s_true, s_hat)[0]), "kendall_tau_b": float(kendalltau(s_true, s_hat)[0]),
            "jaccard_top5": len(t5 & h5) / len(t5 | h5), "jaccard_top10": len(t10 & h10) / len(t10 | h10),
            "mean_abs_rank_shift": float(np.abs(rt - rh).mean()), "max_abs_rank_shift": int(np.abs(rt - rh).max())}


def one_run(args):
    mech, level, seed = args
    from tcus.masking import MaskInfeasible
    try:
        return _one_run(mech, level, seed)
    except MaskInfeasible as e:   # structurally impossible configuration: recorded, not retried
        return [{"run_id": f"{mech}|{level}|{seed}", "mechanism": mech, "level": level, "seed": seed,
                 "infeasible": str(e)}]
    except Exception:
        # repository-relative paths only (no local user paths in published checkpoints)
        return [{"run_id": f"{mech}|{level}|{seed}", "error": traceback.format_exc().replace(str(ROOT), "<repo>")[-800:]}]


def _one_run(mech, level, seed):
    from tcus.baselines import b0_zero, b1_complete_case, b2_raking, b3_independent, b4_balanced, lp_region_bounds
    from tcus.data import canonical_spec, float_tcus, load_base, load_ips, canonical_anchors
    from tcus.masking import complete_universe, draw_mask, masked_feasible_set
    from tcus.model import load_sector_table
    from tcus.certify import Certifier
    sec = load_sector_table(ROOT)
    vals, v7, ra = complete_universe(sec)
    b = load_base(ROOT); ips = load_ips(ROOT); spec = canonical_spec(b); anchors = canonical_anchors(b)
    regs = list(b.index)
    rng = np.random.default_rng([BASE_SEED, ["MCAR", "MNAR_size", "MAR_tract", "RULE_k"].index(mech), int(level * 100), seed])
    mask, info = draw_mask(vals, v7, mech, level, rng)
    fs = masked_feasible_set(vals, v7, ra, mask, mech, info)
    allr = fs.regions; kk = [allr.index(r) for r in regs]
    from tcus.baselines import region_from_cells
    Nt, Ht = region_from_cells(vals, ra, allr)
    Nt, Ht = Nt[kk].astype(int), Ht[kk].astype(int)
    vul = np.array([float(ips.loc[r, "vul_exact"]) for r in regs])
    rate_t = Nt / Ht; s_t = float_tcus(rate_t, vul, anchors)
    s_t_exact = [spec.score(Fraction(int(n), int(h)), ips.loc[r, "vul_exact"]) for n, h, r in zip(Nt, Ht, regs)]
    rid = f"{mech}|{level}|{seed}"
    common = {"run_id": rid, "mechanism": mech, "level": level, "seed": seed, "n_masked": int(mask.sum()),
              "rule_k": info.get("k"), "n_tracts_with_mask": int(mask.any(axis=1).sum())}
    out = []

    def point_rec(name, N, H, t):
        N = np.asarray(N, float)[kk] if len(N) == len(allr) else np.asarray(N, float)
        H = np.asarray(H, float)[kk] if len(H) == len(allr) else np.asarray(H, float)
        rate = N / H; s = float_tcus(rate, vul, anchors)
        rec = {**common, "method": name, "time_s": round(t, 3),
               "rate_MAE": float(np.abs(rate - rate_t).mean()), "rate_RMSE": float(np.sqrt(((rate - rate_t) ** 2).mean())),
               "rate_max_abs_err": float(np.abs(rate - rate_t).max()),
               "N_MAE": float(np.abs(N - Nt).mean()), "H_total_deviation": float(H.sum() - Ht.sum()),
               "tcus_MAE": float(np.abs(s - s_t).mean()), **rank_metrics(s_t, s)}
        return rec, N, H

    t = time.perf_counter(); N0, H0 = b0_zero(vals, mask, ra, allr); r0, *_ = point_rec("B0_zero", N0, H0, time.perf_counter() - t); out.append(r0)
    t = time.perf_counter(); N1, H1 = b1_complete_case(vals, mask, ra, allr)
    if (H1[kk] > 0).all():
        r1, *_ = point_rec("B1_complete_case", N1, H1, time.perf_counter() - t); out.append(r1)
    else:
        out.append({**common, "method": "B1_complete_case", "note": "undefined: a region has no complete tract"})
    t = time.perf_counter(); N2, H2 = b2_raking(vals, mask, ra, allr, vals.sum(axis=0)); r2, *_ = point_rec("B2_raking", N2, H2, time.perf_counter() - t); out.append(r2)
    t = time.perf_counter(); N4, H4, st4 = b4_balanced(fs); r4, *_ = point_rec("B4_point_reconciliation", N4, H4, time.perf_counter() - t)
    # status 0 = optimal; 1 = time limit with a feasible incumbent (optimality NOT proven); objective and gap recorded
    r4.update({"milp_status": st4["status"], "milp_objective": st4["objective"], "milp_mip_gap": st4["mip_gap"]}); out.append(r4)

    # interval methods
    t = time.perf_counter(); ib = b3_independent(fs); t3 = time.perf_counter() - t
    t = time.perf_counter(); cb, ncalls = lp_region_bounds(fs); t5 = time.perf_counter() - t

    def interval_rec(name, bd, tt, certifier=None):
        lo = np.array([bd[r]["N_min"] / bd[r]["H_max"] for r in regs]); hi = np.array([bd[r]["N_max"] / bd[r]["H_min"] for r in regs])
        covN = np.mean([bd[r]["N_min"] <= n <= bd[r]["N_max"] for r, n in zip(regs, Nt)])
        covH = np.mean([bd[r]["H_min"] <= h <= bd[r]["H_max"] for r, h in zip(regs, Ht)])
        covR = np.mean((lo <= rate_t + 1e-15) & (rate_t <= hi + 1e-15))
        # exact interval-score dominance (conservative rate bounds)
        slo = [spec.score(Fraction(int(bd[r]["N_min"]), int(bd[r]["H_max"])), ips.loc[r, "vul_exact"]) for r in regs]
        shi = [spec.score(Fraction(int(bd[r]["N_max"]), int(bd[r]["H_min"])), ips.loc[r, "vul_exact"]) for r in regs]
        n = len(regs); dom = np.zeros((n, n), bool)
        for i in range(n):
            for j in range(n):
                dom[i, j] = i != j and slo[i] >= shi[j] and shi[i] > slo[j]
        rec = {**common, "method": name, "time_s": round(tt, 3), "coverage_N": covN, "coverage_H": covH,
               "coverage_rate": covR, "rate_interval_mean_width": float((hi - lo).mean()),
               "rate_interval_rel_width": float(((hi - lo) / np.maximum(rate_t, 1e-9)).mean()),
               "tcus_interval_mean_width": float(np.mean([float(h - l) for h, l in zip(shi, slo)]))}
        if certifier is not None:
            dom_rows = certifier.dominance_table()
            dom = np.zeros((n, n), bool); inc = 0; rev = 0
            for d in dom_rows:
                i, j = regs.index(d["a"]), regs.index(d["b"])
                dom[i, j] = d["classification"] == "dominance_certified"
                inc += d["classification"].startswith("inconclusive")
                rev += d["classification"] in ("nondominance_demonstrated_by_witness", "incomparability_by_feasible_reversal")
            rec["inconclusive_directed"] = inc; rec["nondominance_by_witness_directed"] = rev
            rec["lp_calls"] = ncalls + certifier.solver.n_calls
        strict_true = sum(s_t_exact[i] > s_t_exact[j] for i in range(n) for j in range(n) if i != j)
        false_cert = int(sum(dom[i, j] and s_t_exact[i] < s_t_exact[j] for i in range(n) for j in range(n)))
        rec.update({"certified_dominance": int(dom.sum()), "true_strict_pairs": int(strict_true),
                    "certified_share_of_true_order": float(dom.sum() / max(strict_true, 1)),
                    "false_certifications": false_cert})
        return rec

    out.append(interval_rec("B3_independent_intervals", ib, t3))
    # B5: coupled set; certification with exact arithmetic on conservative/marginal bounds and LP relaxations
    t = time.perf_counter()
    cert = Certifier(fs, regs, {r: ips.loc[r, "vul_exact"] for r in regs}, spec)
    for r in regs:   # inject exact count bounds (from LP over TU polytope) as conservative rate extremes
        cb[r] = {k: int(v) for k, v in cb[r].items()}
        cert._ext[("cnt", r, "n")] = {"min": cb[r]["N_min"], "max": cb[r]["N_max"]}
        cert._ext[("cnt", r, "h")] = {"min": cb[r]["H_min"], "max": cb[r]["H_max"]}
        cert._ext[r] = {"min": Fraction(int(cb[r]["N_min"]), int(cb[r]["H_max"])),
                        "max": Fraction(int(cb[r]["N_max"]), int(cb[r]["H_min"]))}
    cert.pool.append(("B4_point", np.asarray(N4, np.int64), np.asarray(H4, np.int64)))
    rec5 = interval_rec("B5_coupled_certified", cb, 0.0, certifier=cert)
    rec5["time_s"] = round(t5 + time.perf_counter() - t, 3)
    out.append(rec5)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="0-9"); ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--levels", default=",".join(map(str, LEVELS)))
    ap.add_argument("--ckpt", default=str(CKPT), help="checkpoint file (one per concurrent process)")
    a = ap.parse_args()
    ckpt = Path(a.ckpt)
    lo, hi = map(int, a.seeds.split("-"))
    OUT.mkdir(parents=True, exist_ok=True)
    done = set()
    for f in sorted(OUT.glob("masking_runs*.jsonl")):     # skip runs completed in any checkpoint
        for line in f.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            if "error" not in d:
                done.add(d["run_id"])
    levels = [float(x) for x in a.levels.split(",")]
    jobs = [(m, l, s) for s in range(lo, hi + 1) for l in levels for m in ["MCAR", "MNAR_size", "MAR_tract", "RULE_k"]
            if f"{m}|{l}|{s}" not in done]
    jobs.sort(key=lambda j: j[1])   # cheap levels first
    print(f"{len(jobs)} runs pending", flush=True)
    with Pool(a.workers) as pool, open(ckpt, "a", encoding="utf-8") as fh:
        for recs in pool.imap_unordered(one_run, jobs):
            for r in recs:
                fh.write(json.dumps(r, default=float) + "\n")
            fh.flush()
            st = "error" if "error" in recs[0] else ("infeasible" if "infeasible" in recs[0] else "ok")
            print(recs[0]["run_id"], st, flush=True)


if __name__ == "__main__":
    main()
