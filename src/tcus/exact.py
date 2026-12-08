"""Exact optimisation over the coupled admissible set X with verifiable certificates.

Because the constraint matrix of X is totally unimodular (bipartite incidence of
category rows and tract rows) and all data are integers, for any linear objective
c the LP optimum over the relaxation equals the integer optimum and is attained at
an integer vertex. Each optimum returned here carries two certificates:

* primal: an integer allocation x, checked exactly with integer arithmetic;
* dual: a Lagrangian lower bound computed in exact rational arithmetic
  (fractions.Fraction) from the solver's dual values. For any multipliers y (free,
  category rows) and mu <= 0 (tract rows) and any x in X,

      c'x >= y'R + mu'r + sum_j min(d_j L_j, d_j U_j),   d = c - A_cat'y - A_row'mu.

  If c has rational entries with common denominator D, every value c'x is a multiple
  of 1/D, so a bound strictly greater than v - 1/D proves that v is the optimum.

An independent exact solver (network simplex on integer data, networkx) is provided
for cross-checking; it does not use HiGHS.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from fractions import Fraction

import numpy as np
import scipy.sparse as sp
from scipy.optimize import linprog

from .model import FeasibleSet


@dataclass
class Certificate:
    sense: str                 # "min" or "max"
    value: Fraction            # exact objective value of the integer witness (incl. constant)
    bound: Fraction            # exact rational dual bound (incl. constant)
    denominator: int           # common denominator D of the objective coefficients
    certified: bool            # bound proves optimality of value
    x: np.ndarray              # integer witness
    solver_status: str
    solver_time_s: float
    gap: float                 # |value - bound| as float

    def as_dict(self):
        return {"sense": self.sense, "value": str(self.value), "value_float": float(self.value),
                "dual_bound": str(self.bound), "dual_bound_float": float(self.bound),
                "abs_gap": self.gap, "denominator": self.denominator,
                "certified_optimal": self.certified, "solver_status": self.solver_status,
                "solver_time_s": round(self.solver_time_s, 4)}


class ExactSolver:
    def __init__(self, fs: FeasibleSet):
        self.fs = fs
        n = fs.n
        self.A_cat = sp.csr_matrix((np.ones(n), (fs.kcat, np.arange(n))), shape=(6, n))
        self.A_row = sp.csr_matrix((np.ones(n), (fs.rowi, np.arange(n))), shape=(fs.nrows, n))
        self.Lf = [Fraction(int(v)) for v in fs.L]
        self.Uf = [Fraction(int(v)) for v in fs.U]
        self.n_calls = 0
        self.time = 0.0

    # ------------------------------------------------------------------ LP
    def _lp(self, cvec):
        t = time.perf_counter()
        r = linprog(cvec, A_ub=self.A_row, b_ub=self.fs.rres.astype(float),
                    A_eq=self.A_cat, b_eq=self.fs.R.astype(float),
                    bounds=np.column_stack([self.fs.L, self.fs.U]), method="highs")
        dt = time.perf_counter() - t
        self.n_calls += 1
        self.time += dt
        return r, dt

    def _dual_bound(self, cfrac, y, mu):
        """Exact Lagrangian lower bound for min c'x over X (multipliers rationalised)."""
        fs = self.fs
        yq = [Fraction(float(v)) for v in y]
        muq = [min(Fraction(float(v)), Fraction(0)) for v in mu]   # enforce mu <= 0
        bound = sum(yq[k] * int(fs.R[k]) for k in range(6))
        bound += sum(m * int(r) for m, r in zip(muq, fs.rres) if m != 0)
        for j in range(fs.n):
            d = cfrac[j] - yq[fs.kcat[j]] - muq[fs.rowi[j]]
            bound += d * (self.Lf[j] if d >= 0 else self.Uf[j])
        return bound

    def optimize(self, coef, sense="min", const=Fraction(0)) -> Certificate:
        """Exact optimum of const + coef'x over X; coef: sequence of Fraction/int."""
        cfrac = [Fraction(c) for c in coef]
        D = 1
        for c in cfrac:
            D = D * c.denominator // math.gcd(D, c.denominator)
        sgn = 1 if sense == "min" else -1
        cmin = [sgn * c for c in cfrac]
        r, dt = self._lp(np.array([float(c) for c in cmin]))
        if r.status != 0:
            raise RuntimeError(f"LP failed: {r.message}")
        x = np.round(r.x).astype(np.int64)
        if not (np.abs(r.x - x) < 1e-6).all() or not self.fs.check(x):
            raise RuntimeError("LP vertex not integral/feasible (unexpected for a TU system)")
        val_min = sum((cmin[j] * int(x[j]) for j in np.flatnonzero(x)), Fraction(0))
        bound_min = self._dual_bound(cmin, r.eqlin.marginals, r.ineqlin.marginals)
        certified = bound_min > val_min - Fraction(1, D)
        value = const + sgn * val_min
        bound = const + sgn * bound_min
        return Certificate(sense, value, bound, D, bool(certified), x,
                           f"highs_status_{r.status}", dt, abs(float(value - bound)))

    # --------------------------------------------- linear-fractional (exact)
    def ratio_extreme(self, num_coef, num_const, den_coef, den_const, sense="min", max_iter=50):
        """Exact min/max of (num_const + num'x)/(den_const + den'x) over X (den > 0) by
        Dinkelbach iterations; each step is an exact certified linear optimisation.
        Returns (ratio Fraction, witness x, iterations, list of certificates)."""
        x0 = self.optimize([0] * self.fs.n, "min").x
        nc = np.asarray(num_coef, dtype=np.int64); dc = np.asarray(den_coef, dtype=np.int64)
        lam = Fraction(int(num_const + nc @ x0), int(den_const + dc @ x0))
        certs = []
        for it in range(1, max_iter + 1):
            coef = [Fraction(int(a)) - lam * int(b) for a, b in zip(nc, dc)]
            const = Fraction(int(num_const)) - lam * int(den_const)
            cert = self.optimize(coef, sense, const)
            certs.append(cert)
            if not cert.certified:
                raise RuntimeError("uncertified Dinkelbach step")
            if cert.value == 0:            # F(lambda) = 0 exactly: lambda optimal
                return lam, cert.x, it, certs
            x = cert.x
            lam = Fraction(int(num_const + nc @ x), int(den_const + dc @ x))
        raise RuntimeError("Dinkelbach did not converge")


