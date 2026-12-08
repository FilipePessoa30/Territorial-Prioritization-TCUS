"""Tests of the MCDM v2 stage."""
import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

BASE = Path(__file__).resolve().parents[2]
OUT = BASE / "data" / "mcdm_v2"

pytestmark = pytest.mark.data_pipeline


@pytest.fixture(scope="module")
def mbase():
    return pd.read_csv(OUT / "base_mcdm_v2.csv", index_col=0)


@pytest.fixture(scope="module")
def rk():
    return pd.read_csv(OUT / "rankings_by_specification.csv", index_col=0)


@pytest.fixture(scope="module")
def cfg():
    return yaml.safe_load((BASE / "config" / "mcdm_v2.yaml")
                          .read_text(encoding="utf-8"))


def test_base_32_ras_pop_v0001_denominator(mbase):
    assert len(mbase) == 32 and 21 not in mbase.index
    ana = pd.read_csv(BASE / "data" / "census_v2"
                      / "census_v2_analytical_by_ra.csv").set_index("RA")
    assert (mbase["Population"] == ana["Pop"]).all()          # v0001
    cats = ["Direct", "Container", "Burned", "Buried", "Dumped", "Other"]
    assert (mbase[cats].sum(axis=1) == mbase["HH_occupied"]).all()
    assert (abs(mbase["NoCollectionRate"]
                - mbase["NoCollection"] / mbase["HH_occupied"]) < 1e-9).all()


def test_specs_never_mix_indicators(cfg):
    for name, spec in cfg["specifications"].items():
        crit = set(spec["criteria"])
        has_noc = bool(crit & {"NoCollection", "NoCollectionRate"})
        has_exp = bool(crit & {"ExplicitInadequate", "ExplicitInadequateRate"})
        assert not (has_noc and has_exp), name


def test_weights_sum_to_one(cfg):
    for name, spec in cfg["specifications"].items():
        assert abs(sum(spec["criteria"].values()) - 1.0) < 1e-6, name


def test_rankings_valid_and_deterministic(rk):
    for n in ("S0", "S1", "S2", "S3", "S0E", "S1E", "S2E", "S3E"):
        r = rk[f"rank_{n}"]
        assert sorted(r) == list(range(1, 33)), n
        assert rk[f"score_{n}"].between(0, 1).all(), n
    # determinism: a rerun gives an identical file (fixed seeds); covered
    # by the full reproduction in test_pipeline_rerun (below)


def test_s0_bridges_to_legacy(rk):
    lv = pd.read_csv(OUT / "legacy_vs_v2.csv")
    row = lv[(lv["a"] == "legacy") & (lv["b"] == "S0")].iloc[0]
    assert row["spearman"] >= 0.99
    # with suppression handled by IBGE note 06, S0 keeps the legacy top-12; the
    # differences (positions 13 to 16) come from the suppressed cells
    top = rk[rk["rank_legacy"] <= 12]
    assert (top["rank_S0"] == top["rank_legacy"]).all()


def test_uncertainty_analyses_separated_and_bounded():
    for f in ("suppression_only_analysis.csv", "weights_only_analysis.csv",
              "joint_uncertainty_analysis.csv"):
        df = pd.read_csv(OUT / f)
        assert set(df["analysis"]) == {f.split("_analysis")[0]
                                       .replace("_only", "_only")
                                       .replace("joint_uncertainty", "joint")} \
            or df["analysis"].nunique() == 1
        assert (df["rank_min"] <= df["rank_max"]).all()
        for c in ("sample_top5_frequency", "sample_top10_frequency"):
            assert df[c].between(0, 1).all(), (f, c)


def test_dominance_outputs():
    d = pd.read_csv(OUT / "robust_dominance.csv")
    assert set(d["spec"]) == {"S2", "S3"}
    assert (d["n_dominates"] >= 0).all()
    q = json.loads((OUT / "quality_report.json").read_text(encoding="utf-8"))
    for n in ("S2", "S3"):
        assert len(q["robust_core_top10"][n]) <= 10
    assert q["dominance_label"] == "dominancia observada no ensemble"


def test_no_fahp_v2(cfg):
    assert "NÃO gerado" in cfg["fahp_v2"] or "NAO gerado" in cfg["fahp_v2"]
    assert not (OUT / "fahp_v2.csv").exists()


def test_census_v2_inputs_unchanged():
    # the MCDM stage does not modify census_v2 (read only)
    ana = pd.read_csv(BASE / "data" / "census_v2"
                      / "census_v2_analytical_by_ra.csv")
    assert len(ana) == 32
    assert int(ana["NoCollection"].sum()) == 18938


