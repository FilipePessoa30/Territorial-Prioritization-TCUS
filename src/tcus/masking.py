"""Controlled masking of ORIGINALLY PUBLIC tract cells (validation benchmark).

The benchmark universe is the set of tracts whose six waste-disposal cells were all
published (no 'X'). No confidential value is used, estimated or targeted: masked values
are known public counts, which provide the reference for evaluation.

Mechanisms (none is claimed to reproduce IBGE's suppression rule):
  MCAR       uniform random cells.
  MNAR_size  cells sampled with probability proportional to 1/(1+value)
             (smaller counts more likely masked: magnitude-dependent).
  MAR_tract  cells sampled with probability proportional to 1/v0007 of their tract
             (observable characteristic: small tracts more likely masked).
  RULE_k     only cells with 3 <= value <= k are masked (k is the smallest threshold
             giving enough candidates); the analyst knows the rule -> bounds [3, k].
Analyst bounds for MCAR / MNAR_size / MAR_tract are agnostic: [0, min(r_s, R_c)].
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .model import CATS, VARS, FeasibleSet

MECHANISMS = ["MCAR", "MNAR_size", "MAR_tract", "RULE_k"]


class MaskInfeasible(ValueError):
    """Raised when a mechanism cannot mask the requested fraction of cells."""


def complete_universe(sec: pd.DataFrame):
    raw = sec[list(VARS)]
    complete = ~raw.eq("X").any(axis=1)
    s = sec[complete].reset_index(drop=True)
    vals = s[list(VARS)].astype(int).to_numpy()
    return vals, s["v0007"].to_numpy(np.int64), s["ra_code"].to_numpy(np.int64)


def draw_mask(vals, v0007, mech, frac, rng):
    n = vals.size
    m = int(round(frac * n))
    flat = vals.ravel()
    info = {}
    if mech == "MCAR":
        pick = rng.choice(n, m, replace=False)
    elif mech in ("MNAR_size", "MAR_tract"):
        w = 1.0 / (1.0 + flat) if mech == "MNAR_size" else np.repeat(1.0 / np.maximum(v0007, 1), 6)
        # weighted sampling without replacement (Efraimidis-Spirakis keys)
        keys = rng.random(n) ** (1.0 / w)
        pick = np.argpartition(-keys, m)[:m]
    elif mech == "RULE_k":
        eligible = int((flat >= 3).sum())
        if eligible < m:   # the rule cannot reach the target fraction for any k
            raise MaskInfeasible(f"RULE_k: {eligible} cells with value >= 3 < {m} requested "
                                 f"({eligible / n:.4f} of {n} cells < {frac})")
        k = 3
        while ((flat >= 3) & (flat <= k)).sum() < m:
            k += 1
        cand = np.flatnonzero((flat >= 3) & (flat <= k))
        pick = rng.choice(cand, m, replace=False)
        info["k"] = int(k)
    else:
        raise ValueError(mech)
    mask = np.zeros(n, bool); mask[pick] = True
    return mask.reshape(vals.shape), info


def masked_feasible_set(vals, v0007, ra, mask, mech, info) -> FeasibleSet:
    T = vals.sum(axis=0)
    pubv = np.where(mask, 0, vals)
    R = T - pubv.sum(axis=0)
    rres_all = v0007 - pubv.sum(axis=1)
    rows = np.flatnonzero(mask.any(axis=1))
    L, U, K, RI, RA = [], [], [], [], []
    for ri, s in enumerate(rows):
        for k in np.flatnonzero(mask[s]):
            if mech == "RULE_k":
                lo, up = 3, min(info["k"], int(rres_all[s]))
            else:
                lo, up = 0, min(int(rres_all[s]), int(R[k]))
            L.append(lo); U.append(up); K.append(k); RI.append(ri); RA.append(int(ra[s]))
    pub = pd.DataFrame(pubv, columns=CATS).assign(RA=ra).groupby("RA")[CATS].sum()
    return FeasibleSet(L=np.array(L, np.int64), U=np.array(U, np.int64), kcat=np.array(K, np.int64),
                       rowi=np.array(RI, np.int64), rres=rres_all[rows].astype(np.int64),
                       R=R.astype(np.int64), ra=np.array(RA, np.int64), regions=sorted(pub.index.tolist()),
                       pub=pub.astype(np.int64), full_row=mask[rows].all(axis=1)[np.array(RI, int)] if RI else None)
