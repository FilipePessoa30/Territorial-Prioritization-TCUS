"""Rebuild the MCDM base and rankings on the corrected census base (mcdm_v2).

Does not modify the legacy baseline (v1). Writes data/mcdm_v2/, including
base_mcdm_v2.csv, the input of the certification experiments. Text values written to the
outputs keep their original Portuguese wording so that the files stay byte-identical
to the frozen snapshot; their English meaning is given in comments.
Usage: python tools/mcdm_v2.py
"""
import itertools
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, spearmanr

BASE = Path(__file__).resolve().parents[1]
CENSUS = BASE / "data" / "census_v2"
OUT = BASE / "data" / "mcdm_v2"

SPECS = {
    "S0": {"NoCollectionRate": 0.25, "Vulnerability": 0.25,
           "Population": 0.25, "NoCollection": 0.25},
    "S1": {"NoCollectionRate": 1 / 3, "Vulnerability": 1 / 3,
           "NoCollection": 1 / 3},
    "S2": {"NoCollectionRate": 0.25, "NoCollection": 0.25,
           "Vulnerability": 0.50},
    "S3": {"NoCollectionRate": 0.50, "Vulnerability": 0.50},
}
SWAP = {"NoCollection": "ExplicitInadequate",
        "NoCollectionRate": "ExplicitInadequateRate"}
N_S, SEED_W, SEED_J = 10_000, 43, 44


def minmax(s: pd.Series) -> pd.Series:
    lo, hi = s.min(), s.max()
    return (s - lo) / (hi - lo) if hi > lo else s * 0.0


def rank_desc(s: pd.Series) -> pd.Series:
    return s.rank(ascending=False, method="min").astype(int)


