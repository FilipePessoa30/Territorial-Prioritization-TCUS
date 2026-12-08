"""Tests of the corrected census base (census_corrected_v2)."""
import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

BASE = Path(__file__).resolve().parents[2]
OUT = BASE / "data" / "census_v2"
IBGE = BASE / "data" / "ibge_2022"

CATS = ["Direct", "Container", "Burned", "Buried", "Dumped", "Other"]

pytestmark = pytest.mark.data_pipeline


@pytest.fixture(scope="module")
def mun() -> pd.DataFrame:
    return pd.read_csv(OUT / "census_v2_municipal_by_ra.csv")


@pytest.fixture(scope="module")
def ana() -> pd.DataFrame:
    return pd.read_csv(OUT / "census_v2_analytical_by_ra.csv")


@pytest.fixture(scope="module")
def quality() -> dict:
    return json.loads((OUT / "quality_report.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def v2cfg():
    import yaml
    return yaml.safe_load((BASE / "config" / "census_corrected_v2.yaml")
                          .read_text(encoding="utf-8"))


def test_six_categories_sum_to_occupied(mun):
    assert (mun[CATS].sum(axis=1) == mun["HH_occupied"]).all()


def test_collected_plus_nocollection_equals_occupied(mun):
    assert (mun["HH_collected"] + mun["NoCollection"] == mun["HH_occupied"]).all()


def test_explicit_inadequate_leq_nocollection(mun):
    assert (mun["ExplicitInadequate"] <= mun["NoCollection"]).all()


def test_rates_within_unit_interval(mun):
    for col in ("Coverage", "ExplicitInadequateRate", "NoCollectionRate"):
        assert mun[col].between(0.0, 1.0).all(), col


def test_no_negative_values(mun):
    num = mun.select_dtypes("number")
    assert (num >= 0).all().all()


def test_unique_ra_identifiers(mun, ana):
    assert mun["RA"].is_unique and ana["RA"].is_unique


def test_sector_totals_reconcile_with_sidra(mun, v2cfg):
    sidra = pd.read_csv(IBGE / "sidra_6892_rio_processed.csv")
    total_sidra = int(sidra.loc[sidra["category_code"] == 10972,
                                "value_households"].iloc[0])
    diff = total_sidra - int(mun["HH_occupied"].sum())
    tol = v2cfg["tolerances"]["municipal_control_abs"]
    assert 0 <= diff <= tol, (
        f"difference {diff} outside the documented suppression ({tol})")


def test_ra_totals_reconcile_with_sectors(mun):
    lixo = pd.read_csv(IBGE / "sectors_rio_domicilio2_lixo.csv", dtype=str)
    for var, cat in zip(["V00397", "V00398", "V00399", "V00400", "V00401",
                         "V00402"], CATS):
        sec_sum = pd.to_numeric(lixo[var].replace("X", "0")).sum()
        assert int(mun[cat].sum()) == int(sec_sum), cat


def test_paqueta_present_in_municipal_base(mun):
    assert 21 in set(mun["RA"])
    assert len(mun) == 33


def test_analytical_base_has_32_ras_without_paqueta(ana):
    assert len(ana) == 32
    assert 21 not in set(ana["RA"])


def test_ra32_treated_explicitly(mun, quality):
    assert 32 not in set(mun["RA"])
    assert quality["paqueta_ra32"]["ra32_exists_in_official_division"] is False


def test_no_vacant_or_occasional_in_denominator(mun):
    # the denominator is the sum of the 6 categories (DPPO); vacant/occasional units are
    # in separate columns and HH_occupied + vacant + occasional <= TotalUnits
    assert (mun["HH_occupied"] + mun["Vacant"] + mun["Occasional"]
            <= mun["TotalUnits"]).all()
    assert (mun["HH_occupied"] < mun["TotalUnits"]).all()


def test_crosswalk_unassigned_below_limit(v2cfg):
    cw = pd.read_csv(OUT / "sector_to_ra_crosswalk.csv")
    frac = cw["ra_code"].isna().mean()
    assert frac <= v2cfg["tolerances"]["max_unassigned_sector_fraction"]
    assert (~cw["ambiguous"]).all()          # documented ambiguous assignments: zero
    assert cw["sector_code"].is_unique


def test_raw_legacy_data_unchanged():
    """The legacy census CSV was not modified by the corrected pipeline (frozen snapshot hash)."""
    rel = "data/legacy/censo2022_coleta_lixo_por_RA_V2.csv"
    ref = json.loads((BASE / "provenance" / "snapshot_sha256.json").read_text())[rel]
    b = (BASE / rel).read_bytes()
    h_crlf = hashlib.sha256(b.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")).hexdigest()
    assert hashlib.sha256(b).hexdigest() == ref or h_crlf == ref


def test_legacy_numerators_reproduced_by_official_chain(mun):
    """Legacy distribution by region == official chain tract -> neighbourhood -> region."""
    lg = pd.read_csv(BASE / "data" / "legacy"
                     / "censo2022_coleta_lixo_por_RA_V2.csv").set_index("RA")
    v2 = mun.set_index("RA")
    assert (v2["NoCollection"] == lg["HhNoColl"]).all()
    assert (v2["HH_occupied"] == lg["HhAdequate"] + lg["HhNoColl"]).all()


def test_suppression_documented(quality):
    supp = quality["sectors"]["suppressed_X_by_category"]
    assert sum(supp.values()) > 0                      # suppression exists
    assert quality["municipal_control"]["difference"] == -5716


def test_indicator_comparison_exists_with_both_indicators():
    ind = pd.read_csv(OUT / "indicator_comparison.csv")
    assert {"ExplicitInadequate", "NoCollection",
            "rank_ExplicitInadequate", "rank_NoCollection"} <= set(ind.columns)
    assert len(ind) == 32
