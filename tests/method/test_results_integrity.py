"""Integrity of the stored results (fast; no re-optimisation)."""
import json
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "results"
sys.path.insert(0, str(ROOT / "src"))


def need(p):
    if not (ROOT / p).exists():
        pytest.skip(f"{p} not generated yet (run the corresponding reproduce.py command)")
    return ROOT / p


def test_reconciliation_identities():
    from tcus.model import build_feasible_set, load_frozen_model, load_sector_table, sidra_totals
    fs = build_feasible_set(load_sector_table(ROOT), sidra_totals(ROOT))
    fz = load_frozen_model(ROOT)
    for k in ("L", "U", "kcat", "rowi", "rres", "R", "ra"):
        assert np.array_equal(getattr(fs, k), getattr(fz, k)), k
    assert fs.n == 4979 and int(fs.R.sum()) == 5716 and int((fs.L == fs.U).sum()) == 2738
    assert (fs.L <= fs.U).all() and (fs.U <= np.maximum(fs.rres[fs.rowi], fs.U)).all()


def test_total_unimodular_structure():
    from tcus.model import load_frozen_model
    fs = load_frozen_model(ROOT)
    # every variable in exactly one category row and one tract row (bipartite incidence)
    assert fs.kcat.min() >= 0 and fs.kcat.max() <= 5 and len(fs.rowi) == fs.n
    pairs = set(zip(fs.rowi.tolist(), fs.kcat.tolist()))
    assert len(pairs) == fs.n


def test_balanced_allocation_and_samples_feasible_region_level():
    b = pd.read_csv(ROOT / "data/census_v2/indicator_bounds_by_ra.csv", index_col=0, encoding="utf-8-sig")
    bal = pd.read_csv(ROOT / "data/census_v2/feasible_balanced.csv", index_col=0, encoding="utf-8-sig")
    assert ((bal.NoCollection >= b.NoCollection_min) & (bal.NoCollection <= b.NoCollection_max)).all()
    npz = np.load(ROOT / "data/census_v2/feasible_allocations_ra_samples.npz")
    N = npz["NoCollection"]; lo = b.loc[list(npz["ras"]), "NoCollection_min"].to_numpy(); hi = b.loc[list(npz["ras"]), "NoCollection_max"].to_numpy()
    assert ((N >= lo) & (N <= hi)).all()
    ana = [k for k, r in enumerate(npz["ras"]) if r != 21]
    assert set(N[:, ana].sum(axis=1)) == {21007}


def test_p1_certification_summary():
    s = json.loads(need("results/certification/summary.json").read_text())
    a = s["fixed_vulnerability"]
    assert a["n_dominance"] == 488 and a["inconclusive"] == 0 and a["nondominated"] == [28]
    assert s["all_dual_certificates_ok"] and s["max_abs_dual_gap"] < 1e-9
    assert sum(a["directed_by_class"].values()) == 992


def test_p1_rank_intervals_attained_and_contain_point_rank():
    rk = pd.read_csv(need("results/certification/rank_certificates.csv"))
    assert (rk.best_attained & rk.worst_attained).all()
    assert (rk.best_rank_bound <= rk.canonical_point_rank).all() and (rk.canonical_point_rank <= rk.worst_rank_bound).all()
    box = rk[rk.setting != "fixed_vulnerability"]
    assert (box.best_rank_bound == box.canonical_rank_min).all() and (box.worst_rank_bound == box.canonical_rank_max).all()


def test_p1_dominance_consistency():
    d = pd.read_csv(need("results/certification/dominance_certificates.csv"))
    A = d[d.setting == "fixed_vulnerability"]
    dom = set(zip(A.loc[A.final_classification == "dominance_certified", "a"], A.loc[A.final_classification == "dominance_certified", "b"]))
    assert not any((b, a) in dom for a, b in dom)                      # antisymmetry
    for a, b in dom:                                                   # transitivity (dominance is a strict order here)
        for b2, c in dom:
            if b2 == b and a != c:
                assert (a, c) in dom
    eq = A[A.final_classification == "equality_certified"]
    assert set(zip(eq.a, eq.b)) == {(4, 6), (6, 4)}
    assert A.independent_check_consistent.astype(bool).all()


def test_p1_independent_verification():
    iv = pd.read_csv(need("results/certification/independent_verification_bounds.csv"))
    assert iv.agree.all() and iv.highs_certified.all()


def test_exact_score_matches_canonical():
    reg = pd.read_csv(need("results/certification/region_exact_bounds.csv"))
    assert reg.exact_minus_canonical_tcus.max() < 1e-6
    assert (reg.rate_min <= reg.rate_max).all()
    assert (reg.rate_lower_conservative <= reg.rate_min + 1e-15).all() and (reg.rate_max <= reg.rate_upper_conservative + 1e-15).all()


def test_masking_properties():
    p = need("results/baselines/masking_validation.csv")
    d = pd.read_csv(p)
    b5 = d[d.method == "B5_coupled_certified"]
    assert (b5[["coverage_N", "coverage_H", "coverage_rate"]] == 1).all().all()
    assert b5.false_certifications.sum() == 0


def test_normalisations_unit_interval_and_monotone():
    from tcus.certify import ScoreSpec
    sp = ScoreSpec(Fraction(1, 100), Fraction(3, 100), Fraction(1, 10), Fraction(1, 2))
    xs = [Fraction(k, 1000) for k in range(0, 60)]
    g = [sp.g(x) for x in xs]
    assert all(0 <= v <= 1 for v in g) and all(a <= b for a, b in zip(g, g[1:]))


def test_figure_and_table_manifests():
    fm = pd.read_csv(need("results/figure_manifest.csv")); tm = pd.read_csv(need("results/table_manifest.csv"))
    for loc in fm.loc[fm.status == "produced", "location"]:
        base = loc.split("|")[0]
        assert (ROOT / base).exists() and (ROOT / base.replace(".pdf", ".png")).exists()
    for loc in tm.location:
        base = loc.split("|")[0]
        for ext in (".csv", ".tex", ".md"):
            assert (ROOT / base.replace(".csv", ext)).exists()


def test_no_cell_level_values_in_results():
    for p in (RES).rglob("*.csv"):
        cols = pd.read_csv(p, nrows=1).columns.str.lower()
        assert not ({"sector_code", "setor", "cd_setor"} & set(cols)), f"tract-level column in {p}"
