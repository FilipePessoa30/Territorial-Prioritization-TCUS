"""Diagnostics of the Metropolis sampler (canonical chain + 4 independent chains).

Canonical chain: seed 42, 10,000 samples (frozen npz; reproduced byte-identically).
Independent chains: seeds 101-104, started at four different admissible integer vertices
(balanced allocation and LP vertices for opposite objectives), 200,000 burn-in steps,
2,000 samples, thinning 1,000. Region-level statistics only.
"""
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / "results" / "robustness"
BURN, NS, THIN = 200_000, 2_000, 1_000


def inits():
    from tcus.baselines import b4_balanced
    from tcus.exact import ExactSolver
    from tcus.model import load_frozen_model
    fs = load_frozen_model(ROOT)
    S = ExactSolver(fs)
    noc = fs.is_nocol().astype(int)
    bal = None
    # balanced allocation (canonical starting point)
    from scipy.optimize import Bounds, LinearConstraint, milp  # noqa
    N, H, _ = b4_balanced(fs)
    xs = {}
    # vertices: max / min total NoCollection in the 10 largest-variance regions, and a random-cost vertex
    rng = np.random.default_rng(7)
    xs["max_noc_vertex"] = S.optimize(list(noc), "max").x
    xs["min_noc_vertex"] = S.optimize(list(noc), "min").x
    xs["random_cost_vertex"] = S.optimize([int(v) for v in rng.integers(-5, 6, fs.n)], "min").x
    return fs, xs


def run(args):
    name, x0, seed = args
    from tcus.chain import run_chain
    from tcus.model import load_frozen_model
    fs = load_frozen_model(ROOT)
    t = time.perf_counter()
    r = run_chain(fs, x0, seed, BURN, NS, THIN)
    r["time_s"] = time.perf_counter() - t; r["name"] = name; r["seed"] = seed
    return r


def ess(x):
    x = np.asarray(x, float); n = len(x)
    if x.std() == 0:
        return float("nan")
    x = x - x.mean()
    f = np.fft.rfft(x, 2 * n); ac = np.fft.irfft(f * np.conj(f))[:n]; ac /= ac[0]
    s = 0.0
    for k in range(1, n - 1, 2):     # Geyer initial positive sequence
        p = ac[k] + ac[k + 1]
        if p < 0:
            break
        s += p
    return n / (1 + 2 * s)


