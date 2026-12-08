"""Methodological transfer test on another municipality (Recife, IBGE 2611606).

Same reconciliation and certification machinery; units = IBGE neighbourhoods (CD_BAIRRO).
Vulnerability = share of persons 15+ not literate (IBGE 2022 neighbourhood aggregates),
because no intra-urban Social Progress Index exists for Recife; anchors Q05/Q95, w = 0.5.
This is a transfer/feasibility test of the method, not a policy ranking for Recife.
Also checks that the Rio extract in the repository equals a fresh extraction from the BR files.
"""
import json
import sys
import time
import urllib.request
import zipfile
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from tcus.certify import Certifier, ScoreSpec  # noqa: E402
from tcus.model import CATS, SIDRA_CODE, VARS, build_feasible_set  # noqa: E402

EXT = ROOT / "data" / "external"
OUT = ROOT / "results" / "scalability"
MUN = {"Recife": "2611606", "Rio de Janeiro": "3304557"}


def extract(zip_name, code_col, keep_cols, prefixes):
    z = zipfile.ZipFile(EXT / zip_name); name = z.namelist()[0]
    parts = {p: [] for p in prefixes}
    with z.open(name) as fh:
        for ch in pd.read_csv(fh, sep=";", dtype=str, chunksize=200_000, encoding="latin-1"):
            ch.columns = [c.strip() for c in ch.columns]
            for p in prefixes:
                sub = ch[ch[code_col].str.startswith(p)]
                if len(sub):
                    parts[p].append(sub[[c for c in keep_cols if c in sub.columns]])
    return {p: pd.concat(v) if v else pd.DataFrame() for p, v in parts.items()}


