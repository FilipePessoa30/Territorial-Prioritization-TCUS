"""Certified robust dominance and rank intervals for TCUS under the coupled admissible set.

Definitions (fixed anchors a < b for the rate, c < d for vulnerability; weights wn, wv > 0):

    g(p)   = clip((p - a)/(b - a), 0, 1),   rate p_i(x) = N_i(x) / H_i(x)
    vz_i   = clip((v_i - c)/(d - c), 0, 1)
    s_i(x) = wn * g(p_i(x)) + wv * vz_i

Ranking: competition ("min") ranking, rank_i(x) = 1 + #{j : s_j(x) > s_i(x)}; tied regions
share the better position.

Weak robust dominance   a >=R b  iff  s_a(x) >= s_b(x) for every x in X.
Robust dominance        a  >R b  iff  a >=R b and s_a(x) > s_b(x) for at least one x in X.
Certified equality      a  =R b  iff  a >=R b and b >=R a (then s_a = s_b on all of X).
Incomparability         witnesses x, x' in X with s_a(x) > s_b(x) and s_b(x') > s_a(x').

All comparisons are done in exact rational arithmetic (fractions.Fraction); no numerical
tolerance enters any classification. Anchors are the canonical floating-point anchors
converted exactly to rationals; vulnerability is the exact decimal 1 - SPI/100.

"Certified" statements rest on (i) exact integer witnesses (feasibility verified with
integer arithmetic) and (ii) exact rational dual bounds over a totally unimodular system.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

import numpy as np

from .exact import ExactSolver
from .model import FeasibleSet


def clip01(q: Fraction) -> Fraction:
    return Fraction(0) if q < 0 else (Fraction(1) if q > 1 else q)


@dataclass
class ScoreSpec:
    a: Fraction   # rate anchor low
    b: Fraction   # rate anchor high
    c: Fraction   # vulnerability anchor low
    d: Fraction   # vulnerability anchor high
    wn: Fraction = Fraction(1, 2)
    wv: Fraction = Fraction(1, 2)

    def g(self, p: Fraction) -> Fraction:
        return clip01((p - self.a) / (self.b - self.a))

    def vz(self, v: Fraction) -> Fraction:
        return clip01((v - self.c) / (self.d - self.c))

    def score(self, p: Fraction, v: Fraction) -> Fraction:
        return self.wn * self.g(p) + self.wv * self.vz(v)

    lipschitz = True   # g is clip-linear: relaxation bound (p_j - p_i)^+ / (b - a) is valid


class MonotoneSpec(ScoreSpec):
    """Score with arbitrary fixed nondecreasing transforms g (rate) and h (vulnerability),
    evaluated exactly (functions must map Fraction -> Fraction). Certification uses exact
    marginal bounds and witnesses only (no Lipschitz relaxation)."""
    lipschitz = False

    def __init__(self, g_fn, h_fn, wn=Fraction(1, 2), wv=Fraction(1, 2)):
        super().__init__(Fraction(0), Fraction(1), Fraction(0), Fraction(1), Fraction(wn), Fraction(wv))
        self._g, self._h = g_fn, h_fn

    def g(self, p):
        return self._g(p)

    def vz(self, v):
        return self._h(v)


class Certifier:
    """Pairwise and rank certification for the analysed regions."""

    def __init__(self, fs: FeasibleSet, regions, vul: dict, spec: ScoreSpec, witness_pool=None,
                 vul_delta: Fraction = Fraction(0)):
        self.fs, self.spec = fs, spec
        self.solver = ExactSolver(fs)
        self.regions = list(regions)
        self.vul = {r: Fraction(vul[r]) for r in self.regions}
        self.vul_delta = Fraction(vul_delta)
        allidx = {r: j for j, r in enumerate(fs.regions)}
        self.ridx = [allidx[r] for r in self.regions]
        p = fs.pub.loc[fs.regions]
        self.Np = p[["Burned", "Buried", "Dumped", "Other"]].sum(axis=1).to_numpy(np.int64)
        self.Hp = p[["Direct", "Container", "Burned", "Buried", "Dumped", "Other"]].sum(axis=1).to_numpy(np.int64)
        noc = fs.is_nocol()
        self.cell_n = {r: ((fs.ra == r) & noc).astype(np.int64) for r in self.regions}
        self.cell_h = {r: (fs.ra == r).astype(np.int64) for r in self.regions}
        self.log = []          # optimisation diagnostics
        self.pool = []         # list of (label, N vector, H vector) over fs.regions (verified)
        if witness_pool:
            for lab, N, H in witness_pool:
                self.pool.append((lab, np.asarray(N, np.int64), np.asarray(H, np.int64)))
        self._ext = {}

    # ----------------------------------------------------- vulnerability box
    def vz_lo(self, r):
        return self.spec.vz(max(Fraction(0), self.vul[r] - self.vul_delta))

    def vz_hi(self, r):
        return self.spec.vz(min(Fraction(1), self.vul[r] + self.vul_delta))

    # ----------------------------------------------------- exact rate extremes
    def rate_extremes(self, r):
        if r in self._ext:
            return self._ext[r]
        k = self.fs.regions.index(r)
        out = {}
        for sense in ("min", "max"):
            lam, x, it, certs = self.solver.ratio_extreme(self.cell_n[r], self.Np[k], self.cell_h[r],
                                                         self.Hp[k], sense)
            N, H, _ = self.fs.region_totals(x)
            assert Fraction(int(N[k]), int(H[k])) == lam
            self.pool.append((f"rate_{sense}_RA{r}", N, H))
            for c in certs:
                self.log.append({"problem": f"rate_{sense}", "region": r, "iterations": it,
                                 **c.as_dict()})
            out[sense] = lam
        self._ext[r] = out
        return out

    def count_extremes(self, r, which="n"):
        """Exact min/max of N_r (which='n') or H_r (which='h') with certificates."""
        k = self.fs.regions.index(r)
        coef = self.cell_n[r] if which == "n" else self.cell_h[r]
        const = self.Np[k] if which == "n" else self.Hp[k]
        res = {}
        for sense in ("min", "max"):
            c = self.solver.optimize([int(v) for v in coef], sense, Fraction(int(const)))
            self.log.append({"problem": f"count_{which}_{sense}", "region": r, "iterations": 1, **c.as_dict()})
            res[sense] = (c.value, c.certified, c.x)
        return res

    # ----------------------------------------------------- pair primitives
    def _gap_at(self, j, i, N, H):
        """g(p_j) - g(p_i) at region totals (N,H) (vectors over fs.regions)."""
        kj, ki = self.fs.regions.index(j), self.fs.regions.index(i)
        return self.spec.g(Fraction(int(N[kj]), int(H[kj]))) - self.spec.g(Fraction(int(N[ki]), int(H[ki])))

    def exceeds(self, j, i, delta: Fraction, strict=True):
        """Decide whether there is x in X with g(p_j) - g(p_i) > delta (>= if not strict).
        Returns (True, evidence) with a feasible witness, (False, evidence) with a
        certificate that no such x exists, or (None, evidence) when inconclusive."""
        sp = self.spec
        ej, ei = self.rate_extremes(j), self.rate_extremes(i)
        gmax = sp.g(ej["max"]) - sp.g(ei["min"])
        ok = (lambda v: v > delta) if strict else (lambda v: v >= delta)
        if not ok(gmax):
            return False, "exact_marginal_rate_bounds"
        for lab, N, H in self.pool:
            if ok(self._gap_at(j, i, N, H)):
                return True, f"witness:{lab}"
        if not getattr(sp, "lipschitz", True):
            return None, "inconclusive_nonlinear_transform"
        # relaxation with fixed extreme denominators: p_j - p_i <= M over X
        M, N, H = self._pair_relaxation(j, i)
        if ok(self._gap_at(j, i, N, H)):
            return True, "witness:pair_relaxation_optimum"
        if M is not None:
            ub = min(gmax, max(Fraction(0), M) / (sp.b - sp.a))
            if not ok(ub):
                return False, "exact_lp_relaxation_bound"
        return None, "inconclusive_after_lp_relaxation"

    def _pair_relaxation(self, j, i):
        """Certified max over X of N_j(x)/H_j^min - N_i(x)/H_i^max, an upper bound on
        p_j(x) - p_i(x) (linear in x; exact over the TU polytope). Cached per ordered pair."""
        key = ("pair", j, i)
        if key in self._ext:
            return self._ext[key]
        kj, ki = self.fs.regions.index(j), self.fs.regions.index(i)
        hj_min = self.count_extremes_cached(j, "h")["min"]
        hi_max = self.count_extremes_cached(i, "h")["max"]
        coef = [Fraction(int(a), hj_min) - Fraction(int(b), hi_max)
                for a, b in zip(self.cell_n[j], self.cell_n[i])]
        const = Fraction(int(self.Np[kj]), hj_min) - Fraction(int(self.Np[ki]), hi_max)
        cert = self.solver.optimize(coef, "max", const)
        self.log.append({"problem": f"pair_relaxation_{j}_vs_{i}", "region": f"{j}|{i}", "iterations": 1,
                         **cert.as_dict()})
        M = cert.bound if cert.certified else None
        N, H, _ = self.fs.region_totals(cert.x)
        self.pool.append((f"pair_relax_{j}_{i}", N, H))
        self._ext[key] = (M, N, H)
        return self._ext[key]

    def count_extremes_cached(self, r, which):
        key = ("cnt", r, which)
        if key not in self._ext:
            e = self.count_extremes(r, which)
            assert e["min"][1] and e["max"][1]
            self._ext[key] = {"min": int(e["min"][0]), "max": int(e["max"][0])}
        return self._ext[key]

    def _cmp(self, j, i, vz_i, vz_j, strict):
        """Is there x (and vulnerability in the box) with s_j > s_i (>= if not strict),
        given the favourable vulnerability values vz_i (for i) and vz_j (for j)?"""
        sp = self.spec
        if sp.wn == 0:   # score does not depend on x
            val = sp.wv * (vz_j - vz_i)
            return (val > 0 if strict else val >= 0), "vulnerability_only_score"
        return self.exceeds(j, i, sp.wv * (vz_i - vz_j) / sp.wn, strict)

    # ----------------------------------------------------- dominance
    def classify_directed(self, a, b):
        """Directed comparison a vs b (does a robustly dominate b?) at vulnerability midpoint
        unless vul_delta > 0 (then worst case for a: v_a low, v_b high)."""
        sp = self.spec
        # reversal: exists x with s_b > s_a  <=>  g_b - g_a > wv (vz_a - vz_b) / wn
        rev, ev_rev = self._cmp(b, a, self.vz_lo(a), self.vz_hi(b), True)
        # strictness: exists x with s_a > s_b  <=>  g_a - g_b > wv (vz_b - vz_a)/wn
        # (with a vulnerability box the witness may use v_a high and v_b low; with
        #  vul_delta = 0 the two endpoints coincide)
        strict, ev_str = self._cmp(a, b, self.vz_lo(b), self.vz_hi(a), True)
        return rev, ev_rev, strict, ev_str

    def dominance_table(self):
        rows = []
        R = self.regions
        res = {}
        for a in R:
            for b in R:
                if a != b:
                    res[(a, b)] = self.classify_directed(a, b)
        for (a, b), (rev, ev_rev, strict, ev_str) in res.items():
            weak = rev is False                      # no x with s_b > s_a  (certified)
            back_weak = res[(b, a)][0] is False      # no x with s_a > s_b  (certified)
            if weak and back_weak:
                cls = "equality_certified"
            elif weak and strict is True:
                cls = "dominance_certified"
            elif weak and strict is None:
                cls = "inconclusive_weak_dominance_without_strict_witness"
            elif rev is True and res[(b, a)][0] is True:
                cls = "incomparability_by_feasible_reversal"
            elif rev is True:
                cls = "nondominance_demonstrated_by_witness"
            else:
                cls = "inconclusive"
            rows.append({"a": a, "b": b, "classification": cls, "reversal_exists": rev,
                         "reversal_evidence": ev_rev, "strict_witness_exists": strict,
                         "strict_evidence": ev_str})
        return rows

    # ----------------------------------------------------- joint witnesses
    def _count_above(self, i, S, N, H, mode):
        """#{j in S : s_j > s_i} at totals (N, H) with the most favourable vulnerability
        endpoints for the requested extreme (exact)."""
        sp = self.spec
        ki = self.fs.regions.index(i)
        gi = sp.g(Fraction(int(N[ki]), int(H[ki])))
        vi = self.vz_lo(i) if mode == "worst" else self.vz_hi(i)
        si = sp.wn * gi + sp.wv * vi
        c = 0
        for j in S:
            kj = self.fs.regions.index(j)
            vj = self.vz_hi(j) if mode == "worst" else self.vz_lo(j)
            c += (sp.wn * sp.g(Fraction(int(N[kj]), int(H[kj]))) + sp.wv * vj) > si
        return c

    def share_cache(self, other: "Certifier"):
        """Reuse exact rate/count extremes, pair relaxations and the witness pool of another
        certifier built on the SAME admissible set (they do not depend on the score)."""
        assert other.fs is self.fs
        self._ext.update(other._ext)
        self.pool = list(other.pool)
        return self

    def joint_witness(self, i, S, mode, samples=None):
        """Search an allocation where all j in S are above i (worst) or none is (best).
        Candidates: exact LP/Dinkelbach optima, verified MCMC samples (region totals),
        and targeted LPs; every candidate is evaluated in exact arithmetic."""
        target = len(S) if mode == "worst" else 0
        good = (lambda c: c == target)
        for lab, N, H in self.pool:
            if good(self._count_above(i, S, N, H, mode)):
                return f"joint_witness:{lab}"
        if samples is not None:
            sN, sH = samples
            # float screening, exact confirmation
            sp = self.spec
            idx = [self.fs.regions.index(r) for r in [i] + list(S)]
            a, b = float(sp.a), float(sp.b)
            g = np.clip((sN[:, idx] / sH[:, idx] - a) / (b - a), 0, 1)
            if mode == "worst":
                v = np.array([float(self.vz_lo(i))] + [float(self.vz_hi(j)) for j in S])
            else:
                v = np.array([float(self.vz_hi(i))] + [float(self.vz_lo(j)) for j in S])
            s = float(sp.wn) * g + float(sp.wv) * v
            cnt = (s[:, 1:] > s[:, [0]]).sum(axis=1)
            cand = np.flatnonzero(cnt == target) if mode == "worst" else np.flatnonzero(cnt == 0)
            for k in cand[:50]:
                if good(self._count_above(i, S, sN[k], sH[k], mode)):
                    return f"joint_witness:verified_mcmc_sample_{k}"
        # targeted LP: push S up and i down (worst) or the reverse (best)
        ki = self.fs.regions.index(i)
        hmin = {r: self.count_extremes_cached(r, "h")["min"] for r in [i] + list(S)}
        hmax = {r: self.count_extremes_cached(r, "h")["max"] for r in [i] + list(S)}
        sg = 1 if mode == "worst" else -1
        coef = [Fraction(0)] * self.fs.n
        for j in S:
            for t in np.flatnonzero(self.cell_n[j]):
                coef[t] += sg * Fraction(1, hmin[j] if sg > 0 else hmax[j])
        for t in np.flatnonzero(self.cell_n[i]):
            coef[t] -= sg * Fraction(len(S), hmax[i] if sg > 0 else hmin[i])
        cert = self.solver.optimize(coef, "max")
        Nn, Hh, _ = self.fs.region_totals(cert.x)
        self.pool.append((f"joint_{mode}_{i}", Nn, Hh))
        if good(self._count_above(i, S, Nn, Hh, mode)):
            return "joint_witness:targeted_lp"
        return ""

    # ----------------------------------------------------- rank intervals
    def rank_intervals(self, sampled_ranks=None):
        """Certified best/worst competition ranks with attainment status."""
        sp, R = self.spec, self.regions
        above = {}
        for i in R:
            for j in R:
                if i == j:
                    continue
                # can j be strictly above i?  g_j - g_i > wv (vz_i - vz_j)/wn with v_i low, v_j high
                can, ev_can = self._cmp(j, i, self.vz_lo(i), self.vz_hi(j), True)
                # can j be at or below i? exists x: s_i >= s_j  <=> g_i - g_j >= wv (vz_j - vz_i)/wn
                cannot_above, ev_le = self._cmp(i, j, self.vz_lo(j), self.vz_hi(i), False)
                above[(j, i)] = (can, ev_can, cannot_above, ev_le)
        out = []
        for i in R:
            always = [j for j in R if j != i and above[(j, i)][2] is False]
            possible = [j for j in R if j != i and above[(j, i)][0] is not False]
            sometimes = [j for j in possible if j not in always]
            undecided = [j for j in R if j != i and (above[(j, i)][0] is None or above[(j, i)][2] is None)]
            best, worst = 1 + len(always), 1 + len(possible)
            att_best = len(undecided) == 0 and len(sometimes) <= 1
            att_worst = len(undecided) == 0 and len(sometimes) <= 1
            ev_best = ev_worst = "single_pairwise_witness" if att_best else ""
            if len(undecided) == 0 and not att_worst:
                lab = self.joint_witness(i, sometimes, "worst", sampled_ranks)
                if lab:
                    att_worst, ev_worst = True, lab
            if len(undecided) == 0 and not att_best:
                lab = self.joint_witness(i, sometimes, "best", sampled_ranks)
                if lab:
                    att_best, ev_best = True, lab
            out.append({"region": i, "best_rank_bound": best, "worst_rank_bound": worst,
                        "best_attained": att_best, "worst_attained": att_worst,
                        "best_evidence": ev_best, "worst_evidence": ev_worst,
                        "n_always_above": len(always), "n_sometimes_above": len(sometimes),
                        "n_undecided_pairs": len(undecided),
                        "sometimes_above": ";".join(map(str, sometimes))})
        return out
