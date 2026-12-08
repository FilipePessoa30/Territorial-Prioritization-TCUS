"""Engineering example: exact certification on a small ARTIFICIAL instance.

This script exercises the certification method of `src/tcus` end to end without
any census input. The instance is generated from a fixed seed; it is not census
data, it is not a result of the article and it must not be cited as one.

What it shows:
  * the admissible set (integer cell values between lower and upper bounds,
    coupled by row residuals and category totals);
  * exact rate extremes per region (Dinkelbach, rational arithmetic);
  * the classification of every ordered pair of regions
    (dominance / equality / incomparability) and exact rank intervals;
  * a brute-force check of every classification against full enumeration
    of the admissible set (possible only because the instance is tiny).

Usage (from the repository root):
    python examples/synthetic_certification.py [--seed N]
"""
import argparse
import itertools
import sys
from fractions import Fraction as F
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tcus.certify import Certifier, ScoreSpec  # noqa: E402
from tcus.model import CATS, FeasibleSet  # noqa: E402


def artificial_instance(seed: int, n_rows: int = 5, regions=(1, 2, 3)) -> FeasibleSet:
    """Random small coupled instance (artificial; same generator family as the unit tests)."""
    rng = np.random.default_rng(seed)
    L, U, K, RI, RA = [], [], [], [], []
    row_ra = [regions[i % len(regions)] for i in range(n_rows)]
    for s in range(n_rows):
        for k in sorted(rng.choice(4, size=int(rng.integers(1, 4)), replace=False)):
            lo = int(rng.integers(0, 2))
            L.append(lo); U.append(lo + int(rng.integers(0, 3))); K.append(int(k)); RI.append(s); RA.append(row_ra[s])
    L, U, K, RI = map(np.array, (L, U, K, RI))
    x = np.array([int(rng.integers(lo, up + 1)) for lo, up in zip(L, U)])   # a feasible point fixes the totals
    R = np.bincount(K, weights=x, minlength=6).astype(np.int64)
    rres = (np.bincount(RI, weights=x, minlength=n_rows) + rng.integers(0, 2, n_rows)).astype(np.int64)
    pub = pd.DataFrame({c: rng.integers(5, 40, len(regions)) for c in CATS}, index=list(regions))
    pub["Buried"] = rng.integers(0, 3, len(regions)); pub["Burned"] = rng.integers(0, 3, len(regions))
    return FeasibleSet(L=L.astype(np.int64), U=U.astype(np.int64), kcat=K.astype(np.int64), rowi=RI.astype(np.int64),
                       rres=rres, R=R, ra=np.array(RA, np.int64), regions=list(regions), pub=pub.astype(np.int64))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=22)
    seed = ap.parse_args().seed
    fs = artificial_instance(seed)
    pts = [np.array(x, np.int64) for x in itertools.product(*[range(int(lo), int(up) + 1) for lo, up in zip(fs.L, fs.U)])
           if fs.check(np.array(x, np.int64))]
    if not pts:
        print(f"seed {seed}: the artificial instance is infeasible; choose another seed")
        return 1
    R = fs.regions
    vul = {1: F(40, 100), 2: F(42, 100), 3: F(44, 100)}       # artificial vulnerability values
    spec = ScoreSpec(F(0), F(1), F(1, 5), F(3, 5))             # artificial rate and vulnerability anchors
    cert = Certifier(fs, R, vul, spec)

    print("ARTIFICIAL INSTANCE (engineering example, not census data)")
    print(f"seed={seed}: {len(fs.L)} unknown cells, {len(R)} regions, {len(pts)} admissible integer allocations\n")
    print("Exact no-collection rate extremes:")
    for r in R:
        e = cert.rate_extremes(r)
        print(f"  region {r}: [{e['min']}, {e['max']}]  ({float(e['min']):.4f} .. {float(e['max']):.4f})")

    scores = []
    for x in pts:
        N, H, _ = fs.region_totals(x)
        scores.append([spec.score(F(int(N[k]), int(H[k])), vul[r]) for k, r in enumerate(R)])
    ok = True
    print("\nOrdered pairs (certified class / check against enumeration):")
    for d in cert.dominance_table():
        i, j = R.index(d["a"]), R.index(d["b"])
        ge = all(s[i] >= s[j] for s in scores); gt = any(s[i] > s[j] for s in scores)
        le = all(s[i] <= s[j] for s in scores)
        got = d["classification"]
        # same criteria as tests/method/test_exact_certification.py
        agree = (not got.startswith("inconclusive")
                 and (got == "dominance_certified") == (ge and gt)
                 and (got == "equality_certified") == (ge and le)
                 and (got != "incomparability_by_feasible_reversal"
                      or (any(s[i] > s[j] for s in scores) and any(s[j] > s[i] for s in scores))))
        ok &= agree
        print(f"  {d['a']} vs {d['b']}: {got:40s} {'agrees' if agree else 'DISAGREES'}")
    print("\nExact rank intervals:")
    for row in cert.rank_intervals():
        print(f"  region {row['region']}: ranks {row['best_rank_bound']}..{row['worst_rank_bound']}")
    print("\nAll classifications agree with full enumeration." if ok else "\nDISAGREEMENT FOUND")
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
