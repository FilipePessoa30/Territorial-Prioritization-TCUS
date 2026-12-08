"""Robustness of TCUS (vulnerability input, weights, normalisation, anchors,
SPI perturbation, joint uncertainty).

Exact certification (the certification machinery) is applied whenever the transform is fixed and
monotone (anchors frozen). Settings whose anchors are recomputed for every allocation
are only evaluated on the 10,000 admissible samples and labelled 'observed'.
Outputs: results/robustness/*.csv
"""
import itertools
import json
import sys
import time
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from tcus.certify import Certifier, MonotoneSpec, ScoreSpec, clip01  # noqa: E402
from tcus.data import load_base, load_ips  # noqa: E402
from tcus.model import load_frozen_model  # noqa: E402

OUT = ROOT / "results" / "robustness"
IBGE_B = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "external"     # neighbourhood aggregates dir
IPS_XLSX = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "external" / "3726.xlsx"  # official IPS workbook
F = Fraction


def q(x, p):
    return float(pd.Series(x).quantile(p))


# ------------------------------------------------------------------ vulnerability
def vulnerability_variants(b, ips):
    regs = list(b.index)
    V = {"V0_SPI2024_full": {r: ips.loc[r, "vul_exact"] for r in regs}}
    notes = {"V0_SPI2024_full": "1 - SPI/100 (official 2024 value)"}
    if IPS_XLSX is not None and IPS_XLSX.exists():
        d = pd.read_excel(IPS_XLSX, sheet_name="Dimensões e Componentes 2024", header=None)
        hdr = [str(x) for x in d.iloc[6].tolist()]
        rows = d.iloc[8:41].copy()
        rows = rows[rows[0].notna()]
        code = {}
        roman = {"I": 1, "V": 5, "X": 10, "L": 50}
        def rom(s):
            t, prev = 0, 0
            for ch in reversed(s):
                v = roman[ch]; t = t - v if v < prev else t + v; prev = max(prev, v)
            return t
        comp = {}
        for _, row in rows.iterrows():
            nm = str(row[0]).strip(); r = rom(nm.split()[0])
            comp[r] = {hdr[k]: float(row[k]) for k in range(len(hdr)) if k >= 3 and hdr[k] != "nan" and hdr[k] != "Nota da dimensão"}
            comp[r]["IPS"] = float(row[1])
        # dimension membership (official structure, 4 components per dimension)
        dims = {"NHB": ["Nutrição e cuidados médicos básicos", "Água e saneamento", "Moradia", "Segurança pessoal"],
                "FBE": ["Acesso ao conhecimento básico", "Acesso à informação", "Saúde e bem-estar", "Qualidade do meio ambiente"],
                "OPP": ["Direitos individuais", "Liberdades individuais", "Tolerância e inclusão", "Acesso à educação superior"]}
        def ips_wo(r, drop):
            ds = [np.mean([comp[r][c] for c in cs if c not in drop]) for cs in dims.values()]
            return float(np.mean(ds))
        recon = max(abs(ips_wo(r, []) - comp[r]["IPS"]) for r in regs)
        notes["_reconstruction_check"] = f"max |mean of dimension means - official SPI| = {recon:.2e}"
        V["V1a_SPI_without_environment_component"] = {r: 1 - F(ips_wo(r, ["Qualidade do meio ambiente"])) / 100 for r in regs}
        notes["V1a_SPI_without_environment_component"] = "official component scores; FBE recomputed without 'Qualidade do meio ambiente' (contains selective waste collection); official simple-mean aggregation"
        V["V1b_SPI_without_environment_and_water_sanitation"] = {
            r: 1 - F(ips_wo(r, ["Qualidade do meio ambiente", "Água e saneamento"])) / 100 for r in regs}
        notes["V1b_SPI_without_environment_and_water_sanitation"] = "as V1a, also without 'Água e saneamento'"
    if IBGE_B is not None and IBGE_B.exists():
        from tcus.model import load_sector_table  # noqa
        bas = pd.read_csv(ROOT / "data/ibge_2022/sectors_rio_basico.csv", dtype=str)
        cw = pd.read_csv(ROOT / "data/census_v2/sector_to_ra_crosswalk.csv", dtype={"sector_code": str})
        b2r = bas.merge(cw, left_on="CD_SETOR", right_on="sector_code")[["CD_BAIRRO", "ra_code"]].drop_duplicates()
        assert b2r["CD_BAIRRO"].is_unique
        def load(pat, cols):
            f = next(IBGE_B.glob(pat))
            x = pd.read_csv(f, sep=";", dtype=str, encoding="latin-1")
            x = x[x["CD_BAIRRO"].isin(b2r["CD_BAIRRO"])]
            for c in cols:
                x[c] = pd.to_numeric(x[c].str.replace(",", "."), errors="coerce")
            return x.merge(b2r, on="CD_BAIRRO"), int(x[cols].isna().sum().sum())
        pop = [f"V00{k}" for k in range(644, 657)]; lit = [f"V00{k}" for k in range(748, 761)]
        a, miss_a = load("Agregados_por_bairros_alfabetizacao_BR/*.csv", pop + lit)
        g = a.groupby("ra_code")[pop + lit].sum(min_count=1)
        illit = 1 - g[lit].sum(axis=1) / g[pop].sum(axis=1)
        sew = [f"V00{k}" for k in range(309, 317)]; waste = [f"V00{k}" for k in range(397, 403)]
        d2, miss_d = load("Agregados_por_bairros_caracteristicas_domicilio2_BR_20250417/*.csv", sew + waste + ["V00111", "V00238"])
        h = d2.groupby("ra_code")[sew + waste + ["V00111", "V00238"]].sum(min_count=1)
        dppo = h[waste].sum(axis=1)
        no_sewer = 1 - (h["V00309"] + h["V00310"]) / h[sew].sum(axis=1)
        no_water = 1 - h["V00111"] / dppo
        no_bath = h["V00238"] / dppo
        V["V2_illiteracy_census2022"] = {r: F(float(illit.loc[r])) for r in regs}
        notes["V2_illiteracy_census2022"] = f"share of persons 15+ not literate (IBGE 2022 neighbourhood aggregates; {miss_a} masked cells treated as missing)"
        comp3 = pd.DataFrame({"illit": illit, "no_sewer": no_sewer, "no_water": no_water, "no_bath": no_bath}).loc[regs]
        mm = (comp3 - comp3.min()) / (comp3.max() - comp3.min())
        v3 = mm.mean(axis=1)
        V["V3_census2022_deprivation_composite"] = {r: F(float(v3.loc[r])) for r in regs}
        notes["V3_census2022_deprivation_composite"] = ("exploratory equal-weight mean of min-max (illiteracy 15+, no sewer network, "
                                                        f"no general water network, no bathroom); waste variables excluded; {miss_d} masked cells")
        comp3.to_csv(OUT / "vulnerability_census2022_components.csv")
    return V, notes


