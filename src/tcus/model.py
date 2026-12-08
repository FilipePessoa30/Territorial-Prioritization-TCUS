"""Coupled admissible set for suppressed census cells.

The admissible set is

    X = { x in Z^S : L <= x <= U,  sum_{s} x_sc = R_c (each category c),
                     sum_{c} x_sc <= r_s (each tract s) }.

Every variable x_sc appears in exactly one category row and one tract row, so the
constraint matrix is the incidence matrix of a bipartite graph (categories x tracts)
and is totally unimodular. With integer data the LP relaxation is an integral
polytope: linear bounds over X equal LP bounds and are attained at integer points.
The constructor that builds X from the IBGE tract tables is withheld from the public package
(disclosure control; see build_feasible_set).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

CATS = ["Direct", "Container", "Burned", "Buried", "Dumped", "Other"]
VARS = {"V00397": "Direct", "V00398": "Container", "V00399": "Burned",
        "V00400": "Buried", "V00401": "Dumped", "V00402": "Other"}
SIDRA_CODE = {"Direct": "72120", "Container": "72121", "Burned": "72122",
              "Buried": "72123", "Dumped": "72124", "Other": "1091"}
NOCOL = ["Burned", "Buried", "Dumped", "Other"]
EXPLICIT = ["Burned", "Buried", "Dumped"]


@dataclass
class FeasibleSet:
    """Integer description of X plus the published (fixed) part of each region."""
    L: np.ndarray            # lower bound per suppressed cell (int)
    U: np.ndarray            # upper bound per suppressed cell (int)
    kcat: np.ndarray         # category index per cell (0..5)
    rowi: np.ndarray         # tract-row index per cell
    rres: np.ndarray         # tract residual r_s per row (int)
    R: np.ndarray            # category residual R_c (int, length 6)
    ra: np.ndarray           # region code per cell
    regions: list            # region codes (sorted)
    pub: pd.DataFrame        # published category counts per region (index=region code)
    row_sector: list = field(default_factory=list)   # tract code per row (internal use only)
    full_row: np.ndarray | None = None               # True if cell lies in a fully suppressed row

    @property
    def n(self) -> int:
        return len(self.L)

    @property
    def nrows(self) -> int:
        return len(self.rres)

    def is_nocol(self) -> np.ndarray:
        return np.isin(np.array(CATS)[self.kcat], NOCOL)

    def check(self, x) -> bool:
        """Exact integer feasibility check."""
        x = np.asarray(x)
        if not np.issubdtype(x.dtype, np.integer):
            if not np.all(x == np.round(x)):
                return False
            x = np.round(x).astype(np.int64)
        if (x < self.L).any() or (x > self.U).any():
            return False
        cat_sum = np.bincount(self.kcat, weights=x, minlength=6).astype(np.int64)
        if not np.array_equal(cat_sum, self.R.astype(np.int64)):
            return False
        row_sum = np.bincount(self.rowi, weights=x, minlength=self.nrows).astype(np.int64)
        return bool((row_sum <= self.rres).all())

    def region_totals(self, x):
        """Exact (N, H, E) per region for allocation x: NoCollection, occupied households,
        explicit-inadequate counts (published part + allocated suppressed part)."""
        x = np.asarray(x, dtype=np.int64)
        idx = {r: j for j, r in enumerate(self.regions)}
        cj = np.array([idx[r] for r in self.ra])
        noc = self.is_nocol()
        exp = np.isin(np.array(CATS)[self.kcat], EXPLICIT)
        nreg = len(self.regions)
        add_h = np.bincount(cj, weights=x, minlength=nreg).astype(np.int64)
        add_n = np.bincount(cj, weights=x * noc, minlength=nreg).astype(np.int64)
        add_e = np.bincount(cj, weights=x * exp, minlength=nreg).astype(np.int64)
        p = self.pub.loc[self.regions]
        N = p[NOCOL].sum(axis=1).to_numpy(np.int64) + add_n
        H = p[CATS].sum(axis=1).to_numpy(np.int64) + add_h
        E = p[EXPLICIT].sum(axis=1).to_numpy(np.int64) + add_e
        return N, H, E


def load_sector_table(base: Path) -> pd.DataFrame:
    """Tract-level table: raw waste-disposal strings, v0007 and region code."""
    ibge = base / "data" / "ibge_2022"
    lx = pd.read_csv(ibge / "sectors_rio_domicilio2_lixo.csv", dtype=str)
    bs = pd.read_csv(ibge / "sectors_rio_basico.csv", dtype=str)
    cw = pd.read_csv(base / "data" / "census_v2" / "sector_to_ra_crosswalk.csv",
                     dtype={"sector_code": str})
    df = lx.merge(bs[["CD_SETOR", "v0007"]], left_on="setor", right_on="CD_SETOR")
    df = df.merge(cw[["sector_code", "ra_code"]], left_on="setor", right_on="sector_code")
    df["v0007"] = pd.to_numeric(df["v0007"]).astype(int)
    return df[["setor", "ra_code", "v0007"] + list(VARS)].reset_index(drop=True)


def sidra_totals(base: Path) -> dict:
    s = pd.read_csv(base / "data" / "ibge_2022" / "sidra_6892_rio_processed.csv")
    sid = dict(zip(s["category_code"].astype(str), pd.to_numeric(s["value_households"])))
    return {c: int(sid[SIDRA_CODE[c]]) for c in CATS}


class RestrictedComponentError(RuntimeError):
    """Raised by components that are withheld from the public package (disclosure control)."""


def build_feasible_set(sec: pd.DataFrame, totals: dict, partial_upper: int = 2,
                       partial_lower: int = 1, full_lower: int = 0,
                       use_row_constraint: bool = True) -> FeasibleSet:
    """Build X from an IBGE tract table with 'X' marks (restricted component).

    Applied to the official tract tables, this constructor computes the lower and upper
    bound of every IBGE-suppressed cell, and some of those bounds coincide. It is therefore
    withheld from the public package until the authors decide on the disclosure question
    (README, "Limitations and data confidentiality"). The admissible-set class FeasibleSet,
    the exact certification (tcus.certify, tcus.exact) and the baselines work on any
    FeasibleSet; examples/synthetic_certification.py builds one for an artificial instance,
    and tcus.masking builds one for artificially masked, originally published cells.
    """
    raise RestrictedComponentError(
        "tcus.model.build_feasible_set is a restricted component: applied to the IBGE tract tables it "
        "computes bounds of individual suppressed census cells, so it is not distributed publicly. "
        "Use tcus.model.FeasibleSet directly (examples/synthetic_certification.py) or tcus.masking.")


def load_frozen_model(base: Path) -> FeasibleSet:
    """Load the frozen model exported by tools/suppression_analysis_v2.py plus published counts."""
    m = np.load(base / "data" / "census_v2" / "suppression_model.npz")
    mun = pd.read_csv(base / "data" / "census_v2" / "census_v2_municipal_by_ra.csv").set_index("RA")
    return FeasibleSet(L=m["L"].astype(np.int64), U=m["U"].astype(np.int64), kcat=m["kcat"].astype(np.int64),
                       rowi=m["rowi"].astype(np.int64), rres=m["rres"].astype(np.int64),
                       R=m["R"].astype(np.int64), ra=m["ra"].astype(np.int64),
                       regions=sorted(mun.index.tolist()), pub=mun[CATS].astype(np.int64))
