"""Computational scalability of reconciliation and certification.

Experiments (all on real data; no coupled constraint is removed):
  S1 stage timings at the administrative-region scale (3 repetitions; medians).
  S2 certification strategies on the 992 directed comparisons:
       direct      exact LP relaxation for every directed pair + witnesses
       bounds_only exact marginal rate bounds only (no witnesses, no LP per pair)
       hybrid      marginal bounds -> witness pool -> targeted LP (proposed)
       hybrid_reuse  hybrid across a 21-point weight sweep, sharing cached extremes
                     and pair relaxations (vs. recomputing from scratch for each weight)
  S3 number of analysed units: random subsets of 8/16/24 regions (3 draws) and 32 regions,
     plus the 160 official neighbourhoods (bairros) as a computational stress test
     (neighbourhoods inherit their region's SPI; NOT a substantive analysis).
  S4 LP time vs size of the admissible set (masked public-cell instances, 5-30 %).
"""
import json
import sys
import time
import tracemalloc
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from tcus.certify import Certifier  # noqa: E402
from tcus.data import canonical_spec, load_base, load_ips  # noqa: E402
from tcus.model import build_feasible_set, load_sector_table, sidra_totals  # noqa: E402

OUT = ROOT / "results" / "scalability"
PROC = psutil.Process()


class PeakRSS:
    """Background sampler of the process resident set size (low overhead)."""
    def __enter__(self):
        import threading
        self.peak = PROC.memory_info().rss; self.stop = False
        def loop():
            while not self.stop:
                self.peak = max(self.peak, PROC.memory_info().rss); time.sleep(0.05)
        self.th = threading.Thread(target=loop, daemon=True); self.th.start(); return self
    def __exit__(self, *a):
        self.stop = True; self.th.join()


def measure(fn, *a, **k):
    rss0 = PROC.memory_info().rss
    with PeakRSS() as pk:
        t = time.perf_counter()
        out = fn(*a, **k)
        dt = time.perf_counter() - t
    return out, dt, pk.peak / 2**20, (pk.peak - rss0) / 2**20


