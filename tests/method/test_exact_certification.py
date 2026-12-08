"""Mathematical verification of the exact certification machinery.

Small ARTIFICIAL instances are used only to test mathematical properties against
exhaustive enumeration; they are not census data and are not presented as results.
"""
import itertools
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from tcus.certify import Certifier, MonotoneSpec, ScoreSpec  # noqa: E402
from tcus.exact import ExactSolver, flow_optimum  # noqa: E402
from tcus.model import CATS, FeasibleSet  # noqa: E402

F = Fraction


def make_instance(seed=0, n_rows=4, regions=(1, 2, 3)):
    """Random small coupled instance (categories 0..3 used; 4..5 empty)."""
    rng = np.random.default_rng(seed)
    L, U, K, RI, RA = [], [], [], [], []
    row_ra = [regions[i % len(regions)] for i in range(n_rows)]
    for s in range(n_rows):
        cats = rng.choice(4, size=int(rng.integers(1, 4)), replace=False)
        for k in sorted(cats):
            lo = int(rng.integers(0, 2)); up = lo + int(rng.integers(0, 3))
            L.append(lo); U.append(up); K.append(int(k)); RI.append(s); RA.append(row_ra[s])
    L, U, K, RI = map(np.array, (L, U, K, RI))
    # choose a feasible point to define totals
    x = np.array([int(rng.integers(l, u + 1)) for l, u in zip(L, U)])
    R = np.bincount(K, weights=x, minlength=6).astype(np.int64)
    rres = (np.bincount(RI, weights=x, minlength=n_rows) + rng.integers(0, 2, n_rows)).astype(np.int64)
    pub = pd.DataFrame({c: rng.integers(5, 40, len(regions)) for c in CATS}, index=list(regions))
    pub["Buried"] = rng.integers(0, 3, len(regions)); pub["Burned"] = rng.integers(0, 3, len(regions))
    return FeasibleSet(L=L.astype(np.int64), U=U.astype(np.int64), kcat=K.astype(np.int64), rowi=RI.astype(np.int64),
                       rres=rres, R=R, ra=np.array(RA, np.int64), regions=list(regions), pub=pub.astype(np.int64))


def enumerate_X(fs):
    pts = []
    for x in itertools.product(*[range(int(l), int(u) + 1) for l, u in zip(fs.L, fs.U)]):
        if fs.check(np.array(x, dtype=np.int64)):
            pts.append(np.array(x, dtype=np.int64))
    return pts


def brute_scores(fs, spec, vul, pts):
    S = []
    for x in pts:
        N, H, _ = fs.region_totals(x)
        S.append([spec.score(F(int(N[k]), int(H[k])), vul[r]) for k, r in enumerate(fs.regions)])
    return S


@pytest.mark.parametrize("seed", range(8))
def test_lp_bounds_equal_enumeration_and_flow(seed):
    fs = make_instance(seed)
    pts = enumerate_X(fs)
    assert pts, "instance must be feasible"
    S = ExactSolver(fs)
    noc = fs.is_nocol()
    for r in fs.regions:
        for msk in ((fs.ra == r) & noc, fs.ra == r):
            c = msk.astype(int)
            vals = [int(c @ x) for x in pts]
            lo, hi = S.optimize(list(c), "min"), S.optimize(list(c), "max")
            assert lo.certified and hi.certified
            assert int(lo.value) == min(vals) and int(hi.value) == max(vals)
            assert flow_optimum(fs, c, "min")[0] == min(vals) and flow_optimum(fs, c, "max")[0] == max(vals)
            assert fs.check(lo.x) and fs.check(hi.x)


@pytest.mark.parametrize("seed", range(6))
def test_dinkelbach_rate_extremes_exact(seed):
    fs = make_instance(seed)
    pts = enumerate_X(fs)
    c = Certifier(fs, fs.regions, {r: F(1, 2) for r in fs.regions}, ScoreSpec(F(0), F(1, 2), F(0), F(1)))
    for r in fs.regions:
        k = fs.regions.index(r)
        rates = []
        for x in pts:
            N, H, _ = fs.region_totals(x)
            rates.append(F(int(N[k]), int(H[k])))
        e = c.rate_extremes(r)
        assert e["min"] == min(rates) and e["max"] == max(rates)


