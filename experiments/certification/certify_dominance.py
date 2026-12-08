"""Exact certification of robust dominance and rank intervals for TCUS.

Outputs (results/certification/): dominance_certificates_raw.csv (raw certificates, one row per directed
comparison), rank_certificates.csv, solver_diagnostics.csv, region_exact_bounds.csv, summary.json,
and certification_run.json (manifest with SHA-256, row counts, settings and regions; written last).
Each file is written atomically (temporary file + os.replace). The enriched certificate table
(dominance_certificates.csv) and dominance_comparison.csv are written by assemble_certificates.py.
No cell-level allocation is written (only region-level aggregates).
"""
import json
import sys
import time
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from tcus.certify import Certifier  # noqa: E402
from tcus.data import PAQUETA, canonical_anchors, canonical_spec, float_tcus, load_base, load_ips  # noqa: E402
from tcus.model import build_feasible_set, load_frozen_model, load_sector_table, sidra_totals  # noqa: E402
from tcus.provenance import (CERTIFICATION_MANIFEST, DIAGNOSTICS, RAW_CERTIFICATES, atomic_to_csv,  # noqa: E402
                             atomic_write_text, write_manifest)

OUT = ROOT / "results" / "certification"


def run(vul_delta, label, fs, b, ips, spec):
    regions = list(b.index)
    vul = {r: ips.loc[r, "vul_exact"] for r in regions}
    cert = Certifier(fs, regions, vul, spec, vul_delta=Fraction(vul_delta))
    t0 = time.perf_counter()
    for r in regions:
        cert.rate_extremes(r)
    t_ext = time.perf_counter() - t0
    t0 = time.perf_counter()
    dom = pd.DataFrame(cert.dominance_table())
    t_dom = time.perf_counter() - t0
    t0 = time.perf_counter()
    npz = np.load(ROOT / "data/census_v2/feasible_allocations_ra_samples.npz")
    assert list(npz["ras"]) == list(fs.regions)
    rk = pd.DataFrame(cert.rank_intervals((npz["NoCollection"], npz["HH_occupied"])))
    t_rank = time.perf_counter() - t0
    dom["setting"] = label; rk["setting"] = label
    return cert, dom, rk, {"rate_extremes_s": round(t_ext, 2), "dominance_s": round(t_dom, 2),
                           "rank_s": round(t_rank, 2), "lp_calls": cert.solver.n_calls,
                           "lp_time_s": round(cert.solver.time, 2)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fs = load_frozen_model(ROOT)
    fs_raw = build_feasible_set(load_sector_table(ROOT), sidra_totals(ROOT))
    assert all(np.array_equal(getattr(fs, k), getattr(fs_raw, k)) for k in ("L", "U", "kcat", "rowi", "rres", "R", "ra"))
    b = load_base(ROOT); ips = load_ips(ROOT)
    spec = canonical_spec(b)
    names = b["RA_Name"].to_dict()
    summary = {"anchors_float": canonical_anchors(b),
               "anchors_exact": [str(spec.a), str(spec.b), str(spec.c), str(spec.d)],
               "model_rebuilt_from_raw_equals_frozen": True}

    # ------------- setting A: fixed vulnerability (definition used for dominance)
    certA, domA, rkA, tA = run(0, "fixed_vulnerability", fs, b, ips, spec)
    # ------------- setting B: vulnerability box +-0.005 (definition used for rank intervals)
    certB, domB, rkB, tB = run(Fraction(5, 1000), "vulnerability_box_0.005", fs, b, ips, spec)
    summary["timing"] = {"fixed_vulnerability": tA, "vulnerability_box": tB}

    # exact region bounds and exact scores
    rows = []
    for r in b.index:
        e = certA.rate_extremes(r)
        cn = certA.count_extremes_cached(r, "n"); ch = certA.count_extremes_cached(r, "h")
        v = ips.loc[r, "vul_exact"]
        rows.append({"RA": r, "RA_Name": names[r], "N_min": cn["min"], "N_max": cn["max"],
                     "H_min": ch["min"], "H_max": ch["max"],
                     "rate_min_exact": str(e["min"]), "rate_max_exact": str(e["max"]),
                     "rate_min": float(e["min"]), "rate_max": float(e["max"]),
                     "rate_lower_conservative": cn["min"] / ch["max"], "rate_upper_conservative": cn["max"] / ch["min"],
                     "tcus_min_exact": float(spec.score(e["min"], v)), "tcus_max_exact": float(spec.score(e["max"], v)),
                     "tcus_balanced_exact": float(spec.score(Fraction(int(b.loc[r, "NoCollection"]), int(b.loc[r, "HH_occupied"])), v)),
                     "tcus_canonical_float": float(pd.read_csv(ROOT / "data/mcdm_v2_final/final_ranking.csv", index_col=0).loc[r, "TCUS"])})
    reg = pd.DataFrame(rows)
    reg["exact_minus_canonical_tcus"] = (reg["tcus_balanced_exact"] - reg["tcus_canonical_float"]).abs()
    atomic_to_csv(reg, OUT / "region_exact_bounds.csv", index=False)

    # certificates table (directed comparisons)
    dom = pd.concat([domA, domB])
    dom.insert(0, "comparison_id", [f"{s[:5]}:{a}>{bb}" for s, a, bb in zip(dom["setting"], dom["a"], dom["b"])])
    dom["a_name"] = dom["a"].map(names); dom["b_name"] = dom["b"].map(names)
    dom["arithmetic"] = "exact rational (fractions.Fraction); numerical tolerance not used"
    dom["problem_type"] = "LP over totally unimodular polytope (integral) + exact Dinkelbach rate extremes"
    atomic_to_csv(dom, OUT / RAW_CERTIFICATES, index=False)

    # rank certificates
    rk = pd.concat([rkA, rkB]); rk["RA_Name"] = rk["region"].map(names)
    fr = pd.read_csv(ROOT / "data/mcdm_v2_final/final_ranking.csv", index_col=0)
    rk["canonical_rank_min"] = rk["region"].map(fr["rank_min_suppression"])
    rk["canonical_rank_max"] = rk["region"].map(fr["rank_max_suppression"])
    rk["canonical_interval_exact_flag"] = rk["region"].map(fr["interval_exact"])
    rk["canonical_point_rank"] = rk["region"].map(fr["rank"])
    atomic_to_csv(rk, OUT / "rank_certificates.csv", index=False)

    diag = pd.DataFrame(certA.log + certB.log)
    atomic_to_csv(diag, OUT / DIAGNOSTICS, index=False)

    for lab, d in (("fixed_vulnerability", domA), ("vulnerability_box", domB)):
        summary[lab] = {"directed_by_class": d["classification"].value_counts().to_dict(),
                        "evidence_reversal": d["reversal_evidence"].str.split(":").str[0].value_counts().to_dict(),
                        "n_dominance": int((d["classification"] == "dominance_certified").sum()),
                        "nondominated": sorted(set(b.index) - set(d.loc[d.classification == "dominance_certified", "b"])),
                        "inconclusive": int(d["classification"].str.startswith("inconclusive").sum())}
    summary["all_dual_certificates_ok"] = bool(diag["certified_optimal"].all())
    summary["max_abs_dual_gap"] = float(diag["abs_gap"].max())
    atomic_write_text(OUT / "summary.json", json.dumps(summary, indent=1, default=str))
    # manifest last: an interrupted run leaves a manifest that does not match the files
    write_manifest(OUT, CERTIFICATION_MANIFEST, "experiments/certification/certify_dominance.py",
                   [RAW_CERTIFICATES, DIAGNOSTICS, "rank_certificates.csv", "region_exact_bounds.csv", "summary.json"],
                   extra={"settings": ["fixed_vulnerability", "vulnerability_box_0.005"],
                          "regions": [int(r) for r in b.index]})
    print(json.dumps(summary, indent=1, default=str))


if __name__ == "__main__":
    main()