def saw(df, weights, norm_fn=minmax):
    return sum(w * norm_fn(df[c]) for c, w in weights.items())


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()

    ana = pd.read_csv(CENSUS / "census_v2_analytical_by_ra.csv").set_index("RA")
    ips = pd.read_csv(BASE / "data" / "datario" / "IPS_RA_2024.csv", sep=";")
    ips = ips.set_index("codra")["ips_2024"]
    bounds = pd.read_csv(CENSUS / "indicator_bounds_by_ra.csv", index_col=0)
    bas = pd.read_csv(BASE / "data" / "ibge_2022"
                      / "sectors_rio_basico.csv", dtype=str)
    cw = pd.read_csv(CENSUS / "sector_to_ra_crosswalk.csv",
                     dtype={"sector_code": str})
    legacy = pd.read_csv(BASE / "data" / "legacy" / "base_priority_index.csv")

    # ------------------------------------------------ part 1: MCDM base v2
    area = (bas.assign(a=pd.to_numeric(bas["AREA_KM2"].str.replace(",", "."),
                                       errors="coerce"))
            .merge(cw[["sector_code", "ra_code"]], left_on="CD_SETOR",
                   right_on="sector_code").groupby("ra_code")["a"].sum())
    # reference scenario = FeasibleBalanced (the same as the legacy MILP demand);
    # the published table (X = 0) lies outside the identified set and is kept
    # only as a diagnostic column
    bal = pd.read_csv(CENSUS / "feasible_balanced.csv", index_col=0)
    b = pd.DataFrame(index=ana.index)
    b["RA_Name"] = ana["RA_Name"]
    b["Population"] = ana["Pop"]                       # v0001 (observed)
    for c in ("Direct", "Container", "Burned", "Buried", "Dumped", "Other",
              "HH_occupied", "NoCollection", "ExplicitInadequate"):
        b[c] = bal.loc[ana.index, c]
        b[f"{c}_published"] = ana[c]
    b["NoCollectionRate"] = b["NoCollection"] / b["HH_occupied"]
    b["ExplicitInadequateRate"] = b["ExplicitInadequate"] / b["HH_occupied"]
    b["IPS"] = ips.reindex(b.index)
    b["Vulnerability"] = 1 - b["IPS"] / 100
    b["Area_km2_sectors"] = area.reindex(b.index).round(4)
    b["n_suppressed_cells"] = ana[[c for c in ana.columns
                                   if c.startswith("supp_")]].sum(axis=1)
    for ind in ("NoCollection", "ExplicitInadequate", "HH_occupied"):
        b[f"{ind}_min"] = bounds.loc[b.index, f"{ind}_min"]
        b[f"{ind}_max"] = bounds.loc[b.index, f"{ind}_max"]
    # "Nota 06" = IBGE methodological note 06; "indicadores" = indicators;
    # "conservador" = conservative
    b["scenario_origin"] = "FeasibleBalanced (Nota 06)"
    b["provenance_class"] = ("observed(v0001,IPS)/derived(indicadores,"
                             "Vulnerability,area)/bounds:derived-conservador")
    assert len(b) == 32 and 21 not in b.index and b["IPS"].notna().all()
    b.to_csv(OUT / "base_mcdm_v2.csv", encoding="utf-8-sig")

    # -------------------------------- part 3: rankings S0-S3 (+ E variants)
    all_specs = {}
    for name, w in SPECS.items():
        all_specs[name] = w
        all_specs[name + "E"] = {SWAP.get(c, c): v for c, v in w.items()}
    rk = pd.DataFrame(index=b.index)
    rk["RA_Name"] = b["RA_Name"]
    scores = {}
    for name, w in all_specs.items():
        s = saw(b, w)
        scores[name] = s
        rk[f"score_{name}"] = s.round(6)
        rk[f"rank_{name}"] = rank_desc(s)
    lg = legacy.set_index("RA")["Rank"].reindex(b.index).astype(int)
    rk["rank_legacy"] = lg
    rk.to_csv(OUT / "rankings_by_specification.csv", encoding="utf-8-sig")

    # ------------------------- part 4: correlations, VIF, contributions
    crit_all = ["NoCollectionRate", "NoCollection", "ExplicitInadequate",
                "ExplicitInadequateRate", "Population", "HH_occupied",
                "Vulnerability"]
    rows = []
    for a_, b_ in itertools.combinations(crit_all, 2):
        rows.append({
            "x": a_, "y": b_,
            "pearson": round(float(np.corrcoef(b[a_], b[b_])[0, 1]), 4),
            "spearman": round(float(spearmanr(b[a_], b[b_])[0]), 4),
            "kendall": round(float(kendalltau(b[a_], b[b_])[0]), 4)})
    pd.DataFrame(rows).to_csv(OUT / "criteria_correlations.csv", index=False,
                              encoding="utf-8-sig")

    contrib_rows, vif_rows = [], []
    for name, w in all_specs.items():
        cols = list(w)
        nm = pd.DataFrame({c: minmax(b[c]) for c in cols})
        stot = scores[name]
        for c in cols:
            share = (w[c] * nm[c] / stot.replace(0, np.nan)).mean()
            contrib_rows.append({"spec": name, "criterion": c, "weight": w[c],
                                 "mean_share": round(float(share), 4)})
        if len(cols) >= 2:
            X = nm.to_numpy()
            for j, c in enumerate(cols):
                others = np.delete(X, j, axis=1)
                A = np.column_stack([others, np.ones(len(X))])
                coef, *_ = np.linalg.lstsq(A, X[:, j], rcond=None)
                pred = A @ coef
                ssr = ((X[:, j] - pred) ** 2).sum()
                sst = ((X[:, j] - X[:, j].mean()) ** 2).sum()
                r2 = 1 - ssr / sst if sst > 0 else 0
                vif_rows.append({"spec": name, "criterion": c,
                                 "VIF": round(float(1 / max(1e-9, 1 - r2)), 2)})
        # dominance by territorial size
        contrib_rows.append({
            "spec": name, "criterion": "_corr_score_vs_Population",
            "weight": np.nan,
            "mean_share": round(float(spearmanr(stot, b["Population"])[0]), 4)})
    pd.DataFrame(contrib_rows).to_csv(OUT / "criteria_contributions.csv",
                                      index=False, encoding="utf-8-sig")
    pd.DataFrame(vif_rows).to_csv(OUT / "criteria_vif.csv", index=False,
                                  encoding="utf-8-sig")

    # sensitivity to Rocinha (leave-one-out in the normalisation)
    loo = {}
    for name in ("S2", "S3"):
        w = all_specs[name]
        sub = b.drop(index=27)
        s_loo = saw(sub, w)
        r_full = rank_desc(scores[name]).drop(index=27)
        r_loo = rank_desc(s_loo)
        loo[name] = int((r_full != r_loo).sum())

    # --------------------------------- part 5: normalisation (sensitivity)
    def vector_n(s): return s / np.sqrt((s ** 2).sum())
    def rank_n(s): return (s.rank() - 1) / (len(s) - 1)
    def z_sig(s):
        z = (s - s.mean()) / s.std()
        return 1 / (1 + np.exp(-z))
    def log_mm(s): return minmax(np.log1p(s))

    norm_rows = []
    for name in ("S0", "S1", "S2", "S3"):
        w = all_specs[name]
        base_rank = rank_desc(scores[name])
        # "rank_percentil" = percentile rank; "zscore_sigmoide" = z-score + sigmoid
        for meth, fn in [("vector", vector_n), ("rank_percentil", rank_n),
                         ("zscore_sigmoide", z_sig)]:
            r = rank_desc(saw(b, w, fn))
            norm_rows.append({
                "spec": name, "normalization": meth,
                "spearman_vs_minmax": round(float(spearmanr(base_rank, r)[0]), 4),
                "max_rank_shift": int((base_rank - r).abs().max())})
        # log1p only on the magnitude criteria
        def mixed(s, col=[None]):
            return s  # placeholder
        sc = sum(v * (log_mm(b[c]) if c in ("Population", "NoCollection",
                                            "ExplicitInadequate")
                      else minmax(b[c])) for c, v in w.items())
        r = rank_desc(sc)
        norm_rows.append({"spec": name, "normalization": "log1p_magnitudes",
                          "spearman_vs_minmax":
                              round(float(spearmanr(base_rank, r)[0]), 4),
                          "max_rank_shift": int((base_rank - r).abs().max())})
    nd = pd.DataFrame(norm_rows)

    # ---------------- parts 5b/7A/7B/7C: uncertainty (fixed anchors, approx. denominator)
    npz = np.load(CENSUS / "feasible_allocations_ra_samples.npz")
    ras_all = list(npz["ras"])
    idx = [ras_all.index(r) for r in b.index]
    noc_s = npz["NoCollection"][:, idx].astype(float)          # (10000, 32)
    exp_s = npz["ExplicitInadequate"][:, idx].astype(float)
    den = b["HH_occupied"].to_numpy()
    vul = minmax(b["Vulnerability"]).to_numpy()
    pop_n = minmax(b["Population"]).to_numpy()

    anchors = {c: (b[c].min(), b[c].max()) for c in
               ("NoCollection", "NoCollectionRate", "ExplicitInadequate",
                "ExplicitInadequateRate")}

    def norm_fixed(mat, c):
        lo, hi = anchors[c]
        return np.clip((mat - lo) / (hi - lo), 0, None) if hi > lo else mat * 0

    def spec_scores_matrix(name, noc_mat, W=None):
        w = all_specs[name]
        rate = noc_mat / den
        comp = {"NoCollection": norm_fixed(noc_mat, "NoCollection"),
                "NoCollectionRate": norm_fixed(rate, "NoCollectionRate"),
                "ExplicitInadequate": norm_fixed(noc_mat, "ExplicitInadequate"),
                "ExplicitInadequateRate":
                    norm_fixed(rate, "ExplicitInadequateRate"),
                "Vulnerability": np.broadcast_to(vul, noc_mat.shape),
                "Population": np.broadcast_to(pop_n, noc_mat.shape)}
        if W is None:
            return sum(v * comp[c] for c, v in w.items())
        cols = list(w)
        return sum(W[:, [j]] * comp[cols[j]] for j in range(len(cols)))

    def ensemble_stats(S):
        rks = (-S).argsort(axis=1).argsort(axis=1) + 1
        return pd.DataFrame({
            "RA": b.index, "RA_Name": b["RA_Name"].to_numpy(),
            "rank_min": rks.min(axis=0), "rank_max": rks.max(axis=0),
            "rank_median": np.median(rks, axis=0).astype(int),
            "rank_range": rks.max(axis=0) - rks.min(axis=0),
            "sample_top5_frequency": (rks <= 5).mean(axis=0).round(4),
            "sample_top10_frequency": (rks <= 10).mean(axis=0).round(4),
        }), rks

    def robust_core(rks, k=10):
        return [int(r) for r, always in
                zip(b.index, (rks <= k).all(axis=0)) if always]

    results = {}
    for name in ("S0", "S1", "S2", "S3"):
        w = all_specs[name]
        cols = list(w)
        # A: suppression-only
        mat = exp_s if name.endswith("E") else noc_s
        Sa = spec_scores_matrix(name, noc_s)
        dfa, rka = ensemble_stats(Sa)
        dfa.insert(0, "analysis", "suppression_only")
        dfa.insert(0, "spec", name)
        # B: weights-only (Dirichlet, published data)
        rngw = np.random.default_rng(SEED_W)
        W = rngw.dirichlet(np.ones(len(cols)), size=N_S)
        pub = np.broadcast_to(b["NoCollection"].to_numpy(), (N_S, 32))
        Sb = spec_scores_matrix(name, pub, W)
        dfb, rkb = ensemble_stats(Sb)
        dfb.insert(0, "analysis", "weights_only")
        dfb.insert(0, "spec", name)
        # C: joint
        rngj = np.random.default_rng(SEED_J)
        Wj = rngj.dirichlet(np.ones(len(cols)), size=N_S)
        Sc = spec_scores_matrix(name, noc_s, Wj)
        dfc, rkc = ensemble_stats(Sc)
        dfc.insert(0, "analysis", "joint")
        dfc.insert(0, "spec", name)
        results[name] = {"A": (dfa, rka), "B": (dfb, rkb), "C": (dfc, rkc)}

    pd.concat([results[n]["A"][0] for n in results]).to_csv(
        OUT / "suppression_only_analysis.csv", index=False, encoding="utf-8-sig")
    pd.concat([results[n]["B"][0] for n in results]).to_csv(
        OUT / "weights_only_analysis.csv", index=False, encoding="utf-8-sig")
    pd.concat([results[n]["C"][0] for n in results]).to_csv(
        OUT / "joint_uncertainty_analysis.csv", index=False, encoding="utf-8-sig")

    # per-scenario renormalisation vs fixed anchors (S2/S3, suppression-only)
    for name in ("S2", "S3"):
        w = all_specs[name]
        rate = noc_s / den
        lo = rate.min(axis=1, keepdims=True)
        hi = rate.max(axis=1, keepdims=True)
        rate_rn = (rate - lo) / (hi - lo)
        nc_lo = noc_s.min(axis=1, keepdims=True)
        nc_hi = noc_s.max(axis=1, keepdims=True)
        noc_rn = (noc_s - nc_lo) / (nc_hi - nc_lo)
        comp = {"NoCollectionRate": rate_rn, "NoCollection": noc_rn,
                "Vulnerability": np.broadcast_to(vul, rate.shape)}
        S_rn = sum(v * comp[c] for c, v in w.items())
        _, rk_rn = ensemble_stats(S_rn)
        _, rk_fx = results[name]["A"]
        diff = np.abs(rk_rn - results[name]["A"][1]).max()
        nd = pd.concat([nd, pd.DataFrame([{
            "spec": name, "normalization": "renorm_por_cenario_vs_ancoras_fixas",  # per-scenario renormalisation vs fixed anchors
            "spearman_vs_minmax": np.nan, "max_rank_shift": int(diff)}])],
            ignore_index=True)
    nd.to_csv(OUT / "normalization_sensitivity.csv", index=False,
              encoding="utf-8-sig")

    # -------------------- part 8: dominance observed in the ensemble (S2, S3)
    dom_rows = []
    for name in ("S2", "S3"):
        S = spec_scores_matrix(name, noc_s)          # suppression-only, fixed weights
        n = S.shape[1]
        geq = np.ones((n, n), dtype=bool)
        gt = np.zeros((n, n), dtype=bool)
        for i in range(n):
            di = S[:, [i]] - S
            geq[i] = (di >= -1e-12).all(axis=0)
            gt[i] = (di > 1e-12).any(axis=0)
        dom = geq & gt
        np.fill_diagonal(dom, False)
        rksA = results[name]["A"][1]
        core = robust_core(rksA)
        for i, ra in enumerate(b.index):
            dom_rows.append({
                "spec": name, "RA": int(ra), "RA_Name": b["RA_Name"].iloc[i],
                "n_dominates": int(dom[i].sum()),
                "n_dominated_by": int(dom[:, i].sum()),
                "non_dominated": bool(dom[:, i].sum() == 0),
                "in_robust_core_top10": int(ra) in core,
                "incomparable_pairs": int(((~dom[i]) & (~dom[:, i])).sum() - 1),
            })
        results[name]["core"] = core
        results[name]["n_dom_pairs"] = int(dom.sum())
    pd.DataFrame(dom_rows).to_csv(OUT / "robust_dominance.csv", index=False,
                                  encoding="utf-8-sig")

    # ------------------------------- part 9: legacy vs corrected comparison
    comp_rows = []
    seq = [("legacy", lg)] + [(n, rk[f"rank_{n}"]) for n in
                              ("S0", "S1", "S2", "S3")]
    for (na, ra_), (nb_, rb_) in itertools.combinations(seq, 2):
        t5a = set(ra_[ra_ <= 5].index)
        t5b = set(rb_[rb_ <= 5].index)
        t10a = set(ra_[ra_ <= 10].index)
        t10b = set(rb_[rb_ <= 10].index)
        comp_rows.append({
            "a": na, "b": nb_,
            "spearman": round(float(spearmanr(ra_, rb_)[0]), 4),
            "kendall": round(float(kendalltau(ra_, rb_)[0]), 4),
            "jaccard_top5": round(len(t5a & t5b) / len(t5a | t5b), 3),
            "jaccard_top10": round(len(t10a & t10b) / len(t10a | t10b), 3),
            "max_shift": int((ra_ - rb_).abs().max()),
            "entries_top10": ",".join(str(x) for x in sorted(t10b - t10a)),
            "exits_top10": ",".join(str(x) for x in sorted(t10a - t10b)),
        })
    pd.DataFrame(comp_rows).to_csv(OUT / "legacy_vs_v2.csv", index=False,
                                   encoding="utf-8-sig")

    # methodological decision matrix (part 10): quantitative values
    md = []
    for name in ("S0", "S1", "S2", "S3"):
        vifmax = max((r["VIF"] for r in vif_rows if r["spec"] == name),
                     default=np.nan)
        dfa = results[name]["A"][0]
        dfb = results[name]["B"][0]
        md.append({
            "spec": name, "n_criteria": len(all_specs[name]),
            "max_VIF": vifmax,
            "corr_score_vs_population": [r["mean_share"] for r in contrib_rows
                                         if r["spec"] == name and
                                         r["criterion"] ==
                                         "_corr_score_vs_Population"][0],
            "suppression_mean_rank_range": round(float(
                dfa["rank_range"].mean()), 2),
            "weights_mean_rank_range": round(float(dfb["rank_range"].mean()), 2),
            "robust_core_top10_size": len(results[name].get("core", []))
            if name in ("S2", "S3") else np.nan,
            "loo_rocinha_rank_changes": loo.get(name, np.nan),
            # S0 "yes (rate+count+population)", S1 "partial (rate+count)",
            # S2 "explicit/hierarchical", S3 "no"
            "double_counting": {"S0": "sim (taxa+quantidade+populacao)",
                                "S1": "parcial (taxa+quantidade)",
                                "S2": "explicita/hierarquizada",
                                "S3": "nao"}[name],
            "spearman_vs_legacy": [r["spearman"] for r in comp_rows
                                   if r["a"] == "legacy" and r["b"] == name][0],
        })
    pd.DataFrame(md).to_csv(OUT / "methodological_comparison.csv", index=False,
                            encoding="utf-8-sig")

    # ------------------------------------------------------- quality report
    # point_scenario: "labelled; not the true position"; frequency_semantics:
    # "frequencies under the sampling scheme; NOT probabilities over true values";
    # rate_denominator_approximation: "published HH_occupied"; dominance_label:
    # "dominance observed in the ensemble"; fahp_v2: "not generated (no new elicitation)"
    quality = {
        "generated_utc": ts, "n_ras": 32, "seeds":
            {"suppression": 42, "weights_only": SEED_W, "joint": SEED_J},
        "point_scenario": "FeasibleBalanced (Nota 06; rotulado; nao e posicao verdadeira)",
        "frequency_semantics": "frequencias sob o esquema de amostragem; NAO "
                               "probabilidades sobre valores verdadeiros",
        "rate_denominator_approximation": "HH_occupied publicado (<0.3%/RA)",
        "dominance_label": "dominancia observada no ensemble",
        "fahp_v2": "nao gerado (sem nova elicitacao)",
        "top10_by_spec": {n: [int(r) for r in
                              rk.sort_values(f"rank_{n}").head(10).index]
                          for n in ("S0", "S1", "S2", "S3")},
        "robust_core_top10": {n: results[n]["core"] for n in ("S2", "S3")},
        "dominance_pairs": {n: results[n]["n_dom_pairs"] for n in ("S2", "S3")},
        "legacy_top10": [int(r) for r in lg.sort_values().head(10).index],
    }
    (OUT / "quality_report.json").write_text(
        json.dumps(quality, indent=2, ensure_ascii=False), encoding="utf-8")

    print("top10:", {n: quality["top10_by_spec"][n] for n in ("S0", "S3")})
    print("legacy top10:", quality["legacy_top10"])
    print("robust core:", quality["robust_core_top10"])
    print("spearman vs legacy:",
          {r['b']: r['spearman'] for r in comp_rows if r['a'] == 'legacy'})
    print("VIF max:", {r['spec']: r['VIF'] for r in vif_rows
                       if r['VIF'] == max(x['VIF'] for x in vif_rows
                                          if x['spec'] == r['spec'])})
    print("LOO Rocinha rank changes:", loo)
    print("OK ->", OUT)


if __name__ == "__main__":
    main()
