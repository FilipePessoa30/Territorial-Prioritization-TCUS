"""Normalisation study and final MCDM v2 specification (TCUS), legacy pipeline stage.

Does not modify the legacy baseline (v1), census_v2, the suppression analysis or the
mcdm_v2 outputs. Rank intervals: guaranteed (analytical) and sampled (feasible ensemble).

NOTE: the dominance analysis in this script (part 7: conservative rate bounds plus
a MILP refinement) is the earlier procedure and is superseded. The certified results
of the article (496 pairs: 488 dominance, 1 equality, 7 incomparable; exact rank
intervals) come from src/tcus and experiments/certification (exact rate extremes and dual
certificates). This script is kept because its outputs are part of the frozen snapshot.
Text values written to the outputs keep their original Portuguese wording (frozen
snapshot); their English meaning is given in comments.
Usage: python tools/mcdm_v2_final.py
"""
import itertools
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.stats import kendalltau, spearmanr

BASE = Path(__file__).resolve().parents[1]
M2 = BASE / "data" / "mcdm_v2"
CENSUS = BASE / "data" / "census_v2"
OUT = BASE / "data" / "mcdm_v2_final"

W = {"NoCollectionRate": 0.5, "Vulnerability": 0.5}
Q_LO, Q_HI = 0.05, 0.95
SEED_P, SEED_B, SEED_D = 45, 46, 47


# ----------------------------------------------------------- normalisations
def n0(x): lo, hi = x.min(), x.max(); return (x - lo) / (hi - lo) if hi > lo else x * 0
def n1(x): return x.clip(0, 1)                       # theoretical domain [0,1]
def n2(x): return (x.rank(method="average") - 1) / (len(x) - 1)
def n3(x, lo=None, hi=None):
    lo = x.quantile(Q_LO) if lo is None else lo
    hi = x.quantile(Q_HI) if hi is None else hi
    return ((x - lo) / (hi - lo)).clip(0, 1) if hi > lo else x * 0 + 0.5
def n4(x):
    med = x.median(); mad = (x - med).abs().median() * 1.4826
    if mad == 0:
        return x * 0 + 0.5
    z = (x - med) / mad
    return z / (1 + z.abs()) / 2 + 0.5
def n5(x):   # exploratory: value function with percentile thresholds
    a, b, c = x.quantile(0.25), x.quantile(0.75), x.quantile(0.95)
    out = pd.Series(np.interp(x, [x.min(), a, b, c, max(c, x.max()) + 1e-12],
                              [0, 0.1, 0.6, 1.0, 1.0]), index=x.index)
    return out

NORMS = {"N0_sample_minmax": n0, "N1_theoretical": n1, "N2_percentile": n2,
         "N3_robust_minmax": n3, "N4_robust_zscore": n4,
         "N5_policy_exploratory": n5}


def score(df, fn, w=W):
    return sum(v * fn(df[c]) for c, v in w.items())


def rk(s):
    return s.rank(ascending=False, method="min").astype(int)