def main():
    from tcus.model import load_frozen_model
    fs, xs = inits()
    # balanced start = canonical: reconstruct exactly via B4 (same formulation)
    from tcus.baselines import b4_balanced
    import scipy  # noqa
    n = fs.n
    # balanced x is needed explicitly: re-solve and keep x
    from scipy.optimize import Bounds, LinearConstraint, milp
    import scipy.sparse as sp
    L, U = fs.L.astype(float), fs.U.astype(float)
    A_cat = sp.csr_matrix((np.ones(n), (fs.kcat, np.arange(n))), shape=(6, n))
    A_row = sp.csr_matrix((np.ones(n), (fs.rowi, np.arange(n))), shape=(fs.nrows, n))
    theta = np.array([(fs.R[k] - L[fs.kcat == k].sum()) / max(U[fs.kcat == k].sum() - L[fs.kcat == k].sum(), 1e-12) for k in range(6)])
    tgt = L + theta[fs.kcat] * (U - L); I = sp.identity(n, format="csr")
    res = milp(np.r_[np.zeros(n), np.ones(n)], constraints=[
        LinearConstraint(sp.hstack([A_cat, sp.csr_matrix((6, n))]), fs.R, fs.R),
        LinearConstraint(sp.hstack([A_row, sp.csr_matrix((fs.nrows, n))]), -np.inf, fs.rres),
        LinearConstraint(sp.hstack([I, I]), tgt, np.inf), LinearConstraint(sp.hstack([-I, I]), -tgt, np.inf)],
        integrality=np.r_[np.ones(n), np.zeros(n)], bounds=Bounds(np.r_[L, np.zeros(n)], np.r_[U, np.full(n, np.inf)]))
    xs = {"balanced": np.round(res.x[:n]).astype(np.int64), **xs}
    jobs = [(k, v, 101 + i) for i, (k, v) in enumerate(xs.items())]
    with Pool(4) as p:
        chains = p.map(run, jobs)
    npz = np.load(ROOT / "data/census_v2/feasible_allocations_ra_samples.npz")
    bounds = pd.read_csv(ROOT / "data/census_v2/indicator_bounds_by_ra.csv", index_col=0)
    sq = json.loads((ROOT / "data/census_v2/suppression_quality_report.json").read_text(encoding="utf-8"))
    rows = []
    regs = [r for r in fs.regions if r != 21]
    canonN = npz["NoCollection"]
    for j, r in enumerate(fs.regions):
        if r == 21:
            continue
        lo, hi = bounds.loc[r, "NoCollection_min"], bounds.loc[r, "NoCollection_max"]
        rng_w = max(hi - lo, 1)
        cn = canonN[:, j]
        allc = np.concatenate([c["N"][:, j] for c in chains])
        m = np.array([c["N"][:, j].mean() for c in chains]); v = np.array([c["N"][:, j].var(ddof=1) for c in chains])
        nn = NS
        W = v.mean(); B = nn * m.var(ddof=1)
        rhat = np.sqrt(((nn - 1) / nn * W + B / nn) / W) if W > 0 else float("nan")
        rows.append({"RA": r, "N_exact_min": int(lo), "N_exact_max": int(hi),
                     "canonical_min": int(cn.min()), "canonical_max": int(cn.max()),
                     "canonical_range_coverage": (cn.max() - cn.min()) / rng_w if hi > lo else 1.0,
                     "canonical_ess": ess(cn), "canonical_lag1_autocorr": float(pd.Series(cn).autocorr(1)) if cn.std() > 0 else float("nan"),
                     "multichain_min": int(allc.min()), "multichain_max": int(allc.max()),
                     "multichain_range_coverage": (allc.max() - allc.min()) / rng_w if hi > lo else 1.0,
                     "rhat_4chains": rhat, **{f"mean_{c['name']}": float(c["N"][:, j].mean()) for c in chains},
                     "mean_canonical": float(cn.mean())})
    diag = pd.DataFrame(rows)
    chain_rows = [{"chain": "canonical_seed42", "init": "balanced", "seed": 42, "samples": int(canonN.shape[0]),
                   "burn_in": 1_000_000, "thin": 2_000, "acceptance_A": sq["acceptance"].get("A"),
                   "acceptance_B": sq["acceptance"].get("B"), "duplicates": sq["duplicates_removed_info"]["n_duplicates"],
                   "unique": sq["duplicates_removed_info"]["n_unique"], "time_s": None}]
    for c in chains:
        chain_rows.append({"chain": f"independent_{c['name']}", "init": c["name"], "seed": c["seed"], "samples": NS,
                           "burn_in": BURN, "thin": THIN, "acceptance_A": c["acceptance"]["A"],
                           "acceptance_B": c["acceptance"]["B"], "duplicates": c["duplicates"], "unique": c["unique"],
                           "time_s": round(c["time_s"], 1)})
    diag.to_csv(OUT / "sampling_diagnostics.csv", index=False)
    pd.DataFrame(chain_rows).to_csv(OUT / "sampling_chains.csv", index=False)
    summ = {"regions_rhat_gt_1.1": int((diag.rhat_4chains > 1.1).sum()),
            "regions_rhat_gt_1.01": int((diag.rhat_4chains > 1.01).sum()),
            "max_rhat": float(diag.rhat_4chains.max()),
            "median_canonical_range_coverage": float(diag.canonical_range_coverage.median()),
            "min_canonical_range_coverage": float(diag.canonical_range_coverage.min()),
            "regions_canonical_reaching_both_exact_extremes": int(((diag.canonical_min == diag.N_exact_min) & (diag.canonical_max == diag.N_exact_max)).sum()),
            "median_canonical_ess": float(diag.canonical_ess.median()), "min_canonical_ess": float(diag.canonical_ess.min())}
    (OUT / "sampling_summary.json").write_text(json.dumps(summ, indent=1))
    print(pd.DataFrame(chain_rows).to_string()); print(summ)


if __name__ == "__main__":
    main()
