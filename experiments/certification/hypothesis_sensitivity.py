"""Influence of the suppression hypotheses on bounds, dominance and rank intervals.

H0 canonical          partial-row cells in [1, min(2, r_s)]; fully masked rows in [0, min(r_s, R_c)];
                      tract sum <= r_s; category totals exact (IBGE Note 06, p. 28).
H1 no floor           partial-row cells in [0, min(2, r_s)] (allows suppression of zeros, e.g.
                      complementary suppression, which Note 06 does not mention).
H2 wider partial      partial-row cells in [1, min(4, r_s)] (robustness to a larger threshold).
H3 full-row cap 4     H0 plus sum of fully masked row <= min(r_s, 4) ("fewer than five occupied
                      permanent households" reading; contradicted by 3 tracts, see report).
H4 decoupled          H0 without tract coupling (category totals only; pre-correction model).
Every hypothesis is certified with the same exact machinery (fixed vulnerability and +-0.005 box).
"""
import json
import sys
import time
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from tcus.certify import Certifier  # noqa: E402
from tcus.data import canonical_spec, load_base, load_ips  # noqa: E402
from tcus.exact import ExactSolver  # noqa: E402
from tcus.model import build_feasible_set, load_sector_table, sidra_totals  # noqa: E402

OUT = ROOT / "results" / "certification"


def variants(sec, tot):
    yield "H0_canonical", build_feasible_set(sec, tot)
    yield "H1_no_partial_floor", build_feasible_set(sec, tot, partial_lower=0)
    yield "H2_partial_upper_4", build_feasible_set(sec, tot, partial_upper=4)
    fs = build_feasible_set(sec, tot)
    full_rows = np.unique(fs.rowi[fs.full_row])
    fs.rres = fs.rres.copy(); fs.rres[full_rows] = np.minimum(fs.rres[full_rows], 4)
    fs.U = np.minimum(fs.U, np.where(fs.full_row, 4, fs.U))
    yield "H3_full_row_cap_4", fs
    yield "H4_no_tract_coupling", build_feasible_set(sec, tot, use_row_constraint=False)


def main():
    sec, tot = load_sector_table(ROOT), sidra_totals(ROOT)
    b = load_base(ROOT); ips = load_ips(ROOT); spec = canonical_spec(b)
    vul = {r: ips.loc[r, "vul_exact"] for r in b.index}
    rows, rank_rows = [], []
    for name, fs in variants(sec, tot):
        t0 = time.perf_counter()
        feas = True
        try:
            ExactSolver(fs).optimize([0] * fs.n, "min")
        except Exception as e:
            feas = False
            rows.append({"hypothesis": name, "feasible": False, "note": str(e)[:120]})
            continue
        rec = {"hypothesis": name, "feasible": feas, "cells": fs.n,
               "cells_fixed_L_eq_U": int((fs.L == fs.U).sum())}
        for lab, dv in (("fixed", Fraction(0)), ("box", Fraction(5, 1000))):
            c = Certifier(fs, list(b.index), vul, spec, vul_delta=dv)
            dom = pd.DataFrame(c.dominance_table())
            rk = pd.DataFrame(c.rank_intervals())
            rec[f"{lab}_dominance"] = int((dom.classification == "dominance_certified").sum())
            rec[f"{lab}_equalities"] = int((dom.classification == "equality_certified").sum())
            rec[f"{lab}_incomparable_directed"] = int((dom.classification == "incomparability_by_feasible_reversal").sum())
            rec[f"{lab}_inconclusive"] = int(dom.classification.str.startswith("inconclusive").sum())
            nd = sorted(set(b.index) - set(dom.loc[dom.classification == "dominance_certified", "b"]))
            rec[f"{lab}_nondominated"] = ";".join(map(str, nd))
            rec[f"{lab}_robust_top3"] = ";".join(str(r) for r in rk.loc[rk.worst_rank_bound <= 3, "region"])
            rec[f"{lab}_robust_top5"] = ";".join(str(r) for r in rk.loc[rk.worst_rank_bound <= 5, "region"])
            rec[f"{lab}_robust_top10_size"] = int((rk.worst_rank_bound <= 10).sum())
            rec[f"{lab}_mean_rank_width"] = float((rk.worst_rank_bound - rk.best_rank_bound).mean())
            rec[f"{lab}_all_attained"] = bool((rk.best_attained & rk.worst_attained).all())
            if lab == "fixed":
                for r in b.index:
                    e = c.rate_extremes(r)
                    rank_rows.append({"hypothesis": name, "RA": r, "rate_min": float(e["min"]), "rate_max": float(e["max"])})
            rk["hypothesis"] = name; rk["setting"] = lab
            rank_rows.extend({"hypothesis": name, "RA": int(x.region), "setting": lab,
                              "best_rank": int(x.best_rank_bound), "worst_rank": int(x.worst_rank_bound)}
                             for x in rk.itertuples())
        rec["runtime_s"] = round(time.perf_counter() - t0, 1)
        rows.append(rec)
        print(json.dumps(rec), flush=True)
    pd.DataFrame(rows).to_csv(OUT / "suppression_hypothesis_sensitivity.csv", index=False)
    pd.DataFrame(rank_rows).to_csv(OUT / "suppression_hypothesis_region_detail.csv", index=False)


if __name__ == "__main__":
    main()