def sidra(mun):
    url = f"https://apisidra.ibge.gov.br/values/t/6892/n6/{mun}/v/381/p/2022/c67/all?formato=json"
    d = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read())
    rows = d[1:]
    code_key = [k for k in d[0] if d[0][k].startswith("Destino do lixo") and "(Código)" in d[0][k]][0]
    return {r[code_key]: int(r["V"]) for r in rows if r["V"].isdigit()}, url


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    bas = extract("Agregados_por_setores_basico_BR_20260520.zip", "CD_SETOR",
                  ["CD_SETOR", "CD_MUN", "CD_BAIRRO", "NM_BAIRRO", "v0001", "v0002", "v0003", "v0007", "v0008", "v0009"], list(MUN.values()))
    dom = extract("Agregados_por_setores_caracteristicas_domicilio2_BR_20250417.zip", "setor", ["setor", *VARS], list(MUN.values()))
    rep = {}
    # consistency of the repository Rio extract with a fresh extraction
    rio_repo = pd.read_csv(ROOT / "data/ibge_2022/sectors_rio_domicilio2_lixo.csv", dtype=str)
    fresh = dom[MUN["Rio de Janeiro"]][["setor", *VARS]].sort_values("setor").reset_index(drop=True)
    repo = rio_repo[["setor", *VARS]].sort_values("setor").reset_index(drop=True)
    rep["rio_extract_identical_to_fresh_BR_extraction"] = bool(fresh.equals(repo))
    # Recife
    code = MUN["Recife"]
    b = bas[code]; d = dom[code]
    sec = d.rename(columns={"setor": "CD_SETOR"}).merge(b[["CD_SETOR", "CD_BAIRRO", "v0007"]], on="CD_SETOR")
    codes = sorted(sec["CD_BAIRRO"].unique()); cidx = {c: k + 1 for k, c in enumerate(codes)}
    sec = pd.DataFrame({"setor": sec["CD_SETOR"], "ra_code": sec["CD_BAIRRO"].map(cidx).astype(int),
                        "v0007": pd.to_numeric(sec["v0007"]).astype(int), **{v: sec[v] for v in VARS}})
    tot_raw, url = sidra(code)
    totals = {c: tot_raw[SIDRA_CODE[c]] for c in CATS}
    raw = sec[list(VARS)]
    rep.update({"municipality": "Recife", "ibge_code": code, "sidra_url": url, "tracts_with_waste_data": len(sec),
                "neighbourhoods": len(codes), "suppressed_cells": int(raw.eq("X").sum().sum()),
                "published_values_1_or_2": int(raw.isin(["1", "2"]).sum().sum())})
    fs = build_feasible_set(sec, totals)
    rep.update({"residual_households": int(fs.R.sum()), "residual_by_category": dict(zip(CATS, map(int, fs.R))),
                "cells_fixed_L_eq_U": int((fs.L == fs.U).sum()),
                "category_feasible_by_sums": bool(all(fs.L[fs.kcat == k].sum() <= fs.R[k] <= fs.U[fs.kcat == k].sum() for k in range(6)))})
    # vulnerability: illiteracy 15+ by neighbourhood
    alf = next((EXT / "Agregados_por_bairros_alfabetizacao_BR").glob("*.csv"))
    a = pd.read_csv(alf, sep=";", dtype=str, encoding="latin-1")
    a = a[a["CD_BAIRRO"].isin(codes)]
    pop = [f"V00{k}" for k in range(644, 657)]; lit = [f"V00{k}" for k in range(748, 761)]
    for c in pop + lit:
        a[c] = pd.to_numeric(a[c], errors="coerce")
    a["illit"] = 1 - a[lit].sum(axis=1) / a[pop].sum(axis=1)
    vul = {cidx[c]: Fraction(float(v)) for c, v in zip(a["CD_BAIRRO"], a["illit"]) if np.isfinite(v)}
    from tcus.exact import ExactSolver
    try:
        ExactSolver(fs).optimize([0] * fs.n, "min"); rep["feasible"] = True
    except Exception as e:
        rep["feasible"] = False; rep["infeasibility"] = str(e)[:200]
        (OUT / "external_validation_recife.json").write_text(json.dumps(rep, indent=1)); print(rep); return
    units0 = [u for u in fs.regions if u in vul]
    c0 = Certifier(fs, units0, vul, ScoreSpec(Fraction(0), Fraction(1), Fraction(0), Fraction(1)))
    units = [u for u in units0 if c0.count_extremes_cached(u, "h")["min"] > 0]
    pubH = fs.pub.loc[units].sum(axis=1); pubN = fs.pub.loc[units, ["Burned", "Buried", "Dumped", "Other"]].sum(axis=1)
    rate_pub = (pubN / pubH).to_numpy(); vv = np.array([float(vul[u]) for u in units])
    spec = ScoreSpec(Fraction(float(np.quantile(rate_pub, .05))), Fraction(float(np.quantile(rate_pub, .95))),
                     Fraction(float(np.quantile(vv, .05))), Fraction(float(np.quantile(vv, .95))))
    cert = Certifier(fs, units, vul, spec); cert._ext.update({k: v for k, v in c0._ext.items() if k[0] == "cnt"} if False else {})
    t = time.perf_counter(); [cert.rate_extremes(u) for u in units]; t_ext = time.perf_counter() - t
    t = time.perf_counter(); dom_rows = cert.dominance_table(); t_dom = time.perf_counter() - t
    t = time.perf_counter(); rk = pd.DataFrame(cert.rank_intervals()); t_rk = time.perf_counter() - t
    cls = pd.Series([r["classification"] for r in dom_rows]).value_counts().to_dict()
    nd = sorted(set(units) - {r["b"] for r in dom_rows if r["classification"] == "dominance_certified"})
    inv = {v: k for k, v in cidx.items()}
    names = dict(zip(b["CD_BAIRRO"], b["NM_BAIRRO"]))
    rk["CD_BAIRRO"] = rk.region.map(inv); rk["NM_BAIRRO"] = rk.CD_BAIRRO.map(names)
    rk.to_csv(OUT / "external_validation_recife_rank_intervals.csv", index=False)
    rep.update({"units_certified": len(units), "units_excluded_zero_households_or_no_vulnerability": len(fs.regions) - len(units),
                "anchors": "Q05/Q95 of published-subtotal rates and of illiteracy (no balanced scenario computed)",
                "directed_comparisons": len(dom_rows), "classification_counts": cls,
                "inconclusive": int(sum(v for k, v in cls.items() if k.startswith("inconclusive"))),
                "nondominated_units": [names[inv[u]] for u in nd],
                "rank_intervals_attained_both_ends": int((rk.best_attained & rk.worst_attained).sum()),
                "mean_rank_interval_width": float((rk.worst_rank_bound - rk.best_rank_bound).mean()),
                "robust_top5": [names[inv[u]] for u in rk.loc[rk.worst_rank_bound <= 5, "region"]],
                "lp_calls": cert.solver.n_calls, "time_extremes_s": t_ext, "time_dominance_s": t_dom, "time_ranks_s": t_rk,
                "total_time_s": time.perf_counter() - t0})
    (OUT / "external_validation_recife.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps(rep, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
