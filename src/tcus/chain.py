"""Metropolis chain over X with the same move set as tools/suppression_analysis_v2.py.

Move A: +1/-1 between two free cells of the same category (needs slack in the receiving
tract). Move B: +1/-1/+1/-1 cycle over two categories in two tracts (tract and category
sums preserved). Proposals are symmetric and the target is uniform over the integer points
of X *reachable by these moves*; irreducibility over X is not established.
"""
from __future__ import annotations

import random

import numpy as np

from .model import FeasibleSet


def run_chain(fs: FeasibleSet, x0, seed, burn_in, n_samples, thin, regions=None, record_x_hash=True):
    import array
    import hashlib
    regions = regions or fs.regions
    rnd = random.Random(seed)
    x = [int(v) for v in x0]
    L = [int(v) for v in fs.L]; U = [int(v) for v in fs.U]
    kcat = [int(v) for v in fs.kcat]; rown = [int(v) for v in fs.rowi]
    slack = [int(v) for v in fs.rres - np.bincount(fs.rowi, weights=np.asarray(x0), minlength=fs.nrows).astype(np.int64)]
    ridx = {r: j for j, r in enumerate(fs.regions)}
    cra = [ridx[int(r)] for r in fs.ra]
    noc = fs.is_nocol().tolist()
    free = [j for j in range(fs.n) if L[j] < U[j]]
    by_cat = [[j for j in free if kcat[j] == k] for k in range(6)]
    cell_at = {(rown[j], kcat[j]): j for j in free}
    row_cats = {}
    for (s, k) in cell_at:
        row_cats.setdefault(s, []).append(k)
    multi = [s for s, ks in row_cats.items() if len(ks) >= 2]
    pair_rows = {}
    for s in multi:
        for k1 in row_cats[s]:
            for k2 in row_cats[s]:
                if k1 != k2:
                    pair_rows.setdefault((k1, k2), []).append(s)
    nreg = len(fs.regions)
    Nadd = [0] * nreg; Hadd = [0] * nreg
    for j in range(fs.n):
        Hadd[cra[j]] += x[j]
        if noc[j]:
            Nadd[cra[j]] += x[j]
    acc = {"A": [0, 0], "B": [0, 0]}

    def bump(j, d):
        x[j] += d; a = cra[j]; Hadd[a] += d
        if noc[j]:
            Nadd[a] += d

    def step():
        if rnd.random() < 0.5:
            acc["A"][1] += 1
            i = free[int(rnd.random() * len(free))]
            lst = by_cat[kcat[i]]
            j = lst[int(rnd.random() * len(lst))]
            if i == j or x[i] + 1 > U[i] or x[j] - 1 < L[j]:
                return
            si, sj = rown[i], rown[j]
            if si != sj:
                if slack[si] < 1:
                    return
                slack[si] -= 1; slack[sj] += 1
            bump(i, 1); bump(j, -1); acc["A"][0] += 1
        else:
            acc["B"][1] += 1
            if not multi:
                return
            s1 = multi[int(rnd.random() * len(multi))]
            ks = row_cats[s1]
            k1 = ks[int(rnd.random() * len(ks))]; k2 = ks[int(rnd.random() * len(ks))]
            if k1 == k2:
                return
            lst = pair_rows[(k1, k2)]
            s2 = lst[int(rnd.random() * len(lst))]
            if s2 == s1:
                return
            a, b_ = cell_at[(s1, k1)], cell_at[(s1, k2)]
            c_, d = cell_at[(s2, k2)], cell_at[(s2, k1)]
            if x[a] + 1 > U[a] or x[b_] - 1 < L[b_] or x[c_] + 1 > U[c_] or x[d] - 1 < L[d]:
                return
            bump(a, 1); bump(b_, -1); bump(c_, 1); bump(d, -1); acc["B"][0] += 1

    for _ in range(burn_in):
        step()
    pubN = fs.pub.loc[fs.regions, ["Burned", "Buried", "Dumped", "Other"]].sum(axis=1).to_numpy()
    pubH = fs.pub.loc[fs.regions].sum(axis=1).to_numpy()
    Ns = np.zeros((n_samples, nreg), np.int64); Hs = np.zeros_like(Ns)
    seen, dup = set(), 0
    for k in range(n_samples):
        for _ in range(thin):
            step()
        Ns[k] = pubN + np.array(Nadd); Hs[k] = pubH + np.array(Hadd)
        if record_x_hash:
            h = hashlib.sha256(array.array("h", x).tobytes()).hexdigest()
            dup += h in seen; seen.add(h)
    assert fs.check(np.array(x))
    return {"N": Ns, "H": Hs, "acceptance": {k: v[0] / max(v[1], 1) for k, v in acc.items()},
            "duplicates": dup, "unique": len(seen), "n_free": len(free)}