def cmp_ranks(ra_, rb_, k5=5, k10=10):
    t5a, t5b = set(ra_[ra_ <= k5].index), set(rb_[rb_ <= k5].index)
    t10a, t10b = set(ra_[ra_ <= k10].index), set(rb_[rb_ <= k10].index)
    return {"spearman": round(float(spearmanr(ra_, rb_)[0]), 4),
            "kendall": round(float(kendalltau(ra_, rb_)[0]), 4),
            "jaccard_top5": round(len(t5a & t5b) / len(t5a | t5b), 3),
            "jaccard_top10": round(len(t10a & t10b) / len(t10a | t10b), 3),
            "entries_top10": ",".join(map(str, sorted(t10b - t10a))),
            "exits_top10": ",".join(map(str, sorted(t10a - t10b))),
            "max_shift": int((ra_ - rb_).abs().max()),
            "n_changed": int((ra_ != rb_).sum()),
            "mean_shift": round(float((ra_ - rb_).abs().mean()), 3)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()
    b = pd.read_csv(M2 / "base_mcdm_v2.csv", index_col=0)
    ncr, vul = b["NoCollectionRate"], b["Vulnerability"]
    den = b["HH_occupied"]

    # ---------------------------------------- part 2: comparison N0-N5
    ranks = {}
    scores = {}
    for name, fn in NORMS.items():
        s = score(b, fn)
        scores[name], ranks[name] = s, rk(s)
    rows = []
    for name in NORMS:
        d = cmp_ranks(ranks["N0_sample_minmax"], ranks[name])
        rows.append({"normalization": name, **d,
                     "spread_ncr": round(float(NORMS[name](ncr).std()), 4),
                     "spread_vul": round(float(NORMS[name](vul).std()), 4)})
    pd.DataFrame(rows).to_csv(OUT / "normalization_comparison.csv",
                              index=False, encoding="utf-8-sig")

    # ---------------------------------------- part 3: full leave-one-out
    loo_rows = []
    extremes = {"Rocinha": 27, "SantaCruz": 19,
                "min_ncr": int(ncr.idxmin()), "max_ncr": int(ncr.idxmax()),
                "min_vul": int(vul.idxmin()), "max_vul": int(vul.idxmax())}
    for name, fn in NORMS.items():
        base_s = scores[name]
        for out_ra in b.index:
            sub = b.drop(index=out_ra)
            r_new = rk(score(sub, fn))
            # re-rank of the original SCORES restricted to the same 31 regions
            # (avoids counting the mechanical shift caused by the removal itself)
            r_ref = rk(base_s.drop(index=out_ra))
            d = cmp_ranks(r_ref, r_new)
            loo_rows.append({"normalization": name, "removed_RA": int(out_ra),
                             **d})
    loo = pd.DataFrame(loo_rows)
    loo.to_csv(OUT / "leave_one_out_results.csv", index=False,
               encoding="utf-8-sig")
    loo_sum = (loo.groupby("normalization")
               .agg(mean_changed=("n_changed", "mean"),
                    max_changed=("n_changed", "max"),
                    mean_spearman=("spearman", "mean"),
                    worst_spearman=("spearman", "min"))
               .round(3))
    worst_ra = loo.loc[loo.groupby("normalization")["n_changed"].idxmax(),
                       ["normalization", "removed_RA", "n_changed"]]

    # -------------------------- part 4: perturbation + bootstrap + suppression
    # exact bounds by region (coupled MILP, IBGE note 06) and feasible ensemble.
    # Guaranteed (conservative) rate: [N_min / HH_max, N_max / HH_min] (contains the exact rate).
    bounds = pd.read_csv(CENSUS / "indicator_bounds_by_ra.csv", index_col=0)
    lo_r = (bounds.loc[b.index, "NoCollection_min"]
            / bounds.loc[b.index, "HH_occupied_max"]).to_numpy()
    hi_r = (bounds.loc[b.index, "NoCollection_max"]
            / bounds.loc[b.index, "HH_occupied_min"]).to_numpy()
    npz = np.load(CENSUS / "feasible_allocations_ra_samples.npz")
    jj = [list(npz["ras"]).index(r) for r in b.index]
    rate_s = npz["NoCollection"][:, jj] / npz["HH_occupied"][:, jj]
    rng = np.random.default_rng(SEED_P)
    n_p = rate_s.shape[0]
    vul_s = (vul.to_numpy() + rng.uniform(-0.005, 0.005, (n_p, 32))).clip(0, 1)
    anc = {"ncr": (ncr.quantile(Q_LO), ncr.quantile(Q_HI)),
           "vul": (vul.quantile(Q_LO), vul.quantile(Q_HI))}

    def n3_fixed(x, key):
        lo, hi = anc[key]
        return np.clip((x - lo) / (hi - lo), 0, 1)

    stab = {}
    for name in ("N0_sample_minmax", "N2_percentile", "N3_robust_minmax"):
        fn = NORMS[name]
        top5c = np.zeros(32); top10c = np.zeros(32)
        rmin = np.full(32, 99); rmax = np.zeros(32)
        for k in range(n_p):
            if name == "N3_robust_minmax":     # fixed anchors (reference)
                s = pd.Series(0.5 * n3_fixed(rate_s[k], "ncr")
                              + 0.5 * n3_fixed(vul_s[k], "vul"), index=b.index)
            else:
                s = (0.5 * fn(pd.Series(rate_s[k], index=b.index))
                     + 0.5 * fn(pd.Series(vul_s[k], index=b.index)))
            r = rk(s).to_numpy()
            top5c += r <= 5; top10c += r <= 10
            rmin = np.minimum(rmin, r); rmax = np.maximum(rmax, r)
        stab[name] = pd.DataFrame({
            "RA": b.index, "RA_Name": b["RA_Name"],
            "normalization": name,
            "sample_top5_frequency": (top5c / n_p).round(4),
            "sample_top10_frequency": (top10c / n_p).round(4),
            "rank_min": rmin.astype(int), "rank_max": rmax.astype(int)})
    # GUARANTEED intervals (N3, fixed anchors): analytical extremes of the rates
    # and of the vulnerability; they contain every attainable rank in the set
    t_max = 0.5 * n3_fixed(hi_r, "ncr") + 0.5 * n3_fixed(
        (vul.to_numpy() + 0.005).clip(0, 1), "vul")
    t_min = 0.5 * n3_fixed(lo_r, "ncr") + 0.5 * n3_fixed(
        (vul.to_numpy() - 0.005).clip(0, 1), "vul")
    g_min = np.array([1 + int(np.delete(t_min > t_max[i], i).sum())
                      for i in range(32)])
    g_max = np.array([1 + int(np.delete(t_max > t_min[i], i).sum())
                      for i in range(32)])
    s3 = stab["N3_robust_minmax"]
    assert (g_min <= s3["rank_min"].to_numpy()).all()
    assert (g_max >= s3["rank_max"].to_numpy()).all()
    stab["N3_robust_minmax"] = s3.assign(rank_min_guaranteed=g_min,
                                         rank_max_guaranteed=g_max)
    # bootstrap (normalisation parameters resampled; n = 32, limited)
    rngb = np.random.default_rng(SEED_B)
    bshift = []
    base_r3 = ranks["N3_robust_minmax"]
    for _ in range(1000):
        samp = b.sample(32, replace=True, random_state=rngb.integers(1 << 31))
        lo1, hi1 = samp["NoCollectionRate"].quantile([Q_LO, Q_HI])
        lo2, hi2 = samp["Vulnerability"].quantile([Q_LO, Q_HI])
        s = 0.5 * n3(ncr, lo1, hi1) + 0.5 * n3(vul, lo2, hi2)
        bshift.append(int((rk(s) - base_r3).abs().max()))
    pert = pd.concat(stab.values())
    pert["bootstrap_max_shift_p95_N3"] = int(np.percentile(bshift, 95))
    pert.to_csv(OUT / "perturbation_results.csv", index=False,
                encoding="utf-8-sig")

    # ------------------------------- part 5: objective weights on S3 (N3)
    nn = pd.DataFrame({"NoCollectionRate": n3(ncr), "Vulnerability": n3(vul)})
    r_pearson = float(nn.corr().iloc[0, 1])
    sd = nn.std()
    w_critic = (sd * (1 - r_pearson))
    w_critic = (w_critic / w_critic.sum()).round(6)      # with 2 criteria: proportional to sigma
    p = nn / nn.sum()
    ent = (-(p * np.log(p.replace(0, np.nan))).sum() / np.log(len(nn))).fillna(1)
    div = 1 - ent
    w_ent = (div / div.sum()).round(6) if div.sum() > 0 else pd.Series(
        [0.5, 0.5], index=nn.columns)
    w_hyb = np.sqrt(w_critic * w_ent)
    w_hyb = (w_hyb / w_hyb.sum()).round(6)
    methods = {"Equal": pd.Series([0.5, 0.5], index=nn.columns),
               "CRITIC": w_critic, "Entropy": w_ent, "Hybrid": w_hyb}
    wrows, rrows = [], []
    r_eq = rk(0.5 * nn.iloc[:, 0] + 0.5 * nn.iloc[:, 1])
    for m, w in methods.items():
        s = w.iloc[0] * nn.iloc[:, 0] + w.iloc[1] * nn.iloc[:, 1]
        r = rk(s)
        d = cmp_ranks(r_eq, r)
        wrows.append({"method": m, "w_NoCollectionRate": float(w.iloc[0]),
                      "w_Vulnerability": float(w.iloc[1]),
                      "pearson_criterios": round(r_pearson, 4),   # Pearson between the criteria
                      "sd_ncr": round(float(sd.iloc[0]), 4),
                      "sd_vul": round(float(sd.iloc[1]), 4), **d})
        for ra in b.index:
            rrows.append({"method": m, "RA": int(ra), "rank": int(r[ra])})
    pd.DataFrame(wrows).to_csv(OUT / "objective_weights.csv", index=False,
                               encoding="utf-8-sig")
    pd.DataFrame(rrows).to_csv(OUT / "rankings_by_weight_method.csv",
                               index=False, encoding="utf-8-sig")
    # SMAA/Dirichlet(2)
    rngd = np.random.default_rng(SEED_D)
    Wd = rngd.dirichlet([1, 1], size=10000)
    Sd = Wd[:, [0]] * nn.iloc[:, 0].to_numpy() + Wd[:, [1]] * nn.iloc[:, 1].to_numpy()
    rd = (-Sd).argsort(axis=1).argsort(axis=1) + 1

    # --------------------------------------- part 6: PROMETHEE II on S3
    diffs = []
    x = nn.to_numpy()
    prom_rows = []
    pair_d = np.abs(x[:, None, :] - x[None, :, :])
    pos = pair_d[pair_d > 0]
    q_p, p_p = float(np.percentile(pos, 25)), float(np.percentile(pos, 75))
    mad_q = 0.5 * float((nn - nn.median()).abs().median().mean() * 1.4826)
    mad_p = 4 * mad_q
    sup_q = float(np.median((hi_r - lo_r) / 2 / (ncr.quantile(Q_HI)
                                                 - ncr.quantile(Q_LO))))
    threshold_sets = {"pairdiff_p25_p75": (q_p, p_p),
                      "mad_based": (mad_q, mad_p),
                      "suppression_based": (sup_q, max(4 * sup_q, sup_q + 1e-6))}
    fns = {"usual": lambda d, q, p: (d > 0).astype(float),
           "linear": lambda d, q, p: np.clip(d / p, 0, 1),
           "vshape_indiff": lambda d, q, p: np.clip((d - q) / (p - q), 0, 1),
           "vshape_pure": lambda d, q, p: np.clip(d / p, 0, 1)}
    prom_ranks = {}
    for tname, (q, p_) in threshold_sets.items():
        for fname, f in fns.items():
            pi = np.zeros((32, 32))
            for j in range(2):
                dmat = x[:, None, j] - x[None, :, j]
                pi += 0.5 * f(np.where(dmat > 0, dmat, 0), q, p_)
            phi_pos = pi.sum(axis=1) / 31
            phi_neg = pi.sum(axis=0) / 31
            phi = phi_pos - phi_neg
            r = pd.Series(phi, index=b.index).rank(ascending=False,
                                                   method="min").astype(int)
            prom_ranks[(tname, fname)] = r
            d = cmp_ranks(ranks["N3_robust_minmax"], r)
            for ra in b.index:
                prom_rows.append({"threshold_set": tname, "function": fname,
                                  "q": round(q, 5), "p": round(p_, 5),
                                  "RA": int(ra),
                                  "phi_pos": round(float(phi_pos[list(b.index).index(ra)]), 4),
                                  "phi_neg": round(float(phi_neg[list(b.index).index(ra)]), 4),
                                  "phi_net": round(float(phi[list(b.index).index(ra)]), 4),
                                  "rank": int(r[ra]),
                                  "spearman_vs_TCUS": d["spearman"]})
    pd.DataFrame(prom_rows).to_csv(OUT / "promethee_results.csv", index=False,
                                   encoding="utf-8-sig")
    prom_spear = sorted({r["spearman_vs_TCUS"] for r in prom_rows})

    # ------------------- part 7: dominance under suppression (fixed N3; superseded procedure)
    lo_anc = {"ncr": ncr.quantile(Q_LO), "vul": vul.quantile(Q_LO)}
    hi_anc = {"ncr": ncr.quantile(Q_HI), "vul": vul.quantile(Q_HI)}

    def tcus_from_rate(rate_arr):
        z = np.clip((rate_arr - lo_anc["ncr"]) / (hi_anc["ncr"] - lo_anc["ncr"]),
                    0, 1)
        vz = np.clip((vul.to_numpy() - lo_anc["vul"])
                     / (hi_anc["vul"] - lo_anc["vul"]), 0, 1)
        return 0.5 * z + 0.5 * vz

    # With fixed anchors and vulnerability, TCUS_i is monotone in the rate of region i.
    # GUARANTEED dominance: TCUS_a(rate_min_a) >= TCUS_b(rate_max_b), with the
    # guaranteed rate bounds (which contain the coupled feasible set).
    # REFUTED dominance: some feasible allocation of the ensemble reverses the
    # order (TCUS_b > TCUS_a). Pair neither guaranteed nor refuted: undetermined.
    s_lo, s_hi = tcus_from_rate(lo_r), tcus_from_rate(hi_r)
    S_ens = np.vstack([tcus_from_rate(rate_s[k]) for k in range(n_p)])
    idx = list(b.index)
    dom = np.zeros((32, 32), dtype=bool)
    refuted = np.zeros((32, 32), dtype=bool)
    for i, j in itertools.permutations(range(32), 2):
        dom[i, j] = (s_lo[i] - s_hi[j] >= -1e-9) and (s_hi[i] - s_lo[j] > 1e-9)
        refuted[i, j] = bool((S_ens[:, j] > S_ens[:, i] + 1e-12).any())
    assert not (dom & refuted).any(), "guaranteed dominance refuted by a sample"

    # MILP check (coupled suppression model) for the pairs that the bounds and the
    # ensemble do not decide. For every feasible x,
    # rate_b <= N_b(x)/HH_b_min and rate_a >= N_a(x)/HH_a_max; maximising the
    # difference (linear in x) bounds z_b - z_a from above. If the bound does not
    # reach delta = vz_a - vz_b, b never exceeds a; if the optimum x* reverses
    # the order with the exact rates, the reversal is feasible.
    mdl = np.load(CENSUS / "suppression_model.npz")
    m_noc = np.isin(mdl["cats"][mdl["kcat"]], ["Burned", "Buried", "Dumped", "Other"])
    cons_m = [LinearConstraint(sp.csr_matrix(
                  (np.ones(len(mdl["L"])), (mdl["kcat"], np.arange(len(mdl["L"]))))),
                  mdl["R"], mdl["R"]),
              LinearConstraint(sp.csr_matrix(
                  (np.ones(len(mdl["L"])), (mdl["rowi"], np.arange(len(mdl["L"]))))),
                  -np.inf, mdl["rres"])]
    w_n = anc["ncr"][1] - anc["ncr"][0]
    Np = bounds.loc[b.index, "NoCollection_published"].to_numpy()
    Hp = bounds.loc[b.index, "HH_occupied_published"].to_numpy()
    Hmin = bounds.loc[b.index, "HH_occupied_min"].to_numpy()
    Hmax = bounds.loc[b.index, "HH_occupied_max"].to_numpy()

    def can_exceed(a, bb, vz_a, vz_b, strict=True):
        """True: some x has TCUS_b > TCUS_a (>= if strict=False);
        False: no such x exists; None: undetermined."""
        delta = vz_a - vz_b
        ma = (mdl["ra"] == idx[a]); mb = (mdl["ra"] == idx[bb])
        c = (mb & m_noc) / Hmin[bb] - (ma & m_noc) / Hmax[a]
        res = milp(-c, constraints=cons_m, integrality=np.ones(len(c)),
                   bounds=Bounds(mdl["L"], mdl["U"]))
        assert res.status == 0, res.message
        x_ = np.round(res.x)
        M = Np[bb] / Hmin[bb] - Np[a] / Hmax[a] + c @ x_
        ub = min(n3_fixed(hi_r[bb], "ncr") - n3_fixed(lo_r[a], "ncr"),
                 max(0.0, M) / w_n)
        if (ub < delta - 1e-12) or (strict and ub <= delta + 1e-12):
            return False
        r_b = (Np[bb] + (mb & m_noc) @ x_) / (Hp[bb] + mb @ x_)
        r_a = (Np[a] + (ma & m_noc) @ x_) / (Hp[a] + ma @ x_)
        gap = n3_fixed(r_b, "ncr") - n3_fixed(r_a, "ncr") - delta
        if gap > 1e-12 or (not strict and gap >= -1e-12):
            return True
        return None

    vz0 = n3_fixed(vul.to_numpy(), "vul")
    certified = []
    tie = np.zeros((32, 32), dtype=bool)
    for i, j in itertools.permutations(range(32), 2):
        if dom[i, j] or refuted[i, j]:
            continue
        ex = can_exceed(i, j, vz0[i], vz0[j])
        if ex is False and (S_ens[:, i] > S_ens[:, j] + 1e-12).any():
            dom[i, j] = True
            certified.append((int(idx[i]), int(idx[j]), "dominance_certified"))
        elif ex is False and can_exceed(j, i, vz0[j], vz0[i]) is False:
            tie[i, j] = True             # TCUS_i = TCUS_j for every x
            certified.append((int(idx[i]), int(idx[j]), "tie_certified"))
        elif ex is True:
            refuted[i, j] = True
            certified.append((int(idx[i]), int(idx[j]), "inversion_found"))
    undet = (~dom) & (~refuted) & (~tie)
    np.fill_diagonal(undet, False)

    # refinement of the non-exact rank intervals (vulnerability
    # at the extremes +-0.005, as in the guaranteed intervals)
    S_pert = 0.5 * n3_fixed(rate_s, "ncr") + 0.5 * n3_fixed(vul_s, "vul")
    vz_hi = n3_fixed((vul.to_numpy() + 0.005).clip(0, 1), "vul")
    vz_lo = n3_fixed((vul.to_numpy() - 0.005).clip(0, 1), "vul")
    s3 = stab["N3_robust_minmax"]
    g_min = s3["rank_min_guaranteed"].to_numpy().copy()
    g_max = s3["rank_max_guaranteed"].to_numpy().copy()
    # the extreme is ATTAINED when only one region j, besides those that always
    # exceed i, can exceed i and that swap is feasible: the other
    # comparisons are fixed over the whole set
    ex_min = (g_min == s3["rank_min"].to_numpy())
    ex_max = (g_max == s3["rank_max"].to_numpy())
    for i in range(32):
        if ex_min[i] and ex_max[i]:
            continue
        above = 0; maybe_above = 0      # j that can exceed i
        always = 0                      # j that exceed i for every x
        for j in range(32):
            if j == i:
                continue
            seen_above = bool((S_pert[:, j] > S_pert[:, i] + 1e-12).any())
            if seen_above or t_max[j] > t_min[i]:
                ex = True if seen_above else can_exceed(i, j, vz_lo[i], vz_hi[j])
                above += ex is True; maybe_above += ex is None
            if t_min[j] > t_max[i]:
                always += 1
            elif not (S_pert[:, i] >= S_pert[:, j] - 1e-12).any():
                if can_exceed(j, i, vz_lo[j], vz_hi[i], strict=False) is False:
                    always += 1
        g_max[i] = 1 + above + maybe_above
        g_min[i] = 1 + always
        extra = above - always          # exceed i only in part of the set
        ex_max[i] = ex_max[i] or (maybe_above == 0 and extra <= 1)
        ex_min[i] = ex_min[i] or (maybe_above == 0 and extra <= 1)
    assert (g_min <= s3["rank_min"].to_numpy()).all()
    assert (g_max >= s3["rank_max"].to_numpy()).all()
    stab["N3_robust_minmax"] = s3.assign(rank_min_guaranteed=g_min,
                                         rank_max_guaranteed=g_max,
                                         interval_exact=ex_min & ex_max)
    ed_rows = []
    for i, ra in enumerate(idx):
        ed_rows.append({"RA": int(ra), "RA_Name": b["RA_Name"].iloc[i],
                        "n_dominates_exact": int(dom[i].sum()),
                        "n_dominated_by_exact": int(dom[:, i].sum()),
                        "non_dominated_exact": bool(dom[:, i].sum() == 0),
                        "incomparable_pairs": int(((~dom[i]) & (~dom[:, i])).sum() - 1),
                        "n_undetermined_pairs": int(undet[i].sum() + undet[:, i].sum()),
                        "solver_status": ("guaranteed_or_refuted_exact"
                                          if not (undet[i].any() or undet[:, i].any())
                                          else "has_undetermined_pairs"),
                        "tolerance": 1e-9})
    ed = pd.DataFrame(ed_rows)
    ed.to_csv(OUT / "exact_robust_dominance.csv", index=False,
              encoding="utf-8-sig")

    # ------------------------------------------- part 8: S3 vs S2 (same N3)
    w_s2 = {"NoCollectionRate": 0.25, "NoCollection": 0.25,
            "Vulnerability": 0.50}
    s2 = sum(v * n3(b[c]) for c, v in w_s2.items())
    r_s2 = rk(s2)
    r_s3 = ranks["N3_robust_minmax"]
    d = cmp_ranks(r_s3, r_s2)
    fav = (r_s3 - r_s2)
    s3s2 = pd.DataFrame({"RA_Name": b["RA_Name"], "rank_S3_N3": r_s3,
                         "rank_S2_N3": r_s2, "shift_S3_minus_S2": fav,
                         "NoCollection": b["NoCollection"]})
    s3s2.to_csv(OUT / "s3_vs_s2.csv", encoding="utf-8-sig")

    # -------------------------- parts 10/11: final TCUS + robust core
    tcus = scores["N3_robust_minmax"]
    fr = pd.DataFrame({"RA_Name": b["RA_Name"],
                       "TCUS": tcus.round(6), "rank": r_s3,
                       "scenario": "FeasibleBalanced (Nota 06; rotulado)",  # IBGE note 06; labelled
                       # GUARANTEED intervals (analytical, contain the set)
                       "rank_min_suppression":
                           stab["N3_robust_minmax"].set_index("RA")
                           .loc[b.index, "rank_min_guaranteed"].to_numpy(),
                       "rank_max_suppression":
                           stab["N3_robust_minmax"].set_index("RA")
                           .loc[b.index, "rank_max_guaranteed"].to_numpy(),
                       # extremes OBSERVED in the feasible ensemble (inner)
                       "rank_min_sampled":
                           stab["N3_robust_minmax"].set_index("RA")
                           .loc[b.index, "rank_min"].to_numpy(),
                       "rank_max_sampled":
                           stab["N3_robust_minmax"].set_index("RA")
                           .loc[b.index, "rank_max"].to_numpy()})
    fr["interval_exact"] = (stab["N3_robust_minmax"].set_index("RA")
                            .loc[b.index, "interval_exact"].to_numpy())
    fr = fr.sort_values("rank")
    fr.to_csv(OUT / "final_ranking.csv", encoding="utf-8-sig")
    core5 = [int(r) for r in fr[fr["rank_max_suppression"] <= 5].index]
    core10 = [int(r) for r in fr[fr["rank_max_suppression"] <= 10].index]
    pd.DataFrame({"robust_core_top5": pd.Series(core5),
                  "robust_core_top10": pd.Series(core10)}).to_csv(
        OUT / "robust_core.csv", index=False, encoding="utf-8-sig")

    lg = pd.read_csv(M2 / "rankings_by_specification.csv", index_col=0)
    d_leg = cmp_ranks(lg["rank_legacy"], r_s3)

    # Portuguese values, in order: "with 2 criteria, CRITIC reduces to the ratio of the
    # standard deviations (common (1-r) factor); Entropy depends only on dispersion -
    # limited discriminating power with n=32"; "guaranteed by exact bounds (MILP) and
    # refuted by feasible allocations"; "analytical extremes (exact bounds of N and HH
    # by region, vulnerability +-0.005, fixed N3 anchors)"; "extremes observed in n
    # feasible allocations"; notes: "sample frequencies, not probabilities", "high
    # agreement is NOT empirical validation", "N5 exploratory; FAHP v2 not generated".
    quality = {
        "generated_utc": ts, "score_name": "TCUS v1.0",
        "normalization_recommended": "N3_robust_minmax (Q05-Q95)",
        "top10_TCUS": [int(r) for r in fr.head(10).index],
        "robust_core_top5": core5, "robust_core_top10": core10,
        "loo_summary": loo_sum.to_dict(),
        "loo_worst_ra_by_norm": worst_ra.to_dict("records"),
        "objective_weights_note": "com 2 criterios, CRITIC reduz-se a "
                                  "proporcao dos desvios (fator (1-r) comum); "
                                  "Entropy depende so da dispersao — poder "
                                  "discriminante limitado com n=32",
        "smaa_dirichlet_top1_freq_max": float((rd == 1).mean(axis=0).max()),
        "promethee_spearman_vs_TCUS_range": [min(prom_spear), max(prom_spear)],
        "exact_dominance": {"pairs": int(dom.sum()),
                            "non_dominated": [int(idx[i]) for i in range(32)
                                              if dom[:, i].sum() == 0],
                            "refuted_pairs": int(refuted.sum()),
                            "undetermined_pairs": int(undet.sum()),
                            "milp_certificates": certified,
                            "method": "garantida por limites exatos (MILP) e "
                                      "refutada por alocacoes factiveis"},
        "rank_intervals": {
            "guaranteed": "extremos analiticos (limites exatos de N e HH por "
                          "RA, vulnerabilidade +-0,005, ancoras N3 fixas)",
            "sampled": f"extremos observados em {n_p} alocacoes factiveis",
            "n_exact": int(fr["interval_exact"].sum())},
        "s3_vs_s2": d, "legacy_vs_TCUS": d_leg,
        "bootstrap_max_shift_p95": int(np.percentile(bshift, 95)),
        "notes": ["frequencias amostrais, nao probabilidades",
                  "alta concordancia NAO e validacao empirica",
                  "N5 exploratorio; FAHP v2 nao gerado"],
    }
    (OUT / "quality_report.json").write_text(
        json.dumps(quality, indent=2, ensure_ascii=False), encoding="utf-8")
    print("TCUS top10:", quality["top10_TCUS"])
    print("core5:", core5, "| core10:", core10)
    print("legacy vs TCUS:", d_leg["spearman"], "| S3xS2:", d["spearman"])
    print("dominance (superseded procedure): pairs =", int(dom.sum()),
          "| non-dominated =", quality["exact_dominance"]["non_dominated"])
    print("LOO summary:\n", loo_sum)
    print("PROMETHEE spearman range:", quality["promethee_spearman_vs_TCUS_range"])
    print("objective weights:", {m: [round(float(w.iloc[0]), 3),
                                   round(float(w.iloc[1]), 3)]
                               for m, w in methods.items()})


if __name__ == "__main__":
    main()