@pytest.mark.parametrize("seed", range(10))
def test_dominance_and_rank_intervals_match_enumeration(seed):
    fs = make_instance(seed)
    pts = enumerate_X(fs)
    rng = np.random.default_rng(100 + seed)
    vul = {r: F(int(rng.integers(20, 60)), 100) for r in fs.regions}
    spec = ScoreSpec(F(0), F(1, 4), F(1, 5), F(3, 5))
    S = brute_scores(fs, spec, vul, pts)
    R = fs.regions
    cert = Certifier(fs, R, vul, spec)
    rows = {(d["a"], d["b"]): d["classification"] for d in cert.dominance_table()}
    for i, a in enumerate(R):
        for j, b in enumerate(R):
            if i == j:
                continue
            ge = all(s[i] >= s[j] for s in S); gt = any(s[i] > s[j] for s in S)
            le = all(s[i] <= s[j] for s in S)
            cls = rows[(a, b)]
            assert not cls.startswith("inconclusive")
            assert (cls == "dominance_certified") == (ge and gt)
            assert (cls == "equality_certified") == (ge and le)
            if cls == "incomparability_by_feasible_reversal":
                assert any(s[i] > s[j] for s in S) and any(s[j] > s[i] for s in S)
    ranks = [[1 + sum(s[j] > s[i] for j in range(len(R)) if j != i) for i in range(len(R))] for s in S]
    for row in cert.rank_intervals():
        i = R.index(row["region"])
        lo = min(r[i] for r in ranks); hi = max(r[i] for r in ranks)
        assert row["best_rank_bound"] <= lo and row["worst_rank_bound"] >= hi
        if row["best_attained"]:
            assert row["best_rank_bound"] == lo
        if row["worst_attained"]:
            assert row["worst_rank_bound"] == hi


def test_ties_and_constant_criteria():
    fs = make_instance(3)
    # identical vulnerability and rate clipped at zero for every region -> all scores equal
    spec = ScoreSpec(F(9, 10), F(1), F(0), F(1))      # anchors above any attainable rate
    vul = {r: F(1, 2) for r in fs.regions}
    cert = Certifier(fs, fs.regions, vul, spec)
    cls = {d["classification"] for d in cert.dominance_table()}
    assert cls == {"equality_certified"}
    rk = cert.rank_intervals()
    assert all(r["best_rank_bound"] == 1 and r["worst_rank_bound"] == 1 for r in rk)


def test_infeasible_instance_raises():
    fs = make_instance(1)
    fs.R = fs.R + np.array([10**6, 0, 0, 0, 0, 0])
    with pytest.raises(RuntimeError):
        ExactSolver(fs).optimize([0] * fs.n, "min")


def test_near_equal_scores_resolved_exactly():
    """Scores differing by 1e-15 must be ordered correctly (no tolerance in exact mode)."""
    spec = ScoreSpec(F(0), F(1), F(0), F(1))
    a = spec.score(F(1, 3), F(1, 2)); b = spec.score(F(1, 3) - F(1, 10**15), F(1, 2))
    assert a > b and float(a) - float(b) < 1e-14


def test_monotone_spec_without_relaxation_is_sound():
    fs = make_instance(5)
    pts = enumerate_X(fs)
    def g(p):
        return p / (1 + p)
    def h(v):
        return v * v
    spec = MonotoneSpec(g, h)
    vul = {r: F(k + 1, 10) for k, r in enumerate(fs.regions)}
    S = brute_scores(fs, spec, vul, pts)
    cert = Certifier(fs, fs.regions, vul, spec)
    for d in cert.dominance_table():
        i, j = fs.regions.index(d["a"]), fs.regions.index(d["b"])
        if d["classification"] == "dominance_certified":
            assert all(s[i] >= s[j] for s in S) and any(s[i] > s[j] for s in S)


def test_weight_interval_endpoint_argument():
    """Dominance for all w in [w1,w2] follows from dominance at both endpoints (score affine in w)."""
    fs = make_instance(2)
    pts = enumerate_X(fs)
    vul = {r: F(k + 2, 10) for k, r in enumerate(fs.regions)}
    def dom(w):
        sp = ScoreSpec(F(0), F(1, 4), F(0), F(1), w, 1 - w)
        return {(d["a"], d["b"]) for d in Certifier(fs, fs.regions, vul, sp).dominance_table()
                if d["classification"] == "dominance_certified"}
    both = dom(F(3, 10)) & dom(F(7, 10))
    for w in (F(4, 10), F(1, 2), F(6, 10)):
        sp = ScoreSpec(F(0), F(1, 4), F(0), F(1), w, 1 - w)
        S = brute_scores(fs, sp, vul, pts)
        for a, b in both:
            i, j = fs.regions.index(a), fs.regions.index(b)
            assert all(s[i] >= s[j] for s in S)
