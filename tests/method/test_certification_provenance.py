"""Regression tests for the input/output architecture of the certification stage.

Scenarios (numbering of the engineering fix report):
  1 no earlier raw file              2 outdated raw file               3 regeneration after a run
  4 raw and enriched files together  5 missing input                   6 incompatible schema
  7 duplicated identifiers           8 diagnostics from another run     9 interruption while writing
 10 two runs with identical inputs  11 frozen results preserved (distributed files)
The synthetic tests use the same writer/reader functions as the scripts (tcus.provenance).
Scenarios 2 and 10 are also run with the real scripts in test_certification_pipeline_e2e.py.
"""
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from tcus import provenance as pv  # noqa: E402

REGIONS = [1, 2, 3]
SETTINGS = ["fixed_vulnerability", "vulnerability_box_0.005"]


# ----------------------------------------------------------------------------- synthetic run
def raw_table(flip=None):
    rows = []
    for s in SETTINGS:
        for a in REGIONS:
            for b in REGIONS:
                if a == b:
                    continue
                cls = "dominance_certified" if a < b else "nondominance_demonstrated_by_witness"
                if flip == (s, a, b):
                    cls = "incomparability_by_feasible_reversal"
                rows.append({"comparison_id": f"{s[:5]}:{a}>{b}", "a": a, "b": b, "classification": cls,
                             "reversal_exists": a > b, "reversal_evidence": "exact_marginal_rate_bounds",
                             "strict_witness_exists": True, "strict_evidence": f"witness:rate_min_RA{a}",
                             "setting": s, "a_name": f"R{a}", "b_name": f"R{b}",
                             "arithmetic": "exact rational", "problem_type": "LP"})
    return pd.DataFrame(rows, columns=pv.RAW_COLUMNS)


def diag_table(regions=REGIONS, timing=0.1):
    rows = [{"problem": p, "region": r, "iterations": 2, "sense": p[5:], "value": "0", "value_float": 0.0,
             "dual_bound": "0", "dual_bound_float": 0.0, "abs_gap": 0.0, "denominator": 1,
             "certified_optimal": True, "solver_status": "highs_status_0", "solver_time_s": timing}
            for r in regions for p in ("rate_min", "rate_max")]
    return pd.DataFrame(rows, columns=pv.DIAGNOSTICS_COLUMNS)


def certify(out, raw=None, diag=None):
    """What certify_dominance.py does with its tables: atomic writes, then the manifest."""
    out.mkdir(parents=True, exist_ok=True)
    pv.atomic_to_csv(raw_table() if raw is None else raw, out / pv.RAW_CERTIFICATES, index=False)
    pv.atomic_to_csv(diag_table() if diag is None else diag, out / pv.DIAGNOSTICS, index=False)
    pv.atomic_write_text(out / "summary.json", "{}\n")
    return pv.write_manifest(out, pv.CERTIFICATION_MANIFEST, "test", [pv.RAW_CERTIFICATES, pv.DIAGNOSTICS, "summary.json"],
                             extra={"settings": SETTINGS, "regions": REGIONS})


def assemble(out):
    """Minimal stand-in for assemble_certificates.py: raw -> enriched, through the validated reader."""
    raw, _, m = pv.load_certification(out)
    enr = pd.DataFrame({c: raw[c] if c in raw else "x" for c in pv.ENRICHED_COLUMNS})
    enr["final_classification"] = raw["classification"]
    pv.atomic_to_csv(enr, out / pv.ENRICHED_CERTIFICATES, index=False)
    pv.write_manifest(out, pv.ASSEMBLY_MANIFEST, "test", [pv.ENRICHED_CERTIFICATES], upstream={"certification": m["run_id"]})
    return enr


# ----------------------------------------------------------------------------- 1-3
def test_01_no_previous_raw(tmp_path):
    certify(tmp_path)
    raw, diag, m = pv.load_certification(tmp_path)
    assert len(raw) == 2 * 3 * 2 and m["files"][pv.RAW_CERTIFICATES]["rows"] == 12