# ------------------------------------------------ independent exact solver
def flow_optimum(fs: FeasibleSet, coef_int, sense="min"):
    """Independent exact optimum of coef'x over X via network simplex (networkx) on
    integer data. Returns (value, x). coef_int must be integers."""
    import networkx as nx
    sgn = 1 if sense == "min" else -1
    G = nx.DiGraph()
    L = fs.L.astype(np.int64)
    cat_sup = np.array(fs.R, dtype=np.int64) - np.bincount(fs.kcat, weights=L, minlength=6).astype(np.int64)
    row_used = np.bincount(fs.rowi, weights=L, minlength=fs.nrows).astype(np.int64)
    total = int(cat_sup.sum())
    for k in range(6):
        G.add_node(("c", k), demand=-int(cat_sup[k]))
    for s in range(fs.nrows):
        G.add_node(("s", s), demand=0)
    G.add_node("T", demand=total)
    for s in range(fs.nrows):
        cap = int(min(fs.rres[s], 10**12) - row_used[s])
        if cap < 0:
            raise ValueError("lower bounds exceed tract residual")
        G.add_edge(("s", s), "T", capacity=cap, weight=0)
    for j in range(fs.n):
        G.add_edge(("c", int(fs.kcat[j])), ("s", int(fs.rowi[j])),
                   capacity=int(fs.U[j] - fs.L[j]), weight=int(sgn * coef_int[j]))
    flow = nx.min_cost_flow(G)
    x = np.array([int(fs.L[j]) + flow[("c", int(fs.kcat[j]))][("s", int(fs.rowi[j]))]
                  for j in range(fs.n)], dtype=np.int64)
    assert fs.check(x)
    return int(np.dot(np.asarray(coef_int, dtype=object), x.astype(object))), x
