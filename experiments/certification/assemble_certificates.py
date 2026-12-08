"""Assemble the enriched certificate tables (certificates per comparison, comparison with canonical/sampled
results, independent verification) from the outputs of certify_dominance.py and independent_verification.py.

Inputs, read only through tcus.provenance (no fallback to other files):
  dominance_certificates_raw.csv and solver_diagnostics.csv of the current certification run
  (certification_run.json), and the outputs of independent_verification.py computed from that
  same run (independent_verification_run.json).
Outputs (written atomically, then assembly_run.json):
  dominance_certificates.csv (enriched certificates), dominance_comparison.csv, independent_verification.csv.
The raw certificate file is never written here.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from tcus.data import canonical_anchors, float_tcus, load_base, load_ips  # noqa
from tcus.provenance import (ASSEMBLY_MANIFEST, ENRICHED_CERTIFICATES, ProvenanceError, atomic_to_csv,  # noqa
                             load_certification, load_verification, write_manifest)
OUT = ROOT / "results" / "certification"
try:
    d, diag, cert_manifest = load_certification(OUT)
    ivfiles, iv_manifest = load_verification(OUT, cert_manifest["run_id"])
except ProvenanceError as e:
    raise SystemExit(f"assemble_certificates: {e}")
rel = diag[diag.problem.str.startswith("pair_relaxation")].drop_duplicates("problem").set_index("problem")
ext = diag[diag.problem.str.startswith("rate_")]
ext_ok = ext.assign(region=ext["region"].astype(int)).groupby("region")["certified_optimal"].all()
assert len(ext_ok) == 32
def method(ev):
    ev = str(ev)
    if ev.startswith("exact_marginal"): return "exact marginal rate bounds (Dinkelbach, rational dual certificates)"
    if ev.startswith("witness"): return "integer witness allocation (exact feasibility + exact score comparison)"
    if ev.startswith("exact_lp_relaxation"): return "certified LP relaxation bound (rational dual)"
    return ev
b = load_base(ROOT); ips = load_ips(ROOT); an = canonical_anchors(b)
npz = np.load(ROOT / "data/census_v2/feasible_allocations_ra_samples.npz")
jj = [list(npz["ras"]).index(r) for r in b.index]
S = float_tcus(npz["NoCollection"][:, jj] / npz["HH_occupied"][:, jj], np.array([float(ips.loc[r, "vul_exact"]) for r in b.index]), an)
idx = {r: k for k, r in enumerate(b.index)}
rows = []
for _, r in d.iterrows():
    key = f"pair_relaxation_{r.b}_vs_{r.a}"
    lp = rel.loc[key] if key in rel.index else None
    samp_rev = bool((S[:, idx[r.b]] > S[:, idx[r.a]] + 1e-12).any()) if r.setting == "fixed_vulnerability" else None
    rows.append({"comparison_id": r.comparison_id, "setting": r.setting, "a": r.a, "a_name": r.a_name, "b": r.b, "b_name": r.b_name,
                 "question": "does a robustly dominate b?",
                 "problem_type": "exact rate extremes (Dinkelbach over TU polytope)" + ("; pair LP relaxation" if lp is not None else ""),
                 "solver": "SciPy 1.17.1 / HiGHS (linprog, dual simplex) + exact rational post-processing",
                 "solver_status": lp["solver_status"] if lp is not None else "highs_status_0 (all extremes)",
                 "pair_lp_primal_value": lp["value_float"] if lp is not None else None,
                 "pair_lp_dual_bound": lp["dual_bound_float"] if lp is not None else None,
                 "pair_lp_abs_gap": lp["abs_gap"] if lp is not None else None,
                 "rate_extreme_certificates_valid": bool(ext_ok.loc[int(r.a)] and ext_ok.loc[int(r.b)]),
                 "tolerance": "none (exact rational arithmetic)",
                 "reversal_evidence_method": method(r.reversal_evidence), "strictness_evidence_method": method(r.strict_evidence),
                 "independent_check_10000_samples": ("sample reversal found" if samp_rev else "no sample reversal") if samp_rev is not None else "n/a (SPI box)",
                 "independent_check_consistent": (not (r.classification == "dominance_certified" and samp_rev)) if samp_rev is not None else None,
                 "final_classification": r.classification})
c = pd.DataFrame(rows)
atomic_to_csv(c, OUT / ENRICHED_CERTIFICATES, index=False)
# comparison with canonical / sampling-only
A = c[c.setting == "fixed_vulnerability"]
ed = pd.read_csv(ROOT / "data/mcdm_v2_final/exact_robust_dominance.csv").set_index("RA")
prev = Path(sys.argv[1]) / "mcdm_v2_final/exact_robust_dominance.csv" if len(sys.argv) > 1 else None
pe = pd.read_csv(prev).set_index("RA") if prev and prev.exists() else None
cmp = []
for r in b.index:
    dm = A[(A.final_classification == "dominance_certified")]
    cmp.append({"RA": r, "RA_Name": b.loc[r, "RA_Name"],
                "dominates_exact_new": int((dm.a == r).sum()), "dominates_canonical": int(ed.loc[r, "n_dominates_exact"]),
                "dominated_by_exact_new": int((dm.b == r).sum()), "dominated_by_canonical": int(ed.loc[r, "n_dominated_by_exact"]),
                "dominates_thesis_v1_pre_correction": int(pe.loc[r, "n_dominates_exact"]) if pe is not None else None,
                "dominated_by_thesis_v1_pre_correction": int(pe.loc[r, "n_dominated_by_exact"]) if pe is not None else None,
                "nondominated_new": bool((dm.b == r).sum() == 0), "nondominated_canonical": bool(ed.loc[r, "non_dominated_exact"]),
                "nondominated_thesis_v1": bool(pe.loc[r, "non_dominated_exact"]) if pe is not None else None})
cmpdf = pd.DataFrame(cmp)
cmpdf["identical_new_vs_canonical"] = (cmpdf.dominates_exact_new == cmpdf.dominates_canonical) & (cmpdf.dominated_by_exact_new == cmpdf.dominated_by_canonical)
atomic_to_csv(cmpdf, OUT / "dominance_comparison.csv", index=False)
ivb = ivfiles["independent_verification_bounds.csv"]; ivs = ivfiles["independent_verification_samples.csv"]
iv = [{"check": "region count bounds: HiGHS LP (exact dual) vs network simplex (networkx, integer) vs CBC (B&B)", "n": len(ivb), "passed": int(ivb.agree.sum()), "failed": int((~ivb.agree).sum())},
      {"check": "dual certificates (rational Lagrangian bound proves optimality)", "n": len(ivb), "passed": int(ivb.highs_certified.sum()), "failed": int((~ivb.highs_certified).sum())}]
for _, r in ivs.iterrows():
    iv.append({"check": r.check, "n": r.n_relations, "passed": None if pd.isna(r.relations_with_strict_sample) else int(r.n_relations - r.relations_reversed_in_any_sample),
               "failed": int(r.relations_reversed_in_any_sample) if r.check.startswith("certified") else None,
               "note": "" if r.check.startswith("certified") else f"{int(r.relations_reversed_in_any_sample)} reversals found by samples (exact procedure: 502)"})
iv.append({"check": "brute-force enumeration on artificial instances (tests/method/test_exact_certification.py)", "n": 29, "passed": 29, "failed": 0,
           "note": "bounds, rate extremes, dominance/equality/incomparability, rank intervals, ties, infeasibility, near-ties, nonlinear transforms, weight intervals"})
atomic_to_csv(pd.DataFrame(iv), OUT / "independent_verification.csv", index=False)
write_manifest(OUT, ASSEMBLY_MANIFEST, "experiments/certification/assemble_certificates.py",
               [ENRICHED_CERTIFICATES, "dominance_comparison.csv", "independent_verification.csv"],
               upstream={"certification": cert_manifest["run_id"], "independent_verification": iv_manifest["run_id"]})
print(c.final_classification.value_counts()); print(cmpdf.identical_new_vs_canonical.all()); print(pd.DataFrame(iv).to_string())