def test_02_outdated_raw_is_rejected(tmp_path):
    certify(tmp_path)
    stale = raw_table(flip=(SETTINGS[0], 1, 2))
    stale.to_csv(tmp_path / pv.RAW_CERTIFICATES, index=False)      # an old raw file left in place
    with pytest.raises(pv.ProvenanceError, match="does not match"):
        pv.load_certification(tmp_path)


def test_03_regeneration_replaces_previous_run(tmp_path):
    m1 = certify(tmp_path, raw=raw_table(flip=(SETTINGS[0], 1, 2)))
    m2 = certify(tmp_path)                                           # new run with different results
    raw, _, m = pv.load_certification(tmp_path)
    assert m["run_id"] == m2["run_id"] != m1["run_id"]
    assert (raw.classification != "incomparability_by_feasible_reversal").all()


# ----------------------------------------------------------------------------- 4-5
def test_04_raw_and_enriched_together_reader_uses_raw_only(tmp_path):
    certify(tmp_path)
    assemble(tmp_path)
    # an enriched file with other content must not influence the raw reader ...
    e = pd.read_csv(tmp_path / pv.ENRICHED_CERTIFICATES); e["final_classification"] = "equality_certified"
    e.to_csv(tmp_path / pv.ENRICHED_CERTIFICATES, index=False)
    raw, _, _ = pv.load_certification(tmp_path)
    assert (raw.classification != "equality_certified").all()
    # ... and the modified enriched file itself is rejected by its own reader
    with pytest.raises(pv.ProvenanceError, match="does not match"):
        pv.load_enriched(tmp_path)


def test_05_missing_inputs_stop_without_fallback(tmp_path):
    with pytest.raises(pv.ProvenanceError, match="missing"):
        pv.load_certification(tmp_path)                              # no manifest
    certify(tmp_path)
    assemble(tmp_path)
    (tmp_path / pv.RAW_CERTIFICATES).unlink()                        # enriched exists, raw does not
    with pytest.raises(pv.ProvenanceError, match="missing"):
        pv.load_certification(tmp_path)


# ----------------------------------------------------------------------------- 6-8
def test_06_incompatible_schema(tmp_path):
    certify(tmp_path, raw=raw_table().drop(columns=["strict_evidence"]))
    with pytest.raises(pv.ProvenanceError, match="incompatible schema"):
        pv.load_certification(tmp_path)


def test_07_duplicated_identifiers(tmp_path):
    r = raw_table(); r.loc[1, "comparison_id"] = r.loc[0, "comparison_id"]
    certify(tmp_path, raw=r)
    with pytest.raises(pv.ProvenanceError, match="duplicated"):
        pv.load_certification(tmp_path)


def test_07b_unexpected_record_count(tmp_path):
    certify(tmp_path, raw=raw_table().iloc[:-1])
    with pytest.raises(pv.ProvenanceError, match="directed comparisons"):
        pv.load_certification(tmp_path)


def test_08_diagnostics_from_another_run(tmp_path):
    certify(tmp_path)
    diag_table(timing=9.9).to_csv(tmp_path / pv.DIAGNOSTICS, index=False)   # diagnostics of another run
    with pytest.raises(pv.ProvenanceError, match="does not match"):
        pv.load_certification(tmp_path)
    certify(tmp_path, diag=diag_table(regions=[1, 2]))                  # consistent manifest, other configuration
    with pytest.raises(pv.ProvenanceError, match="different runs"):
        pv.load_certification(tmp_path)


