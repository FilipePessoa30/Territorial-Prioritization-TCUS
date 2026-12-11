"""Build the corrected census base (census_corrected_v2).

Chain: IBGE census tracts (final 2022 aggregates) -> neighbourhood (CD_BAIRRO,
official IBGE geocode) -> administrative region (official DataRio/IPP codra mapping)
-> aggregation by region with the correct statistical universes.

Does not modify the legacy baseline (v1) outputs or the raw legacy data.
Text values and some column names written to the output files are kept in their
original Portuguese wording so that the outputs remain byte-identical to the frozen
snapshot. Their English meaning is given in the comments next to them.

Usage:
    python tools/build_census_v2.py

Outputs in data/census_v2/ and comparison tables.
"""
import json
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parents[1]
IBGE = BASE / "data" / "ibge_2022"
DATARIO = BASE / "data" / "datario"
OUT = BASE / "data" / "census_v2"

WASTE_VARS = {"V00397": "Direct", "V00398": "Container", "V00399": "Burned",
        "V00400": "Buried", "V00401": "Dumped", "V00402": "Other"}

# IBGE name -> DataRio name aliases (documented naming differences)
NAME_ALIASES = {
    "freguesia (ilha do governador)": "freguesia (ilha)",
    "oswaldo cruz": "osvaldo cruz",
    "sao cristovao": "imperial de sao cristovao",
}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return " ".join(s.lower().split())


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()

    waste = pd.read_csv(IBGE / "sectors_rio_domicilio2_lixo.csv", dtype=str)
    bas = pd.read_csv(IBGE / "sectors_rio_basico.csv", dtype=str)
    dr = pd.read_csv(DATARIO / "limite_bairros_attributes.csv",
                     dtype={"codbairro": str})
    legacy = pd.read_csv(BASE / "data" / "legacy"
                         / "censo2022_coleta_lixo_por_RA_V2.csv")
    # Data.Rio table 484 is used only for the population comparison column Pop_484;
    # it is not distributed publicly (licence not verified), so the column is empty without it.
    f484 = BASE / "data" / "datario" / "484_2022.csv"
    p484 = (pd.read_csv(f484, sep=";") if f484.exists()
            else pd.DataFrame({"codra": pd.Series(dtype=int), "Populacao Residente/2022": pd.Series(dtype=float)}))
    sidra = pd.read_csv(IBGE / "sidra_6892_rio_processed.csv")

    # ------------------------------------------- neighbourhood -> region (official)
    dr["k"] = dr["nome"].map(norm)
    nbhd_to_ra = dict(zip(dr["k"], dr["codra"].astype(int)))

    ibge_nbhds = bas[["CD_BAIRRO", "NM_BAIRRO"]].drop_duplicates().copy()
    ibge_nbhds["k"] = ibge_nbhds["NM_BAIRRO"].map(norm)
    ibge_nbhds["k_match"] = ibge_nbhds["k"].map(lambda k: NAME_ALIASES.get(k, k))
    ibge_nbhds["RA"] = ibge_nbhds["k_match"].map(nbhd_to_ra)
    # "alias_documentado" = documented alias; "nome_normalizado" = normalised name
    ibge_nbhds["match_method"] = np.where(
        ibge_nbhds["k"].isin(NAME_ALIASES), "alias_documentado", "nome_normalizado")
    unmatched = ibge_nbhds[ibge_nbhds["RA"].isna()]
    assert unmatched.empty, f"IBGE neighbourhoods without a region: {unmatched}"

    # ------------------------------------------------ crosswalk tract -> region
    cw = bas[["CD_SETOR", "CD_BAIRRO", "NM_BAIRRO", "CD_TIPO", "SITUACAO"]].copy()
    cw = cw.merge(ibge_nbhds[["CD_BAIRRO", "RA", "match_method"]], on="CD_BAIRRO")
    assert len(cw) == len(bas), "tracts lost in the crosswalk"
    # assignment_method: "official geocode (...)"; note: "whole-tract assignment by
    # geocode; no spatial join needed (0 tracts without a neighbourhood)"
    crosswalk = pd.DataFrame({
        "sector_code": cw["CD_SETOR"],
        "ra_code": cw["RA"].astype(int),
        "assignment_method": "geocodigo_oficial (CD_BAIRRO IBGE -> codra DataRio, "
                             + cw["match_method"] + ")",
        "source": "IBGE Agregados basico 20260520 (CD_BAIRRO) + DataRio/IPP "
                  "Limite de Bairros (codra)",
        "ambiguous": False,
        "n_intersections": 1,
        "note": "atribuicao integral por geocodigo; nenhuma juncao espacial "
                "necessaria (0 setores sem bairro)",
    })
    crosswalk.to_csv(OUT / "sector_to_ra_crosswalk.csv", index=False,
                     encoding="utf-8")

    # ------------------------------------------ tracts: values + suppression
    sec = bas.merge(waste.rename(columns={"setor": "CD_SETOR"}),
                    on="CD_SETOR", how="left")
    sec = sec.merge(cw[["CD_SETOR", "RA"]], on="CD_SETOR")
    supp_counts = {}
    for v, name in WASTE_VARS.items():
        raw = sec[v]
        ok = raw.isna() | (raw == "X") | raw.str.fullmatch(r"\d+", na=False)
        assert ok.all(), f"{v}: unexpected symbol {set(raw[~ok])}"
        sec[f"supp_{name}"] = (raw == "X")
        sec[name] = pd.to_numeric(raw.replace("X", np.nan), errors="coerce") \
            .fillna(0).astype(int)
        supp_counts[name] = int(sec[f"supp_{name}"].sum())
    for v, name in [("v0001", "Pop"), ("v0002", "TotalUnits"),
                    ("v0007", "OccupiedPart"), ("v0008", "Occasional"),
                    ("v0009", "Vacant")]:
        sec[name] = pd.to_numeric(sec[v], errors="coerce").fillna(0).astype(int)

    # --------------------------------------------------- aggregation by region
    cats = list(WASTE_VARS.values())
    agg_cols = cats + ["Pop", "TotalUnits", "OccupiedPart", "Occasional",
                       "Vacant"] + [f"supp_{c}" for c in cats]
    ra = sec.groupby("RA")[agg_cols].sum().reset_index()
    ra["RA"] = ra["RA"].astype(int)
    ra["n_sectors"] = sec.groupby("RA").size().values

    ra["HH_occupied"] = ra[cats].sum(axis=1)
    ra["HH_collected"] = ra["Direct"] + ra["Container"]
    ra["ExplicitInadequate"] = ra["Burned"] + ra["Buried"] + ra["Dumped"]
    ra["NoCollection"] = ra["ExplicitInadequate"] + ra["Other"]
    ra["Coverage"] = ra["HH_collected"] / ra["HH_occupied"]
    ra["ExplicitInadequateRate"] = ra["ExplicitInadequate"] / ra["HH_occupied"]
    ra["NoCollectionRate"] = ra["NoCollection"] / ra["HH_occupied"]

    names = legacy.set_index("RA")["Nome_RA"].to_dict()
    names[21] = names.get(21, "PAQUETA")
    ra.insert(1, "RA_Name", ra["RA"].map(names))

    # municipal base (33 regions, with Paqueta) and analytical base (32, legacy rule)
    ra = ra.sort_values("RA").reset_index(drop=True)
    ra.to_csv(OUT / "census_v2_municipal_by_ra.csv", index=False,
              encoding="utf-8")
    analytical = ra[ra["RA"] != 21].copy()
    analytical.to_csv(OUT / "census_v2_analytical_by_ra.csv", index=False,
                      encoding="utf-8")

    # ------------------------------------------ municipal reconciliation
    sid = dict(zip(sidra["category_code"].astype(str),
                   pd.to_numeric(sidra["value_households"])))
    # columns: category, SIDRA total, sum over tracts, absolute and relative difference,
    # tracts with suppressed cells (X), explanation. Explanations: "disclosure-control
    # suppression (X) in small tracts, treated as 0 in the aggregation" and "sum of the
    # 6 categories; deficit = suppression"
    rows = []
    for name, code in [("Direct", "72120"), ("Container", "72121"),
                       ("Burned", "72122"), ("Buried", "72123"),
                       ("Dumped", "72124"), ("Other", "1091")]:
        s_val, v_val = int(sid[code]), int(ra[name].sum())
        rows.append({
            "categoria": name, "sidra_6892": s_val, "setores_ra_sum": v_val,
            "dif_abs": v_val - s_val,
            "dif_rel_pct": round((v_val - s_val) / s_val * 100, 4) if s_val else np.nan,
            "setores_suprimidos_X": supp_counts[name],
            "explicacao": "supressao de sigilo (X) em setores pequenos, "
                          "tratada como 0 na agregacao",
        })
    tot_s, tot_v = int(sid["10972"]), int(ra["HH_occupied"].sum())
    rows.append({"categoria": "TOTAL_DPPO", "sidra_6892": tot_s,
                 "setores_ra_sum": tot_v, "dif_abs": tot_v - tot_s,
                 "dif_rel_pct": round((tot_v - tot_s) / tot_s * 100, 4),
                 "setores_suprimidos_X": sum(supp_counts.values()),
                 "explicacao": "soma das 6 categorias; deficit = supressao"})
    recon = pd.DataFrame(rows)
    recon.to_csv(OUT / "reconciliation_summary.csv", index=False,
                 encoding="utf-8-sig")

    # --------------------------------- legacy -> corrected transition
    lg = legacy.set_index("RA")
    p484i = p484.set_index("codra")["Populacao Residente/2022"]
    t = ra.set_index("RA")
    trans = pd.DataFrame({
        "RA_Name": t["RA_Name"],
        "TotalHH_legacy": lg["HhTot_2022"],
        "HH_occupied_corrected": t["HH_occupied"],
        "diff_HH": t["HH_occupied"] - lg["HhTot_2022"],
        "diff_HH_pct": ((t["HH_occupied"] - lg["HhTot_2022"])
                        / lg["HhTot_2022"] * 100).round(2),
        "Direct": t["Direct"], "Container": t["Container"],
        "Burned": t["Burned"], "Buried": t["Buried"], "Dumped": t["Dumped"],
        "Other": t["Other"],
        "ExplicitInadequate": t["ExplicitInadequate"],
        "NoCollection": t["NoCollection"],
        "Coverage_legacy": (lg["HhAdequate"] / lg["HhTot_2022"]).round(6),
        "Coverage_corrected": t["Coverage"].round(6),
        "PropNoCollection_legacy": (lg["HhNoColl"] / lg["HhTot_2022"]).round(6),
        "ExplicitInadequateRate": t["ExplicitInadequateRate"].round(6),
        "NoCollectionRate": t["NoCollectionRate"].round(6),
        "Pop_legacy_v2csv": lg["Pop_2022"],
        "Pop_484": p484i,
        "Pop_sectors_v0001": t["Pop"],
        "Vacant_DPPV": t["Vacant"],
        "Occasional_DPPUO": t["Occasional"],
        "TotalUnits_v0002": t["TotalUnits"],
        # "final aggregates, same territorial grid as the households"
        "recommended_pop_source": "sectors_v0001 (agregados definitivos, mesma "
                                  "malha territorial dos domicilios)",
        "flag_suppressed_sectors": t[[f"supp_{c}" for c in cats]].sum(axis=1),
    })
    trans.to_csv(OUT / "legacy_vs_corrected_by_ra.csv", encoding="utf-8-sig")

    # -------------------------------------- indicator comparison
    a = analytical.set_index("RA")
    ind = pd.DataFrame({
        "RA_Name": a["RA_Name"],
        "ExplicitInadequate": a["ExplicitInadequate"],
        "NoCollection": a["NoCollection"],
        "Other": a["Other"],
        "Other_share_of_NoCollection": (a["Other"] / a["NoCollection"]).round(4),
        "ExplicitInadequateRate": a["ExplicitInadequateRate"].round(6),
        "NoCollectionRate": a["NoCollectionRate"].round(6),
        "rank_ExplicitInadequate": a["ExplicitInadequate"]
            .rank(ascending=False, method="min").astype(int),
        "rank_NoCollection": a["NoCollection"]
            .rank(ascending=False, method="min").astype(int),
        "rank_ExplicitInadequateRate": a["ExplicitInadequateRate"]
            .rank(ascending=False, method="min").astype(int),
        "rank_NoCollectionRate": a["NoCollectionRate"]
            .rank(ascending=False, method="min").astype(int),
    })
    ind["rank_shift_abs"] = (ind["rank_ExplicitInadequate"]
                             - ind["rank_NoCollection"]).abs()
    ind.to_csv(OUT / "indicator_comparison.csv", encoding="utf-8-sig")

    from scipy.stats import spearmanr
    rho_abs = spearmanr(a["ExplicitInadequate"], a["NoCollection"])[0]
    rho_rate = spearmanr(a["ExplicitInadequateRate"], a["NoCollectionRate"])[0]

    # ------------------------------------------------ quality report
    # Portuguese values, in order: "official geocode CD_BAIRRO (IBGE) -> codra";
    # "disclosure-control suppression (X) in the tract aggregates; no proportional
    # adjustment (recorded decision)"; "difference entirely due to suppression; 0.23% of
    # the municipal total"; "HH_occupied = sum of the 6 destination categories (DPPO
    # universe)"; "v0002 (total dwellings of ALL kinds)"; "codra takes 1-31, 33, 34
    # (33 regions); numbering skips 32".
    quality = {
        "generated_utc": ts,
        "sectors": {
            "total_rio": int(len(bas)),
            "with_waste_data": int(len(waste)),
            "without_waste_data_all_zero_occupied": int(len(bas) - len(waste)),
            "without_bairro": 0,
            "ambiguous_ra_assignment": 0,
            "unassigned": 0,
            "suppressed_X_by_category": supp_counts,
        },
        "crosswalk": {
            "method": "geocodigo oficial CD_BAIRRO (IBGE) -> codra (DataRio/IPP)",
            "ibge_bairros": int(len(ibge_nbhds)),
            "matched_by_name": int((ibge_nbhds["match_method"]
                                    == "nome_normalizado").sum()),
            "matched_by_alias": int((ibge_nbhds["match_method"]
                                     == "alias_documentado").sum()),
            "aliases": NAME_ALIASES,
            "datario_only_bairros_post2022": ["Argentino (RA 11)",
                                              "Barra Olimpica (RA 16)",
                                              "Ilha de Guaratiba (RA 26)",
                                              "Jabour (RA 17)"],
            "spatial_join_needed": False,
        },
        "municipal_control": {
            "sidra_total_dppo": tot_s,
            "sectors_sum": tot_v,
            "difference": tot_v - tot_s,
            "difference_pct": round((tot_v - tot_s) / tot_s * 100, 4),
            "explanation": "supressao de sigilo (X) nos agregados por setor; "
                           "sem ajuste proporcional (decisao registrada)",
            "tolerance_justification": "diferenca integralmente atribuivel a "
                                       "supressao; 0.23% do total municipal",
        },
        "universes": {
            "denominator_v2": "HH_occupied = soma das 6 categorias de destino "
                              "(universo DPPO)",
            "legacy_denominator_identified_as": "v0002 (total de domicilios de "
                                                "TODAS as especies)",
            "vacant_excluded_from_rates": True,
            "occasional_excluded_from_rates": True,
        },
        "paqueta_ra32": {
            "paqueta_present_municipal_base": True,
            "paqueta_HH_occupied": int(ra.loc[ra["RA"] == 21,
                                              "HH_occupied"].iloc[0]),
            "paqueta_NoCollection": int(ra.loc[ra["RA"] == 21,
                                               "NoCollection"].iloc[0]),
            "ra32_exists_in_official_division": False,
            "ra32_evidence": "DataRio Limite de Bairros: codra assume 1-31, 33, "
                             "34 (33 RAs); numeracao pula 32",
            "analytical_base_n_ras": int(len(analytical)),
        },
        "indicators": {
            "spearman_explicit_vs_nocollection_abs": round(float(rho_abs), 4),
            "spearman_explicit_vs_nocollection_rate": round(float(rho_rate), 4),
            "other_share_municipal": round(float(ra["Other"].sum()
                                                 / ra["NoCollection"].sum()), 4),
        },
        "totals": {
            "municipal_33ra": {c: int(ra[c].sum()) for c in
                               ["HH_occupied", "HH_collected",
                                "ExplicitInadequate", "NoCollection", "Pop",
                                "Vacant", "Occasional", "TotalUnits"]},
            "analytical_32ra": {c: int(analytical[c].sum()) for c in
                                ["HH_occupied", "HH_collected",
                                 "ExplicitInadequate", "NoCollection", "Pop"]},
            "paqueta_exclusion_effect_HH_occupied":
                int(ra["HH_occupied"].sum() - analytical["HH_occupied"].sum()),
        },
    }
    (OUT / "quality_report.json").write_text(
        json.dumps(quality, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=== census_corrected_v2 built ===")
    print(f"regions: municipal {len(ra)} | analytical {len(analytical)}")
    print(f"HH_occupied municipal: {tot_v:,} (SIDRA {tot_s:,}, dif {tot_v-tot_s:+,})")
    print(f"ExplicitInadequate 32RA: {int(analytical['ExplicitInadequate'].sum()):,} "
          f"| NoCollection 32RA: {int(analytical['NoCollection'].sum()):,}")
    print(f"Municipal coverage: {ra['HH_collected'].sum()/tot_v*100:.2f}%")
    print(f"Spearman Explicit vs NoCollection (abs/rate): "
          f"{rho_abs:.4f} / {rho_rate:.4f}")
    print(f"rank shifts (absolute indicator): max {int(ind['rank_shift_abs'].max())}, "
          f">0 in {int((ind['rank_shift_abs']>0).sum())} regions")
    print("outputs in", OUT)


if __name__ == "__main__":
    main()