# ------------------------------------------------------------------ helpers
def clip_spec(rate_lo, rate_hi, v_lo, v_hi, wn=F(1, 2)):
    return ScoreSpec(F(rate_lo), F(rate_hi), F(v_lo), F(v_hi), F(wn), 1 - F(wn))


def point_scores(spec, Nb, Hb, vul, regs):
    return np.array([float(spec.score(F(int(n), int(h)), vul[r])) for n, h, r in zip(Nb, Hb, regs)])


def comp_rank(s):
    return np.array([1 + (s > v + 1e-12).sum() for v in s])


def summarise(cert, regs, ref_s, s, label):
    dom = pd.DataFrame(cert.dominance_table())
    rk = pd.DataFrame(cert.rank_intervals())
    nd = sorted(set(regs) - set(dom.loc[dom.classification == "dominance_certified", "b"]))
    r_ref, r = comp_rank(ref_s), comp_rank(s)
    t10a, t10b = set(np.flatnonzero(r_ref <= 10)), set(np.flatnonzero(r <= 10))
    t5a, t5b = set(np.flatnonzero(r_ref <= 5)), set(np.flatnonzero(r <= 5))
    return {"configuration": label,
            "spearman_vs_canonical": spearmanr(ref_s, s)[0], "kendall_tau_b_vs_canonical": kendalltau(ref_s, s)[0],
            "jaccard_top5_vs_canonical": len(t5a & t5b) / len(t5a | t5b),
            "jaccard_top10_vs_canonical": len(t10a & t10b) / len(t10a | t10b),
            "point_top3": ";".join(str(regs[k]) for k in np.argsort(r, kind="stable")[:3]),
            "point_top10": ";".join(str(regs[k]) for k in sorted(np.flatnonzero(r <= 10), key=lambda k: r[k])),
            "certified_dominance": int((dom.classification == "dominance_certified").sum()),
            "equalities": int((dom.classification == "equality_certified").sum()),
            "incomparable_directed": int((dom.classification == "incomparability_by_feasible_reversal").sum()),
            "inconclusive_directed": int(dom.classification.str.startswith("inconclusive").sum()),
            "nondominated": ";".join(map(str, nd)),
            "robust_top3": ";".join(str(x) for x in rk.loc[rk.worst_rank_bound <= 3, "region"]),
            "robust_top5": ";".join(str(x) for x in rk.loc[rk.worst_rank_bound <= 5, "region"]),
            "robust_top10_size": int((rk.worst_rank_bound <= 10).sum()),
            "robust_top10": ";".join(str(x) for x in rk.loc[rk.worst_rank_bound <= 10, "region"]),
            "mean_rank_interval_width": float((rk.worst_rank_bound - rk.best_rank_bound).mean()),
            "max_rank_interval_width": int((rk.worst_rank_bound - rk.best_rank_bound).max()),
            "rank_intervals_all_attained": bool((rk.best_attained & rk.worst_attained).all()),
            "n_rank_endpoints_unattained": int((~rk.best_attained).sum() + (~rk.worst_attained).sum())}, rk


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    fs = load_frozen_model(ROOT)
    b = load_base(ROOT); ips = load_ips(ROOT); regs = list(b.index)
    Nb, Hb = b["NoCollection"].to_numpy(), b["HH_occupied"].to_numpy()
    rate_b = Nb / Hb
    vul0 = {r: ips.loc[r, "vul_exact"] for r in regs}
    v0f = np.array([float(vul0[r]) for r in regs])
    canon = clip_spec(q(rate_b, .05), q(rate_b, .95), q(b["Vulnerability"], .05), q(b["Vulnerability"], .95))
    base = Certifier(fs, regs, vul0, canon)
    for r in regs:
        base.rate_extremes(r)
    ref_s = point_scores(canon, Nb, Hb, vul0, regs)
    npz = np.load(ROOT / "data/census_v2/feasible_allocations_ra_samples.npz")
    jj = [list(npz["ras"]).index(r) for r in regs]
    rate_s = npz["NoCollection"][:, jj] / npz["HH_occupied"][:, jj]

    def certify(spec, vul, delta=F(0), label=""):
        c = Certifier(fs, regs, vul, spec, vul_delta=delta).share_cache(base)
        s = point_scores(spec, Nb, Hb, vul, regs)
        out, rk = summarise(c, regs, ref_s, s, label)
        base._ext.update(c._ext)          # keep new pair relaxations
        return out, rk, s

    # ---------------- vulnerability variants
    V, notes = vulnerability_variants(b, ips)
    vrows = []
    for name, vul in V.items():
        vf = np.array([float(vul[r]) for r in regs])
        spec = clip_spec(q(rate_b, .05), q(rate_b, .95), q(vf, .05), q(vf, .95))
        res, _, s = certify(spec, vul, label=name)
        r_rate = np.corrcoef(rate_b, vf)[0, 1]
        vrows.append({**res, "note": notes[name], "pearson_with_rate": r_rate,
                      "spearman_with_rate": spearmanr(rate_b, vf)[0],
                      "pearson_with_V0": np.corrcoef(v0f, vf)[0, 1], "spearman_with_V0": spearmanr(v0f, vf)[0],
                      "VIF_two_criteria": 1 / (1 - r_rate ** 2)})
    res, _, _ = certify(clip_spec(q(rate_b, .05), q(rate_b, .95), 0, 1, wn=F(1)), vul0, label="V4_rate_only")
    vrows.append({**res, "note": "intensity of non-collection only (w_rate = 1)"})
    pd.DataFrame(vrows).to_csv(OUT / "vulnerability_comparison.csv", index=False)
    (OUT / "vulnerability_notes.json").write_text(json.dumps(notes, indent=1, ensure_ascii=False), encoding="utf-8")
    print("vulnerability done", time.perf_counter() - t0, flush=True)

    # ---------------- weights 0..1 step 0.01
    wrows = []
    for k in range(101):
        w = F(k, 100)
        spec = clip_spec(canon.a, canon.b, canon.c, canon.d, wn=w)
        res, _, _ = certify(spec, vul0, label=f"w_rate={float(w):.2f}")
        wrows.append({"w_rate": float(w), "w_vulnerability": 1 - float(w), **res})
    wdf = pd.DataFrame(wrows)
    wdf.to_csv(OUT / "weight_sensitivity.csv", index=False)
    # stability regions: maximal w-intervals with identical point top-k and robust sets
    reg_rows = []
    for col in ["point_top3", "point_top10", "robust_top3", "robust_top5", "nondominated"]:
        cur, start = wdf[col].iloc[0], wdf["w_rate"].iloc[0]
        for k in range(1, len(wdf) + 1):
            if k == len(wdf) or wdf[col].iloc[k] != cur:
                reg_rows.append({"quantity": col, "w_from": start, "w_to": wdf["w_rate"].iloc[k - 1], "value": cur,
                                 "contains_canonical_0.50": start <= 0.5 <= wdf["w_rate"].iloc[k - 1]})
                if k < len(wdf):
                    cur, start = wdf[col].iloc[k], wdf["w_rate"].iloc[k]
    # weight intervals: dominance for all w in [w1, w2] <=> dominance at both endpoints (score affine in w)
    for w1, w2 in [(0.45, 0.55), (0.4, 0.6), (0.3, 0.7), (0.2, 0.8)]:
        def dset(w):
            spec = clip_spec(canon.a, canon.b, canon.c, canon.d, wn=F(w).limit_denominator(100))
            c = Certifier(fs, regs, vul0, spec).share_cache(base)
            return {(d["a"], d["b"]) for d in c.dominance_table() if d["classification"] == "dominance_certified"}
        inter = dset(w1) & dset(w2)
        nd = sorted(set(regs) - {bb for _, bb in inter})
        reg_rows.append({"quantity": "dominance_valid_for_all_weights_in_interval", "w_from": w1, "w_to": w2,
                         "value": f"{len(inter)} relations; nondominated {';'.join(map(str, nd))}",
                         "contains_canonical_0.50": True})
    pd.DataFrame(reg_rows).to_csv(OUT / "ranking_stability_regions.csv", index=False)
    print("weights done", time.perf_counter() - t0, flush=True)

    # ---------------- normalisations (fixed parameters -> certified; recomputed -> observed)
    def n4_fn(ref):
        med = F(float(np.median(ref))); mad = F(float(np.median(np.abs(ref - np.median(ref))) * 1.4826))
        def g(p):
            z = (p - med) / mad
            return z / (1 + abs(z)) / 2 + F(1, 2)
        return g
    def n5_fn(ref):
        xs = [F(float(v)) for v in (ref.min(), q(ref, .25), q(ref, .75), q(ref, .95))]
        ys = [F(0), F(1, 10), F(6, 10), F(1)]
        def g(p):
            if p <= xs[0]:
                return F(0)
            for (x0, y0), (x1, y1) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
                if p <= x1:
                    return y0 + (y1 - y0) * (p - x0) / (x1 - x0) if x1 > x0 else y1
            return F(1)
        return g
    def ecdf_fn(ref):
        srt = sorted(F(float(v)) for v in ref); n = len(srt)
        def g(p):   # average-rank percentile against the fixed reference distribution
            lt = sum(1 for v in srt if v < p); eq = sum(1 for v in srt if v == p)
            return F(2 * lt + eq - 1, 2 * (n - 1)) if eq else F(lt, n - 1) - F(1, 2 * (n - 1)) if lt else F(0)
        return g
    vb = b["Vulnerability"].to_numpy()
    norm_specs = {
        "N0_minmax_fixed_balanced": clip_spec(rate_b.min(), rate_b.max(), vb.min(), vb.max()),
        "N1_theoretical_[0,1]": clip_spec(0, 1, 0, 1),
        "N2_percentile_fixed_reference": MonotoneSpec(ecdf_fn(rate_b), ecdf_fn(vb)),
        "N3_Q05_Q95_balanced (canonical)": canon,
        "N4_robust_z_fixed": MonotoneSpec(n4_fn(rate_b), n4_fn(vb)),
        "N5_policy_value_fixed": MonotoneSpec(n5_fn(rate_b), n5_fn(vb)),
    }
    nrows = []
    for name, spec in norm_specs.items():
        res, _, _ = certify(spec, vul0, label=name)
        nrows.append({**res, "parameters": "frozen on balanced scenario", "evidence_type": "certified (exact)"})
    # recomputed per allocation (observed only)
    def n3_recomputed(R, v, qlo=.05, qhi=.95):
        lo = np.quantile(R, qlo, axis=1, keepdims=True); hi = np.quantile(R, qhi, axis=1, keepdims=True)
        vlo, vhi = np.quantile(v, qlo), np.quantile(v, qhi)
        return 0.5 * np.clip((R - lo) / (hi - lo), 0, 1) + 0.5 * np.clip((v - vlo) / (vhi - vlo), 0, 1)
    def n0_recomputed(R, v):
        lo = R.min(1, keepdims=True); hi = R.max(1, keepdims=True)
        return 0.5 * (R - lo) / (hi - lo) + 0.5 * (v - v.min()) / (v.max() - v.min())
    def n2_recomputed(R, v):
        pr = (R.argsort(1).argsort(1)) / (R.shape[1] - 1)
        vr = (v.argsort().argsort()) / (len(v) - 1)
        return 0.5 * pr + 0.5 * vr
    for name, S in (("N0_minmax_recomputed_per_allocation", n0_recomputed(rate_s, v0f)),
                    ("N2_percentile_recomputed_per_allocation", n2_recomputed(rate_s, v0f)),
                    ("N3_Q05_Q95_recomputed_per_allocation", n3_recomputed(rate_s, v0f))):
        R = np.vstack([comp_rank(x) for x in S])
        nrows.append({"configuration": name, "evidence_type": "observed on 10,000 admissible samples (not certified)",
                      "parameters": "recomputed for every allocation",
                      "robust_top3": ";".join(str(regs[k]) for k in np.flatnonzero(R.max(0) <= 3)),
                      "robust_top10_size": int((R.max(0) <= 10).sum()),
                      "mean_rank_interval_width": float((R.max(0) - R.min(0)).mean()),
                      "max_rank_interval_width": int((R.max(0) - R.min(0)).max())})
    pd.DataFrame(nrows).to_csv(OUT / "normalization_sensitivity.csv", index=False)
    print("normalisations done", time.perf_counter() - t0, flush=True)

    # ---------------- quantiles and anchor source
    pub_rate = (b["NoCollection_published"] / b["HH_occupied_published"]).to_numpy()
    qrows = []
    for (ql, qh) in [(.01, .99), (.05, .95), (.10, .90)]:
        for src, rr in (("balanced", rate_b), ("published", pub_rate)):
            spec = clip_spec(q(rr, ql), q(rr, qh), q(vb, ql), q(vb, qh))
            res, _, _ = certify(spec, vul0, label=f"N3_Q{int(ql*100):02d}_Q{int(qh*100)}_{src}_anchors")
            qrows.append({**res, "q_low": ql, "q_high": qh, "anchor_source": src,
                          "rate_anchor_low": q(rr, ql), "rate_anchor_high": q(rr, qh)})
    pd.DataFrame(qrows).to_csv(OUT / "quantile_sensitivity.csv", index=False)
    print("quantiles done", time.perf_counter() - t0, flush=True)

    # ---------------- SPI perturbation boxes
    prow = []
    scale = float(canon.d - canon.c)
    for pts in [0, 0.5, 1, 2, 5]:
        d = F(pts) / 100 if pts else F(0)
        res, rk, _ = certify(canon, vul0, delta=F(str(pts)) / 100, label=f"SPI_box_pm{pts}")
        prow.append({**res, "spi_points": pts, "delta_vulnerability": float(F(str(pts)) / 100),
                     "delta_normalised_vulnerability_unclipped": float(F(str(pts)) / 100) / scale})
    pd.DataFrame(prow).to_csv(OUT / "spi_perturbation.csv", index=False)
    print("perturbation done", time.perf_counter() - t0, flush=True)

    # ---------------- joint design (factorial over fixed-parameter settings)
    jrows = []
    anchors = {"N3_Q05_Q95_balanced": canon,
               "N3_Q01_Q99_balanced": clip_spec(q(rate_b, .01), q(rate_b, .99), q(vb, .01), q(vb, .99)),
               "N3_Q10_Q90_balanced": clip_spec(q(rate_b, .10), q(rate_b, .90), q(vb, .10), q(vb, .90)),
               "N3_Q05_Q95_published": clip_spec(q(pub_rate, .05), q(pub_rate, .95), q(vb, .05), q(vb, .95))}
    for (aname, sp0), w, pts in itertools.product(anchors.items(), [0.3, 0.4, 0.5, 0.6, 0.7], [0, 0.5, 1, 2]):
        spec = clip_spec(sp0.a, sp0.b, sp0.c, sp0.d, wn=F(w).limit_denominator(10))
        res, _, _ = certify(spec, vul0, delta=F(str(pts)) / 100, label=f"{aname}|w={w}|spi_pm{pts}")
        jrows.append({**res, "anchors": aname, "w_rate": w, "spi_points": pts,
                      "top3_canonical_robust": res["robust_top3"] == "26;27;28" or set(res["robust_top3"].split(";")) == {"26", "27", "28"},
                      "top10_canonical_robust": set(res["robust_top10"].split(";")) == {"1", "3", "7", "19", "25", "26", "27", "28", "29", "34"}})
    jd = pd.DataFrame(jrows)
    jd.to_csv(OUT / "joint_uncertainty.csv", index=False)
    # robust top-k across the whole factorial set (worst-case over configurations)
    print("joint done", time.perf_counter() - t0, flush=True)
    meta = {"runtime_s": time.perf_counter() - t0, "lp_calls_base": base.solver.n_calls,
            "joint_configs": len(jd), "joint_top3_robust_share": float(jd.top3_canonical_robust.mean()),
            "joint_top10_robust_share": float(jd.top10_canonical_robust.mean())}
    (OUT / "robustness_meta.json").write_text(json.dumps(meta, indent=1))
    print(meta)


if __name__ == "__main__":
    main()
