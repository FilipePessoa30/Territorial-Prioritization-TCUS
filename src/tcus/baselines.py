"""Baselines B0-B5 for region-level indicators under masked/suppressed cells.

All methods receive the same information: published cells, the mask, tract totals
v0007, category totals T_c and cell bounds [L, U] for masked cells.

B0  zero substitution         masked cells := 0 (equivalently: sum of published cells).
B1  complete-case             only tracts with no masked cell are aggregated.
B2  proportional raking       published region-category counts scaled by T_c / K_c so
                              that category totals are met (classical ratio adjustment).
B3  independent intervals     each masked cell in [L, U] independently; region intervals
                              [sum L, sum U]; no category totals, no tract coupling.
B3c category-coupled bounds   exact bounds with category totals but without the tract
                              coupling (the pre-correction model of the earlier analysis).
B4  point reconciliation      single integer completion in X closest (L1) to the
                              proportional target L + theta_c (U - L)  (canonical 'balanced').
B5  coupled set + certificate exact bounds over X (category totals AND tract sums),
                              exact rate extremes and certified pairwise relations.
B4 is the point estimate of B5; B5 adds the identified set and certificates.
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp
from scipy.optimize import Bounds, LinearConstraint, milp

from .model import CATS, NOCOL, FeasibleSet

NOC_IDX = [CATS.index(c) for c in NOCOL]


def region_from_cells(vals, ra, regions):
    """vals: (n_tract, 6) ints -> (N, H) per region."""
    idx = {r: j for j, r in enumerate(regions)}
    cj = np.array([idx[r] for r in ra])
    H = np.bincount(cj, weights=vals.sum(axis=1), minlength=len(regions))
    N = np.bincount(cj, weights=vals[:, NOC_IDX].sum(axis=1), minlength=len(regions))
    return N, H


def b0_zero(pub, mask, ra, regions):
    return region_from_cells(np.where(mask, 0, pub), ra, regions)


def b1_complete_case(pub, mask, ra, regions):
    keep = ~mask.any(axis=1)
    return region_from_cells(pub[keep], ra[keep], regions)


def b2_raking(pub, mask, ra, regions, totals):
    vals = np.where(mask, 0, pub).astype(float)
    K = vals.sum(axis=0)
    f = np.where(K > 0, np.array(totals, float) / np.where(K > 0, K, 1), 1.0)
    return region_from_cells(vals * f, ra, regions)


def b3_independent(fs: FeasibleSet):
    """Region bounds from independent cell intervals (no totals, no tract sums)."""
    noc = fs.is_nocol()
    out = {}
    pubN = fs.pub.loc[fs.regions, NOCOL].sum(axis=1).to_numpy()
    pubH = fs.pub.loc[fs.regions, CATS].sum(axis=1).to_numpy()
    for k, r in enumerate(fs.regions):
        m = fs.ra == r
        out[r] = {"N_min": pubN[k] + fs.L[m & noc].sum(), "N_max": pubN[k] + fs.U[m & noc].sum(),
                  "H_min": pubH[k] + fs.L[m].sum(), "H_max": pubH[k] + fs.U[m].sum()}
    return out


def lp_region_bounds(fs: FeasibleSet):
    """Exact region count bounds over X by LP (TU => integral); returns dict and #LPs."""
    from scipy.optimize import linprog
    n = fs.n
    A_cat = sp.csr_matrix((np.ones(n), (fs.kcat, np.arange(n))), shape=(6, n))
    A_row = sp.csr_matrix((np.ones(n), (fs.rowi, np.arange(n))), shape=(fs.nrows, n))
    bnds = np.column_stack([fs.L, fs.U])
    noc = fs.is_nocol()
    pubN = fs.pub.loc[fs.regions, NOCOL].sum(axis=1).to_numpy()
    pubH = fs.pub.loc[fs.regions, CATS].sum(axis=1).to_numpy()
    out, calls = {}, 0
    for k, r in enumerate(fs.regions):
        d = {}
        for nm, msk, base in (("N", (fs.ra == r) & noc, pubN[k]), ("H", fs.ra == r, pubH[k])):
            if not msk.any():
                d[nm + "_min"] = d[nm + "_max"] = int(base)
                continue
            c = msk.astype(float)
            for sense, sg in (("min", 1), ("max", -1)):
                res = linprog(sg * c, A_ub=A_row, b_ub=fs.rres.astype(float), A_eq=A_cat, b_eq=fs.R.astype(float),
                              bounds=bnds, method="highs")
                calls += 1
                if res.status != 0:
                    raise RuntimeError(res.message)
                d[f"{nm}_{sense}"] = int(base) + int(round(sg * res.fun))
        out[r] = d
    return out, calls


def b4_balanced(fs: FeasibleSet, time_limit=120):
    """Canonical balanced completion (same formulation as tools/suppression_analysis_v2.py)."""
    n, nr = fs.n, fs.nrows
    L, U = fs.L.astype(float), fs.U.astype(float)
    A_cat = sp.csr_matrix((np.ones(n), (fs.kcat, np.arange(n))), shape=(6, n))
    A_row = sp.csr_matrix((np.ones(n), (fs.rowi, np.arange(n))), shape=(nr, n))
    R = fs.R.astype(float)
    theta = np.zeros(6)
    for k in range(6):
        m = fs.kcat == k
        den = U[m].sum() - L[m].sum()
        theta[k] = (R[k] - L[m].sum()) / max(den, 1e-12)
    target = L + theta[fs.kcat] * (U - L)
    I = sp.identity(n, format="csr")
    cons = [LinearConstraint(sp.hstack([A_cat, sp.csr_matrix((6, n))]), R, R),
            LinearConstraint(sp.hstack([A_row, sp.csr_matrix((nr, n))]), -np.inf, fs.rres.astype(float)),
            LinearConstraint(sp.hstack([I, I]), target, np.inf),
            LinearConstraint(sp.hstack([-I, I]), -target, np.inf)]
    res = milp(np.r_[np.zeros(n), np.ones(n)], constraints=cons, integrality=np.r_[np.ones(n), np.zeros(n)],
               bounds=Bounds(np.r_[L, np.zeros(n)], np.r_[U, np.full(n, np.inf)]),
               options={"time_limit": time_limit})
    if res.x is None:
        raise RuntimeError(res.message)
    x = np.round(res.x[:n]).astype(np.int64)
    assert fs.check(x)
    N, H, _ = fs.region_totals(x)
    return N, H, {"status": int(res.status), "mip_gap": getattr(res, "mip_gap", None), "objective": float(res.fun)}
