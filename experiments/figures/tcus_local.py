"""Helper for the figure script: TCUS point ranks on the balanced scenario for a grid of weights."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def point_ranks(weights):
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from tcus.data import canonical_anchors, load_base, load_ips
    b = load_base(ROOT); ips = load_ips(ROOT)
    a, bb, c, d = canonical_anchors(b)
    rate = (b["NoCollection"] / b["HH_occupied"]).to_numpy()
    vul = np.array([float(ips.loc[r, "vul_exact"]) for r in b.index])
    g = np.clip((rate - a) / (bb - a), 0, 1); h = np.clip((vul - c) / (d - c), 0, 1)
    out = {r: [] for r in b.index}
    for w in weights:
        s = w * g + (1 - w) * h
        rk = np.array([1 + (s > v + 1e-12).sum() for v in s])
        for k, r in enumerate(b.index):
            out[r].append(rk[k])
    return {r: np.array(v) for r, v in out.items()}
