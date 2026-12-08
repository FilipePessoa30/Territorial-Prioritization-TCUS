"""Loading of the analytical region table, exact vulnerability and canonical anchors."""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd

from .certify import ScoreSpec

PAQUETA = 21


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_ips(base: Path) -> pd.DataFrame:
    """SPI 2024 by region, keeping the official decimal string for exact arithmetic."""
    ips = pd.read_csv(base / "data" / "datario" / "IPS_RA_2024.csv", sep=";", dtype=str, encoding="utf-8-sig")
    ips["codra"] = ips["codra"].astype(int)
    ips["vul_exact"] = ips["ips_2024"].map(lambda s: 1 - Fraction(s) / 100)
    ips["ips_2024"] = ips["ips_2024"].astype(float)
    return ips.set_index("codra")


def load_base(base: Path) -> pd.DataFrame:
    """Canonical analytical base (balanced reference scenario, 32 regions)."""
    return pd.read_csv(base / "data" / "mcdm_v2" / "base_mcdm_v2.csv", index_col=0,
                       encoding="utf-8-sig")


def canonical_anchors(b: pd.DataFrame, q_lo=0.05, q_hi=0.95):
    """Anchors exactly as in tools/mcdm_v2_final.py (pandas linear quantiles on the
    balanced-scenario rates and on float vulnerability)."""
    return (float(b["NoCollectionRate"].quantile(q_lo)), float(b["NoCollectionRate"].quantile(q_hi)),
            float(b["Vulnerability"].quantile(q_lo)), float(b["Vulnerability"].quantile(q_hi)))


def canonical_spec(b: pd.DataFrame, wn=Fraction(1, 2), q_lo=0.05, q_hi=0.95) -> ScoreSpec:
    a, bb, c, d = canonical_anchors(b, q_lo, q_hi)
    wn = Fraction(wn)
    return ScoreSpec(Fraction(a), Fraction(bb), Fraction(c), Fraction(d), wn, 1 - wn)


def float_tcus(rate, vul, anchors, wn=0.5):
    a, b, c, d = anchors
    return wn * np.clip((rate - a) / (b - a), 0, 1) + (1 - wn) * np.clip((vul - c) / (d - c), 0, 1)
