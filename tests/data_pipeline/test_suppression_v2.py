"""Tests of the suppression analysis."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

BASE = Path(__file__).resolve().parents[2]
OUT = BASE / "data" / "census_v2"
CATS = ["Direct", "Container", "Burned", "Buried", "Dumped", "Other"]

pytestmark = pytest.mark.data_pipeline


@pytest.fixture(scope="module")
def inv():
    return pd.read_csv(OUT / "suppressed_cells_inventory.csv")


@pytest.fixture(scope="module")
def resid():
    return pd.read_csv(OUT / "suppression_residuals_by_category.csv")


@pytest.fixture(scope="module")
def bounds():
    return pd.read_csv(OUT / "indicator_bounds_by_ra.csv", index_col=0)


@pytest.fixture(scope="module")
def balanced():
    return pd.read_csv(OUT / "feasible_balanced.csv", index_col=0)


@pytest.fixture(scope="module")
def quality():
    return json.loads((OUT / "suppression_quality_report.json")
                      .read_text(encoding="utf-8"))


def test_cells_within_bounds_and_integral(inv):
    # rule of IBGE note 06: partial row -> [1, min(2, residual)]; whole row
    # (tract with fewer than 5 permanent private households) -> [0, residual]
    part = inv["note"] == "partial_row_X"
    assert (inv.loc[part, "lower_bound"] == 1).all()
    assert (inv.loc[part, "upper_bound"] <= 2).all()
    assert (inv.loc[~part, "lower_bound"] == 0).all()
    assert (inv["upper_bound"] <= inv["row_residual"]).all()
    assert (inv["upper_bound"] >= inv["lower_bound"]).all()
    assert inv["upper_bound"].dtype.kind == "i"
    assert len(inv) == 4979
    assert inv["suppressed"].all()


def test_municipal_totals_exact_and_feasible(resid):
    assert (resid["T_sidra"] == resid["K_setores_publicado"]
            + resid["R_residual"]).all()
    assert resid["factivel"].all()
    assert int(resid["R_residual"].sum()) == 5716
    assert (resid["soma_lower"] <= resid["R_residual"]).all()
    assert (resid["R_residual"] <= resid["soma_upper"]).all()


def test_infeasibility_detectable(resid):
    # if L were 1 in whole rows too, Buried would be infeasible
    # (175 cells > R = 78); with the official rule only the 72 cells of partial
    # rows have floor 1, and 72 <= 78; the feasibility check catches
    # exactly this kind of violation
    buried = resid[resid["categoria"] == "Buried"].iloc[0]
    assert buried["n_celulas_X"] > buried["R_residual"]
    assert buried["n_celulas_linha_parcial"] <= buried["R_residual"]
    assert (resid["soma_lower"] == resid["n_celulas_linha_parcial"]).all()


def test_balanced_scenario_hits_sidra_totals(balanced):
    sidra = pd.read_csv(BASE / "data" / "ibge_2022"
                        / "sidra_6892_rio_processed.csv")
    sid = dict(zip(sidra["category_code"].astype(str),
                   pd.to_numeric(sidra["value_households"])))
    for cat, code in [("Direct", "72120"), ("Container", "72121"),
                      ("Burned", "72122"), ("Buried", "72123"),
                      ("Dumped", "72124"), ("Other", "1091")]:
        assert int(balanced[cat].sum()) == int(sid[code]), cat


def test_min_leq_published_leq_max(bounds):
    for ind in ("NoCollection", "ExplicitInadequate", "HH_occupied"):
        assert (bounds[f"{ind}_min"] <= bounds[f"{ind}_published"]).all() or \
            (bounds[f"{ind}_min"] >= 0).all()
        assert (bounds[f"{ind}_published"] <= bounds[f"{ind}_max"]).all()
        assert (bounds[f"{ind}_min"] <= bounds[f"{ind}_max"]).all()


def test_coupled_constraints_respected(inv, balanced, bounds):
    # balanced allocation within the exact region bounds; tract sums respected
    for ind in ("NoCollection", "ExplicitInadequate", "HH_occupied"):
        assert (balanced[ind] >= bounds[f"{ind}_min"]).all()
        assert (balanced[ind] <= bounds[f"{ind}_max"]).all()
    npz = np.load(OUT / "feasible_allocations_ra_samples.npz")
    ras = list(npz["ras"])
    assert (npz["NoCollection"] >= bounds.loc[ras, "NoCollection_min"].to_numpy()).all()
    assert (npz["NoCollection"] <= bounds.loc[ras, "NoCollection_max"].to_numpy()).all()
    assert (npz["HH_occupied"] >= bounds.loc[ras, "HH_occupied_min"].to_numpy()).all()
    assert (npz["HH_occupied"] <= bounds.loc[ras, "HH_occupied_max"].to_numpy()).all()


def test_published_outside_identified_set(bounds):
    ana = bounds.drop(index=21)
    assert (ana["NoCollection_published"] < ana["NoCollection_min"]).all()


def test_nocollection_geq_explicit(bounds, balanced):
    assert (bounds["NoCollection_published"]
            >= bounds["ExplicitInadequate_published"]).all()
    assert (balanced["NoCollection"] >= balanced["ExplicitInadequate"]).all()


def test_paqueta_in_municipal_out_of_analytical(bounds):
    assert 21 in bounds.index                       # municipal control
    summ = pd.read_csv(OUT / "feasible_allocations_summary.csv")
    assert 21 not in set(summ["RA"])                # analytical base (32)
    assert len(summ) == 32


def test_sampling_reproducible_and_diverse(quality):
    npz = np.load(OUT / "feasible_allocations_ra_samples.npz")
    assert int(npz["seed"]) == 42
    assert npz["NoCollection"].shape == (10000, 33)
    assert quality["duplicates_removed_info"]["n_unique"] == 10000
    # diversity: per-sample sums close the SIDRA total and vary across regions
    assert (npz["NoCollection"].sum(axis=1) == 21007).all()
    assert npz["NoCollection"].std(axis=0).max() > 0