def test_08b_verification_and_assembly_from_another_run(tmp_path):
    m1 = certify(tmp_path)
    pd.DataFrame({"x": [1]}).to_csv(tmp_path / "independent_verification_bounds.csv", index=False)
    pd.DataFrame({"x": [1]}).to_csv(tmp_path / "independent_verification_samples.csv", index=False)
    pv.write_manifest(tmp_path, pv.VERIFICATION_MANIFEST, "test",
                      ["independent_verification_bounds.csv", "independent_verification_samples.csv"],
                      upstream={"certification": m1["run_id"]})
    assemble(tmp_path)
    pv.load_verification(tmp_path, m1["run_id"]); pv.load_enriched(tmp_path)
    m2 = certify(tmp_path, raw=raw_table(flip=(SETTINGS[1], 3, 1)))  # re-certified, later steps not re-run
    with pytest.raises(pv.ProvenanceError, match="not the current"):
        pv.load_verification(tmp_path, m2["run_id"])
    with pytest.raises(pv.ProvenanceError, match="assembled from certification run"):
        pv.load_enriched(tmp_path)


# ----------------------------------------------------------------------------- 9-10
def test_09_interruption_while_writing(tmp_path, monkeypatch):
    certify(tmp_path)
    before = (tmp_path / pv.RAW_CERTIFICATES).read_bytes()
    # (a) failure inside a write: the target keeps its previous content, no temporary file remains
    def boom(self, *a, **k):
        Path(a[0]).write_text("partial")
        raise OSError("disk full")
    monkeypatch.setattr(pd.DataFrame, "to_csv", boom)
    with pytest.raises(OSError):
        pv.atomic_to_csv(raw_table(flip=(SETTINGS[0], 1, 3)), tmp_path / pv.RAW_CERTIFICATES, index=False)
    monkeypatch.undo()
    assert (tmp_path / pv.RAW_CERTIFICATES).read_bytes() == before
    assert not [p for p in tmp_path.iterdir() if ".tmp-" in p.name]
    pv.load_certification(tmp_path)                                    # previous run still intact
    # (b) run stopped between two files: raw replaced, manifest not yet written
    pv.atomic_to_csv(raw_table(flip=(SETTINGS[0], 1, 3)), tmp_path / pv.RAW_CERTIFICATES, index=False)
    with pytest.raises(pv.ProvenanceError, match="interrupted"):
        pv.load_certification(tmp_path)


def test_10_two_runs_with_identical_inputs(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    ma, mb = certify(a), certify(b)
    assemble(a); assemble(b)
    assert ma["run_id"] == mb["run_id"]
    for name in (pv.RAW_CERTIFICATES, pv.DIAGNOSTICS, pv.ENRICHED_CERTIFICATES):
        assert (a / name).read_bytes() == (b / name).read_bytes()


# ----------------------------------------------------------------------------- 11
P1_FROZEN = ROOT / "provenance" / "certification_results_sha256.json"


def _norm_sha(p):
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def test_11_frozen_p1_results_preserved_and_chain_valid():
    ref = json.loads(P1_FROZEN.read_text(encoding="utf-8"))
    changed = [f for f, h in ref["files"].items() if _norm_sha(ROOT / f) != h]
    assert not changed, f"certification results differ from the frozen run: {changed}"
    enr, m = pv.load_enriched(ROOT / "results" / "certification")              # manifests match the distributed files
    fixed = enr[enr.setting == "fixed_vulnerability"]
    assert (fixed.final_classification == "dominance_certified").sum() == 488
    assert (fixed.final_classification == "equality_certified").sum() == 2          # 1 unordered pair
    assert (fixed.final_classification == "incomparability_by_feasible_reversal").sum() == 14   # 7 pairs


def test_12_line_endings_do_not_change_provenance(tmp_path):
    """A checkout that converts LF to CRLF (or back) keeps the manifests valid;
    any change of content is still detected."""
    certify(tmp_path)
    assemble(tmp_path)
    for f in tmp_path.iterdir():
        if f.suffix in (".csv", ".json"):
            b = f.read_bytes().replace(b"\r\n", b"\n")
            f.write_bytes(b.replace(b"\n", b"\r\n"))
    pv.load_enriched(tmp_path)
    raw = tmp_path / pv.RAW_CERTIFICATES
    raw.write_bytes(raw.read_bytes().replace(b"dominance", b"incomparability", 1))
    with pytest.raises(pv.ProvenanceError):
        pv.load_enriched(tmp_path)