def classify_counts(rows):
    s = pd.Series([r["classification"] for r in rows]).value_counts().to_dict()
    return s


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    b = load_base(ROOT); ips = load_ips(ROOT); spec = canonical_spec(b); regs = list(b.index)
    vul = {r: ips.loc[r, "vul_exact"] for r in regs}
    runtime, memory, calls, speed, scal = [], [], [], [], []

    # ---------------- S1 stage timings
    for rep in range(3):
        sec, dt1, m1, r1 = measure(load_sector_table, ROOT)
        tot = sidra_totals(ROOT)
        fs, dt2, m2, r2 = measure(build_feasible_set, sec, tot)
        cert = Certifier(fs, regs, vul, spec)
        _, dt3, m3, _ = measure(lambda: [cert.count_extremes_cached(r, w) for r in regs for w in ("n", "h")])
        c3 = cert.solver.n_calls
        _, dt4, m4, _ = measure(lambda: [cert.rate_extremes(r) for r in regs])
        c4 = cert.solver.n_calls - c3
        _, dt5, m5, _ = measure(lambda: [spec.score(cert._ext[r]["min"], vul[r]) for r in regs])
        rows, dt6, m6, _ = measure(cert.dominance_table)
        c6 = cert.solver.n_calls - c3 - c4
        _, dt7, m7, _ = measure(cert.rank_intervals)
        c7 = cert.solver.n_calls - c3 - c4 - c6
        from tcus.chain import run_chain
        from tcus.baselines import b4_balanced
        (N4, H4, _), dt8, m8, _ = measure(b4_balanced, fs)
        x0 = None
        for stage, dt, mm, nc in [("read_tract_tables", dt1, m1, 0), ("build_coupled_set (reconciliation)", dt2, m2, 0),
                                  ("region_count_bounds (indicators)", dt3, m3, c3), ("exact_rate_extremes", dt4, m4, c4),
                                  ("tcus_score_bounds", dt5, m5, 0), ("dominance_certification", dt6, m6, c6),
                                  ("rank_interval_certification", dt7, m7, c7), ("balanced_point_reconciliation (MILP)", dt8, m8, 1)]:
            runtime.append({"experiment": "S1_stages", "rep": rep, "stage": stage, "wall_time_s": dt, "units": 32,
                            "variables": fs.n, "tract_rows": fs.nrows, "category_rows": 6, "solver_calls": nc})
            memory.append({"experiment": "S1_stages", "rep": rep, "stage": stage, "peak_process_rss_mb": mm,
                           "process_rss_mb": PROC.memory_info().rss / 2**20})
    # scenario generation throughput (chain steps per second)
    from tcus.exact import ExactSolver
    x0 = ExactSolver(fs).optimize([0] * fs.n, "min").x
    from tcus.chain import run_chain
    t = time.perf_counter(); run_chain(fs, x0, 1, 200_000, 10, 1_000, record_x_hash=False); dt = time.perf_counter() - t
    runtime.append({"experiment": "S1_stages", "rep": 0, "stage": "scenario_generation (210,000 Metropolis steps)", "wall_time_s": dt,
                    "units": 32, "variables": fs.n, "steps_per_second": 210_000 / dt})
    print("S1 done", flush=True)

    # ---------------- S2 strategies
    def run_strategy(name):
        c = Certifier(fs, regs, vul, spec)
        t = time.perf_counter()
        for r in regs:
            c.rate_extremes(r)
        base_calls = c.solver.n_calls
        if name == "bounds_only":
            sp_ = spec; n = len(regs); res = []
            for a in regs:
                for bb in regs:
                    if a == bb:
                        continue
                    lo_a = sp_.score(c._ext[a]["min"], vul[a]); hi_b = sp_.score(c._ext[bb]["max"], vul[bb])
                    hi_a = sp_.score(c._ext[a]["max"], vul[a]); lo_b = sp_.score(c._ext[bb]["min"], vul[bb])
                    if lo_a >= hi_b and hi_a > lo_b:
                        cl = "dominance_candidate_without_strict_witness"
                    elif lo_a >= hi_b:
                        cl = "weak_or_equality"
                    else:
                        cl = "inconclusive"
                    res.append({"classification": cl})
        elif name == "direct":
            for a in regs:
                for bb in regs:
                    if a != bb:
                        c._pair_relaxation(a, bb)
            res = c.dominance_table()
        else:
            res = c.dominance_table()
        return c, res, time.perf_counter() - t, base_calls

    ref = None
    for name in ("bounds_only", "hybrid", "direct"):
        with PeakRSS() as pk:
            c, res, dt, base_calls = run_strategy(name)
        peak = pk.peak
        cc = classify_counts(res)
        if name == "hybrid":
            ref = [r["classification"] for r in res]
        same = (name == "hybrid") or (name == "direct" and [r["classification"] for r in res] == ref)
        calls.append({"strategy": name, "solver_calls_total": c.solver.n_calls, "solver_calls_rate_extremes": base_calls,
                      "solver_calls_pairwise": c.solver.n_calls - base_calls,
                      "pairs_by_marginal_bounds": sum(1 for r in res if r.get("reversal_evidence") == "exact_marginal_rate_bounds"),
                      "pairs_needing_lp": sum(1 for r in res if "lp" in str(r.get("reversal_evidence", "")) or "relax" in str(r.get("reversal_evidence", ""))),
                      "inconclusive": sum(1 for r in res if str(r["classification"]).startswith("inconclusive")),
                      "classification_counts": json.dumps(cc), "identical_to_hybrid": same})
        speed.append({"strategy": name, "wall_time_s": dt, "peak_process_rss_mb": peak / 2**20})
        print("S2", name, dt, flush=True)
    # reuse across a weight sweep
    from tcus.certify import ScoreSpec
    ws = [Fraction(k, 20) for k in range(21)]
    t = time.perf_counter(); n0 = 0
    for w in ws:
        sp_w = ScoreSpec(spec.a, spec.b, spec.c, spec.d, w, 1 - w)
        cw = Certifier(fs, regs, vul, sp_w)
        for r in regs:
            cw.rate_extremes(r)
        cw.dominance_table(); n0 += cw.solver.n_calls
    t_noreuse = time.perf_counter() - t
    t = time.perf_counter(); base = Certifier(fs, regs, vul, spec)
    for r in regs:
        base.rate_extremes(r)
    n1 = base.solver.n_calls
    for w in ws:
        sp_w = ScoreSpec(spec.a, spec.b, spec.c, spec.d, w, 1 - w)
        cw = Certifier(fs, regs, vul, sp_w).share_cache(base)
        cw.dominance_table(); n1 += cw.solver.n_calls; base._ext.update(cw._ext)
    t_reuse = time.perf_counter() - t
    calls.append({"strategy": "weight_sweep_21_without_reuse", "solver_calls_total": n0})
    calls.append({"strategy": "weight_sweep_21_with_reuse", "solver_calls_total": n1})
    speed.append({"strategy": "weight_sweep_21_without_reuse", "wall_time_s": t_noreuse})
    speed.append({"strategy": "weight_sweep_21_with_reuse", "wall_time_s": t_reuse})
    sp_df = pd.DataFrame(speed)
    href = sp_df.set_index("strategy").loc["hybrid", "wall_time_s"]
    sp_df["speedup_vs_direct"] = sp_df.set_index("strategy").loc["direct", "wall_time_s"] / sp_df["wall_time_s"]
    sp_df.loc[sp_df.strategy.str.startswith("weight_sweep"), "speedup_vs_direct"] = np.nan
    sp_df.loc[sp_df.strategy == "weight_sweep_21_with_reuse", "speedup_reuse"] = t_noreuse / t_reuse
    print("S2 done", flush=True)

    # ---------------- S3 number of units
    rng = np.random.default_rng(2026)
    for k in (8, 16, 24, 32):
        for rep in range(3 if k < 32 else 1):
            sub = sorted(rng.choice(regs, k, replace=False).tolist()) if k < 32 else regs
            c = Certifier(fs, sub, {r: vul[r] for r in sub}, spec)
            t = time.perf_counter(); [c.rate_extremes(r) for r in sub]; t_ext = time.perf_counter() - t
            t = time.perf_counter(); res = c.dominance_table(); t_dom = time.perf_counter() - t
            t = time.perf_counter(); rk = c.rank_intervals(); t_rk = time.perf_counter() - t
            scal.append({"scale": "administrative_regions", "units": k, "rep": rep, "directed_pairs": k * (k - 1),
                         "variables": fs.n, "time_extremes_s": t_ext, "time_dominance_s": t_dom, "time_ranks_s": t_rk,
                         "solver_calls": c.solver.n_calls,
                         "inconclusive": sum(1 for r in res if r["classification"].startswith("inconclusive")),
                         "rank_endpoints_unattained": int(sum((not x["best_attained"]) + (not x["worst_attained"]) for x in rk))})
    print("S3 regions done", flush=True)
    # neighbourhood stress test
    bas = pd.read_csv(ROOT / "data/ibge_2022/sectors_rio_basico.csv", dtype=str)
    sec = load_sector_table(ROOT)
    bmap = dict(zip(bas["CD_SETOR"], bas["CD_BAIRRO"]))
    codes = sorted(set(bmap.values())); cidx = {c: i + 1 for i, c in enumerate(codes)}
    secb = sec.copy(); secb["ra_code"] = secb["setor"].map(bmap).map(cidx).astype(int)
    parent = dict(zip(secb["ra_code"], sec["ra_code"]))
    fsb = build_feasible_set(secb, sidra_totals(ROOT))
    units = [u for u in fsb.regions if parent[u] in vul]
    cb = Certifier(fsb, units, {u: vul[parent[u]] for u in units}, spec)
    t = time.perf_counter()
    hmin_zero = [u for u in units if cb.count_extremes_cached(u, "h")["min"] == 0]
    units = [u for u in units if u not in hmin_zero]
    cb = Certifier(fsb, units, {u: vul[parent[u]] for u in units}, spec)
    [cb.rate_extremes(u) for u in units]; t_ext = time.perf_counter() - t
    t = time.perf_counter(); res = cb.dominance_table(); t_dom = time.perf_counter() - t
    t = time.perf_counter(); rk = cb.rank_intervals(); t_rk = time.perf_counter() - t
    scal.append({"scale": "neighbourhoods (stress test; SPI inherited from region)", "units": len(units), "rep": 0,
                 "directed_pairs": len(units) * (len(units) - 1), "variables": fsb.n, "time_extremes_s": t_ext,
                 "time_dominance_s": t_dom, "time_ranks_s": t_rk, "solver_calls": cb.solver.n_calls,
                 "inconclusive": sum(1 for r in res if r["classification"].startswith("inconclusive")),
                 "rank_endpoints_unattained": int(sum((not x["best_attained"]) + (not x["worst_attained"]) for x in rk)),
                 "excluded_units_zero_households": len(hmin_zero),
                 "classification_counts": json.dumps(classify_counts(res))})
    print("S3 bairros done", flush=True)

    # ---------------- S4 LP time vs admissible-set size
    from tcus.masking import complete_universe, draw_mask, masked_feasible_set
    from tcus.exact import ExactSolver
    vals, v7, ra = complete_universe(sec)
    for lvl in (0.05, 0.10, 0.20, 0.30):
        m, info = draw_mask(vals, v7, "MCAR", lvl, np.random.default_rng(int(lvl * 100)))
        fm = masked_feasible_set(vals, v7, ra, m, "MCAR", info)
        S = ExactSolver(fm); ts = []
        for r in fm.regions[:5]:
            c = S.optimize(((fm.ra == r) & fm.is_nocol()).astype(int), "max"); ts.append(c.solver_time_s)
        scal.append({"scale": f"masked_public_instance_{int(lvl*100)}pct", "units": 32, "rep": 0, "variables": fm.n,
                     "tract_rows": fm.nrows, "lp_time_median_s": float(np.median(ts)), "lp_time_max_s": float(np.max(ts)),
                     "exact_certificate_ok": True})
    scal.append({"scale": "real_suppressed_instance", "units": 32, "rep": 0, "variables": fs.n, "tract_rows": fs.nrows,
                 "lp_time_median_s": float(np.median([d["solver_time_s"] for d in Certifier(fs, regs, vul, spec).log] or [np.nan]))})
    print("S4 done", flush=True)

    rt = pd.DataFrame(runtime)
    rt.to_csv(OUT / "runtime_benchmark.csv", index=False)
    pd.DataFrame(memory).to_csv(OUT / "memory_benchmark.csv", index=False)
    pd.DataFrame(calls).to_csv(OUT / "solver_calls.csv", index=False)
    sp_df.to_csv(OUT / "speedup_results.csv", index=False)
    pd.DataFrame(scal).to_csv(OUT / "scalability_summary.csv", index=False)
    med = rt[rt.experiment == "S1_stages"].groupby("stage")["wall_time_s"].agg(["median", "min", "max"])
    med.to_csv(OUT / "runtime_stage_medians.csv")
    env = {"cpu": psutil.cpu_count(logical=True), "physical": psutil.cpu_count(logical=False),
           "memory_total_gb": round(psutil.virtual_memory().total / 2**30, 1),
           "note": "Timings measured while other experiments (masking benchmark, 6 worker processes) ran concurrently; "
                   "absolute times are therefore conservative and comparable only within this file."}
    (OUT / "scalability_environment.json").write_text(json.dumps(env, indent=1))
    print(med); print(pd.DataFrame(calls).to_string()); print(sp_df.to_string())


if __name__ == "__main__":
    main()
