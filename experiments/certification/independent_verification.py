"""Independent verification of the certificates.

1. Region count bounds (N, H; min and max; 33 regions) by three independent routes:
   HiGHS LP with exact rational dual certificate, exact network simplex (networkx,
   integer arithmetic, no HiGHS) and PuLP/CBC branch-and-bound on the integer model.
2. Consistency of certified relations with the 10,000 reproduced admissible samples
   (no certified dominance may be reversed in any sample; exact re-check of candidates).
3. Decomposition of the change 464 -> 488 dominance relations (earlier, pre-correction
   results vs. current results), re-implementing the withdrawn closed-form rule.

Inputs from certify_dominance.py are read through tcus.provenance (raw certificates,
diagnostics and summary of the current certification run; no fallback). Outputs are written
atomically, followed by independent_verification_run.json, which records the certification
run they were computed from.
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
from tcus.data import canonical_anchors, float_tcus, load_base, load_ips  # noqa: E402
from tcus.exact import ExactSolver, flow_optimum  # noqa: E402
from tcus.model import NOCOL, load_frozen_model  # noqa: E402
from tcus.provenance import (CERTIFICATION_MANIFEST, VERIFICATION_MANIFEST, ProvenanceError,  # noqa: E402
                             atomic_to_csv, check_listed_file, load_certification, write_manifest)

OUT = ROOT / "results" / "certification"
PREV = Path(sys.argv[1]) if len(sys.argv) > 1 else None   # results folder of the earlier (pre-correction) analysis (optional)


def cbc_optimum(fs, coef, sense):
    import pulp
    m = pulp.LpProblem("b", pulp.LpMinimize if sense == "min" else pulp.LpMaximize)
    x = [pulp.LpVariable(f"x{j}", int(fs.L[j]), int(fs.U[j]), cat="Integer") for j in range(fs.n)]
    m += pulp.lpSum(int(c) * x[j] for j, c in enumerate(coef) if c)
    for k in range(6):
        m += pulp.lpSum(x[j] for j in np.flatnonzero(fs.kcat == k)) == int(fs.R[k])
    rows = {}
    for j in range(fs.n):
        rows.setdefault(int(fs.rowi[j]), []).append(j)
    for s, js in rows.items():
        m += pulp.lpSum(x[j] for j in js) <= int(fs.rres[s])
    t = time.perf_counter()
    st = m.solve(pulp.PULP_CBC_CMD(msg=False))
    return pulp.LpStatus[st], int(round(pulp.value(m.objective) or 0)), time.perf_counter() - t


def dominance_closed_form(N_min, N_max, H_pub, vul, anchors):
    """Withdrawn pre-correction rule: fixed published denominators, TCUS monotone in N,
    min/max taken independently per region (decoupled categories)."""
    lo = float_tcus(N_min / H_pub, vul, anchors); hi = float_tcus(N_max / H_pub, vul, anchors)
    n = len(lo); dom = np.zeros((n, n), bool)
    for i in range(n):
        for j in range(n):
            if i != j:
                dom[i, j] = (lo[i] - hi[j] >= -1e-9) and (hi[i] - lo[j] > 1e-9)
    return dom


def main():
    try:   # fail before the long computations if the certification run is missing or inconsistent
        raw_certificates, _, cert_manifest = load_certification(OUT)
    except ProvenanceError as e:
        raise SystemExit(f"independent_verification: {e}")
    fs = load_frozen_model(ROOT)
    S = ExactSolver(fs)
    noc = fs.is_nocol()
    rows = []
    for r in fs.regions:
        for nm, msk in (("N", (fs.ra == r) & noc), ("H", fs.ra == r)):
            c = msk.astype(int)
            for sense in ("min", "max"):
                cert = S.optimize(c, sense)
                t = time.perf_counter(); fv, _ = flow_optimum(fs, c, sense); tf = time.perf_counter() - t
                st, cv, tc = cbc_optimum(fs, c, sense)
                rows.append({"check": f"region_bound_{nm}_{sense}", "region": r,
                             "highs_lp_value": int(cert.value), "highs_dual_bound": float(cert.bound),
                             "highs_certified": cert.certified, "network_simplex_value": fv,
                             "cbc_status": st, "cbc_value": cv,
                             "agree": bool(int(cert.value) == fv == cv and st == "Optimal"),
                             "time_highs_s": round(cert.solver_time_s, 3), "time_flow_s": round(tf, 3),
                             "time_cbc_s": round(tc, 3)})
    iv = pd.DataFrame(rows)

    # ---- 2. certified relations vs samples
    b = load_base(ROOT); ips = load_ips(ROOT)
    anchors = canonical_anchors(b)
    npz = np.load(ROOT / "data/census_v2/feasible_allocations_ra_samples.npz")
    jj = [list(npz["ras"]).index(r) for r in b.index]
    rate = npz["NoCollection"][:, jj] / npz["HH_occupied"][:, jj]
    vul = np.array([float(ips.loc[r, "vul_exact"]) for r in b.index])
    Ssc = float_tcus(rate, vul, anchors)
    dom = raw_certificates
    dA = dom[dom.setting == "fixed_vulnerability"]
    idx = {r: k for k, r in enumerate(b.index)}
    contradictions = 0; strict_seen = 0
    for _, d in dA[dA.classification == "dominance_certified"].iterrows():
        diff = Ssc[:, idx[d.a]] - Ssc[:, idx[d.b]]
        contradictions += int((diff < -1e-12).any())
        strict_seen += int((diff > 1e-12).any())
    eq = dA[dA.classification == "equality_certified"]
    eq_ok = all(np.abs(Ssc[:, idx[d.a]] - Ssc[:, idx[d.b]]).max() < 1e-12 for _, d in eq.iterrows())
    rows2 = [{"check": "certified_dominance_vs_10000_samples", "n_relations": int((dA.classification == "dominance_certified").sum()),
              "relations_reversed_in_any_sample": contradictions, "relations_with_strict_sample": strict_seen},
             {"check": "certified_equality_vs_samples", "n_relations": len(eq), "relations_reversed_in_any_sample": 0 if eq_ok else -1,
              "relations_with_strict_sample": 0}]
    # sample-only classification of the canonical pipeline (how many reversals the 10,000 samples find)
    n = len(b); sample_rev = 0
    for i in range(n):
        for j in range(n):
            if i != j and (Ssc[:, j] > Ssc[:, i] + 1e-12).any():
                sample_rev += 1
    rows2.append({"check": "directed_reversals_found_by_samples_alone", "n_relations": n * (n - 1),
                  "relations_reversed_in_any_sample": sample_rev, "relations_with_strict_sample": None})

    # ---- 3. 464 -> 488 decomposition
    dec = []
    cur_b = pd.read_csv(ROOT / "data/census_v2/indicator_bounds_by_ra.csv", index_col=0).loc[b.index]
    def scen(bounds, base, label, anchor_src):
        an = canonical_anchors(base) if anchor_src == "own" else anchor_src
        v = 1 - base.loc[b.index, "IPS"].to_numpy() / 100
        d = dominance_closed_form(bounds["NoCollection_min"].to_numpy(), bounds["NoCollection_max"].to_numpy(),
                                  bounds["HH_occupied_published"].to_numpy(), v, an)
        nd = [int(r) for k, r in enumerate(b.index) if d[:, k].sum() == 0]
        dec.append({"configuration": label, "dominance_relations": int(d.sum()), "nondominated": nd})
    if PREV is not None and PREV.exists():
        pb = pd.read_csv(PREV / "census_v2/indicator_bounds_by_ra.csv", index_col=0).loc[b.index]
        pbase = pd.read_csv(PREV / "mcdm_v2/base_mcdm_v2.csv", index_col=0, encoding="utf-8-sig")
        scen(pb, pbase, "pre-correction bounds + published-scenario anchors + closed form (thesis v1)", "own")
        scen(pb, pbase, "pre-correction bounds + balanced-scenario anchors + closed form",
             canonical_anchors(b))
        scen(cur_b, pbase, "coupled bounds + published-scenario anchors + closed form", "own")
    scen(cur_b, b, "coupled bounds + balanced-scenario anchors + closed form (withdrawn rule)", "own")
    p1 = json.loads(check_listed_file(OUT, cert_manifest, "summary.json", CERTIFICATION_MANIFEST,
                                      "experiments/certification/certify_dominance.py").read_text())
    dec.append({"configuration": "coupled set + balanced anchors + exact certification (current)",
                "dominance_relations": p1["fixed_vulnerability"]["n_dominance"],
                "nondominated": p1["fixed_vulnerability"]["nondominated"]})

    atomic_to_csv(iv, OUT / "independent_verification_bounds.csv", index=False)
    atomic_to_csv(pd.DataFrame(rows2), OUT / "independent_verification_samples.csv", index=False)
    atomic_to_csv(pd.DataFrame(dec), OUT / "dominance_change_decomposition.csv", index=False)
    write_manifest(OUT, VERIFICATION_MANIFEST, "experiments/certification/independent_verification.py",
                   ["independent_verification_bounds.csv", "independent_verification_samples.csv",
                    "dominance_change_decomposition.csv"],
                   upstream={"certification": cert_manifest["run_id"]})
    print(iv["agree"].value_counts(), iv[["time_highs_s", "time_flow_s", "time_cbc_s"]].median())
    print(pd.DataFrame(rows2).to_string()); print(pd.DataFrame(dec).to_string())


if __name__ == "__main__":
    main()
