"""Unordered-pair view of the certified directed comparisons (no new computation).

Reads results/certification/dominance_certificates.csv (enriched certificates, 992 directed comparisons per
setting) through tcus.provenance.load_enriched, which checks that the file belongs to the current
certification run (assembly_run.json, certification_run.json). Writes, atomically,
  results/certification/pairwise_classification.csv       one row per unordered pair {a, b} and setting (496 per setting)
  results/certification/directed_comparison_summary.csv   directed and unordered counts per class, with the mapping

Mapping (checked for every pair, an exception is raised otherwise):
  dominance (a over b)  <=> directed a>b = dominance_certified and b>a = nondominance_demonstrated_by_witness
  equality              <=> both directions equality_certified
  incomparability       <=> both directions incomparability_by_feasible_reversal
Hence directed = 2 x unordered for every class: 488 + 488 + 2 + 14 = 992 and 488 + 1 + 7 = 496 (fixed SPI).
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CERT = ROOT / "results" / "certification"
sys.path.insert(0, str(ROOT / "src"))
from tcus.provenance import ProvenanceError, atomic_to_csv, load_enriched  # noqa: E402


def main():
    try:
        d, _ = load_enriched(CERT)
    except ProvenanceError as e:
        raise SystemExit(f"pairwise_classification: {e}")
    rows = []
    for setting, g in d.groupby("setting", sort=False):
        cls = {(r.a, r.b): r.final_classification for r in g.itertuples()}
        name = {r.a: r.a_name for r in g.itertuples()}
        regions = sorted(name)
        n = len(regions)
        assert len(cls) == n * (n - 1), (setting, len(cls))
        for i, a in enumerate(regions):
            for b in regions[i + 1:]:
                ab, ba = cls[(a, b)], cls[(b, a)]
                if ab == "dominance_certified" and ba == "nondominance_demonstrated_by_witness":
                    c, dom, sub = "dominance", a, b
                elif ba == "dominance_certified" and ab == "nondominance_demonstrated_by_witness":
                    c, dom, sub = "dominance", b, a
                elif ab == ba == "equality_certified":
                    c, dom, sub = "equality", None, None
                elif ab == ba == "incomparability_by_feasible_reversal":
                    c, dom, sub = "incomparability", None, None
                else:
                    raise ValueError(f"inconsistent pair {setting} {a},{b}: {ab} / {ba}")
                rows.append({"setting": setting, "region_a": a, "name_a": name[a], "region_b": b, "name_b": name[b],
                             "pair_class": c, "dominating_region": dom, "dominated_region": sub,
                             "directed_a_to_b": ab, "directed_b_to_a": ba})
    pairs = pd.DataFrame(rows)
    atomic_to_csv(pairs, CERT / "pairwise_classification.csv", index=False)
    directed_of = {"dominance": ["dominance_certified", "nondominance_demonstrated_by_witness"],
                   "equality": ["equality_certified"], "incomparability": ["incomparability_by_feasible_reversal"]}
    summ = []
    for setting, g in pairs.groupby("setting", sort=False):
        dd = d[d.setting == setting].final_classification.value_counts()
        for c in ("dominance", "equality", "incomparability"):
            u = int((g.pair_class == c).sum())
            dirs = {k: int(dd.get(k, 0)) for k in directed_of[c]}
            summ.append({"setting": setting, "pair_class": c, "unordered_pairs": u,
                         "directed_classes": "; ".join(f"{k}={v}" for k, v in dirs.items()),
                         "directed_comparisons": sum(dirs.values()), "directed_equals_2x_unordered": sum(dirs.values()) == 2 * u,
                         "inconclusive_directed": int(dd.get("inconclusive", 0))})
        summ.append({"setting": setting, "pair_class": "TOTAL", "unordered_pairs": len(g), "directed_classes": "",
                     "directed_comparisons": int(dd.sum()), "directed_equals_2x_unordered": int(dd.sum()) == 2 * len(g),
                     "inconclusive_directed": int(sum(v for k, v in dd.items() if k.startswith("inconclusive")))})
    s = pd.DataFrame(summ)
    atomic_to_csv(s, CERT / "directed_comparison_summary.csv", index=False)
    print(s.to_string(index=False))


if __name__ == "__main__":
    main()
