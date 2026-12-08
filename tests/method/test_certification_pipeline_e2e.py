"""End-to-end regression test of the certification stage with the real scripts.

Scenario 2 (outdated raw file) and scenario 10 (repeated run) of the engineering fix, run on a
temporary copy of the repository. Needs the restricted inputs (complete repository only) and
takes several minutes, so it runs only with TCUS_RUN_SLOW=1. It does not import the new
provenance module, so the same file can be run against the original implementation, where
it fails.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]

RESTRICTED = ["data/census_v2/suppression_model.npz", "data/mcdm_v2/base_mcdm_v2.csv"]


@pytest.mark.skipif(os.environ.get("TCUS_RUN_SLOW") != "1", reason="end-to-end certification run (several minutes); set TCUS_RUN_SLOW=1")
def test_pipeline_ignores_stale_raw(tmp_path):
    """A raw certificate file from an earlier run must not be used after the certifier runs again.

    Fails with the original implementation (assemble_certificates.py preferred an existing
    dominance_certificates_raw.csv to the certifier's new output); passes after the fix."""
    if any(not (ROOT / p).exists() for p in RESTRICTED):
        pytest.skip("restricted inputs not available (public package)")
    ws = tmp_path / "ws"
    shutil.copytree(ROOT, ws, ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", ".pytest_cache",
                                                             "reports", "paper"))
    p1 = ws / "results" / "certification"
    frozen = pd.read_csv(ROOT / "results" / "certification" / "dominance_certificates.csv")
    stale = pd.read_csv(ROOT / "results" / "certification" / "dominance_certificates_raw.csv")
    k = stale.index[stale.classification == "dominance_certified"][0]
    stale.loc[k, "classification"] = "incomparability_by_feasible_reversal"       # marker of the old run
    stale.to_csv(p1 / "dominance_certificates_raw.csv", index=False)
    for script in ("certify_dominance.py", "independent_verification.py", "assemble_certificates.py"):
        r = subprocess.run([sys.executable, str(ws / "experiments" / "certification" / script)], cwd=ws, capture_output=True, text=True)
        assert r.returncode == 0, f"{script} failed:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}"
    new = pd.read_csv(p1 / "dominance_certificates.csv")
    assert list(new.final_classification) == list(frozen.final_classification), "stale raw certificates were used"
    first = (p1 / "dominance_certificates.csv").read_bytes()
    r = subprocess.run([sys.executable, str(ws / "experiments" / "certification" / "assemble_certificates.py")], cwd=ws,
                       capture_output=True, text=True)
    assert r.returncode == 0 and (p1 / "dominance_certificates.csv").read_bytes() == first   # scenario 10, real script
