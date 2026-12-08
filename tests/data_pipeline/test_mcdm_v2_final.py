"""Tests of the final MCDM v2 stage (TCUS)."""
import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

BASE = Path(__file__).resolve().parents[2]
OUT = BASE / "data" / "mcdm_v2_final"

pytestmark = pytest.mark.data_pipeline


def _load_tool():
    spec = importlib.util.spec_from_file_location(
        "mcdm_v2_final", BASE / "tools" / "mcdm_v2_final.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def tool():
    return _load_tool()


@pytest.fixture(scope="module")
def fr():
    return pd.read_csv(OUT / "final_ranking.csv", index_col=0)


@pytest.fixture(scope="module")
def q():
    return json.loads((OUT / "quality_report.json").read_text(encoding="utf-8"))


def test_normalizations_within_unit_interval(tool):
    x = pd.Series([0.01, 0.2, 0.5, 0.9])
    for fn in (tool.n0, tool.n1, tool.n2, tool.n3, tool.n4, tool.n5):
        out = fn(x)
        assert out.between(0, 1).all(), fn.__name__


def test_theoretical_range_identity(tool):
    x = pd.Series([0.1, 0.4, 0.8])
    assert (tool.n1(x) == x).all()          # no sample rescaling


def test_percentile_with_ties(tool):
    x = pd.Series([1.0, 2.0, 2.0, 3.0])
    out = tool.n2(x)
    assert out.iloc[1] == out.iloc[2]        # ties handled (average)
    assert out.min() == 0 and out.max() == 1


def test_robust_minmax_clips(tool):
    x = pd.Series(list(range(100)) + [10000])
    out = tool.n3(x.astype(float))
    assert out.max() == 1.0 and out.min() == 0.0
    assert out.iloc[-1] == 1.0               # outlier clipped at the ceiling


def test_robust_zscore_and_mad_zero(tool):
    x = pd.Series([1.0, 2.0, 3.0, 4.0])
    assert tool.n4(x).between(0, 1).all()
    const = pd.Series([5.0] * 6)
    assert (tool.n4(const) == 0.5).all()     # MAD=0 -> 0.5
    assert (tool.n0(const) == 0.0).all()     # constant column in min-max


def test_loo_no_mechanical_shift():
    loo = pd.read_csv(OUT / "leave_one_out_results.csv")
    n1 = loo[loo["normalization"] == "N1_theoretical"]
    assert (n1["n_changed"] == 0).all()      # N1 does not depend on the sample
    assert loo["spearman"].min() > 0.9       # no mechanical inversion


def test_objective_weights_two_criteria():
    w = pd.read_csv(OUT / "objective_weights.csv").set_index("method")
    for m in ("Equal", "CRITIC", "Entropy", "Hybrid"):
        assert abs(w.loc[m, "w_NoCollectionRate"]
                   + w.loc[m, "w_Vulnerability"] - 1) < 1e-6
    assert w.loc["Equal", "w_NoCollectionRate"] == 0.5


def test_promethee_outputs_and_thresholds():
    pr = pd.read_csv(OUT / "promethee_results.csv")
    assert set(pr["function"]) == {"usual", "linear", "vshape_indiff",
                                   "vshape_pure"}
    assert (pr["q"] >= 0).all() and (pr["p"] > pr["q"]).all()  # valid thresholds
    grp = pr.groupby(["threshold_set", "function"])["rank"]
    # competition ranking (method='min'): ties allowed, minimum always 1
    assert (grp.min() == 1).all() and (grp.max() <= 32).all()
    assert (grp.count() == 32).all()


def test_exact_dominance_small_instance_and_incomparability():
    ed = pd.read_csv(OUT / "exact_robust_dominance.csv")
    assert (ed["solver_status"] == "guaranteed_or_refuted_exact").all()
    assert (ed["n_undetermined_pairs"] == 0).all()
    assert (ed["n_dominates_exact"] >= 0).all()
    nd = ed[ed["non_dominated_exact"]]
    assert len(nd) >= 1                       # a non-dominated set exists
    assert (ed["incomparable_pairs"] >= 0).all()


def test_s3_only_two_criteria_no_magnitude(q):
    cfg = yaml.safe_load((BASE / "config" / "mcdm_v2_final.yaml")
                         .read_text(encoding="utf-8"))
    crit = set(cfg["score"]["criteria"])
    assert crit == {"NoCollectionRate", "Vulnerability"}
    assert "NoCollection" not in crit and "Population" not in crit
    assert "ExplicitInadequate" not in crit


def test_final_ranking_reproducible_structure(fr):
    assert len(fr) == 32
    # competition ranking (method='min'): ties possible through N3 clipping
    assert fr["rank"].min() == 1 and fr["rank"].max() <= 32
    assert fr["rank"].between(1, 32).all()
    # guaranteed intervals contain the sampled ones (extremes observed in
    # feasible allocations) and the reference rank
    assert (fr["rank_min_suppression"] <= fr["rank_min_sampled"]).all()
    assert (fr["rank_max_suppression"] >= fr["rank_max_sampled"]).all()
    assert (fr["rank_min_suppression"] <= fr["rank"]).all()
    assert (fr["rank"] <= fr["rank_max_suppression"]).all()
    assert (fr["rank_min_suppression"] <= fr["rank_max_suppression"]).all()
    assert fr["rank_min_suppression"].between(1, 32).all()
    assert fr["rank_max_suppression"].between(1, 32).all()
    assert fr["TCUS"].between(0, 1).all()


def test_robust_core_consistent(q, fr):
    core10 = set(q["robust_core_top10"])
    assert core10 <= set(fr[fr["rank_max_suppression"] <= 10].index)
    assert set(q["robust_core_top5"]) <= core10


def test_phase2_outputs_unchanged():
    rk2 = pd.read_csv(BASE / "data" / "mcdm_v2"
                      / "rankings_by_specification.csv", index_col=0)
    # with suppression handled by IBGE note 06 (FeasibleBalanced scenario), S0 no longer
    # reproduces the legacy ranking exactly: the differences are outside the top-12
    from scipy.stats import spearmanr
    assert spearmanr(rk2["rank_S0"], rk2["rank_legacy"])[0] > 0.99
    top = rk2[rk2["rank_legacy"] <= 12]
    assert (top["rank_S0"] == top["rank_legacy"]).all()


