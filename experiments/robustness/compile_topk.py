"""Compile robust top-k composition across all certified configurations."""
from pathlib import Path
import pandas as pd
R = Path(__file__).resolve().parents[2] / "results" / "robustness"
rows = []
for f, fam in [("vulnerability_comparison.csv", "vulnerability"), ("weight_sensitivity.csv", "weights"),
               ("normalization_sensitivity.csv", "normalisation"), ("quantile_sensitivity.csv", "anchors"),
               ("spi_perturbation.csv", "SPI box"), ("joint_uncertainty.csv", "joint")]:
    d = pd.read_csv(R / f)
    for _, r in d.iterrows():
        rows.append({"family": fam, "configuration": r["configuration"],
                     "evidence": r.get("evidence_type", "certified (exact)") if isinstance(r.get("evidence_type", None), str) else "certified (exact)",
                     "nondominated": r.get("nondominated"), "robust_top3": r.get("robust_top3"), "robust_top5": r.get("robust_top5"),
                     "robust_top10": r.get("robust_top10"), "robust_top10_size": r.get("robust_top10_size"),
                     "canonical_top3_robust": set(str(r.get("robust_top3")).split(";")) == {"26", "27", "28"},
                     "jacarezinho_sole_nondominated": str(r.get("nondominated")) == "28"})
d = pd.DataFrame(rows); d.to_csv(R / "robust_topk_analysis.csv", index=False)
print(d.groupby("family")[["canonical_top3_robust", "jacarezinho_sole_nondominated"]].mean().round(3))
