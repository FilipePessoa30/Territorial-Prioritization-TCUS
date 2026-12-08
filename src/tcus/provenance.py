"""Provenance and atomic writing for the certification outputs.

The certification stage has three producers that hand files to each other:

    certify_dominance.py          -> dominance_certificates_raw.csv, solver_diagnostics.csv,
                                     rank_certificates.csv, region_exact_bounds.csv, summary.json
                                     + certification_run.json (manifest, written last)
    independent_verification.py   -> independent_verification_bounds.csv, independent_verification_samples.csv
                                     + independent_verification_run.json
    assemble_certificates.py      -> dominance_certificates.csv (enriched), dominance_comparison.csv,
                                     independent_verification.csv + assembly_run.json

Every manifest records the SHA-256 and row count of the files it vouches for and the run
identifier of the manifest it consumed. The run identifier is derived from the content of
the files (not from a timestamp), so a consumer can tell whether its inputs come from the
same run. Each file is written to a temporary name and moved into place with os.replace;
the manifest is written last, so an interrupted run leaves a manifest that no longer
matches the files and is rejected by the next consumer.

A consumer never falls back to another file: when an input is missing, has the wrong
schema, duplicated identifiers, an unexpected number of records, or does not match the
manifest, it stops with ProvenanceError and a message naming the file and the step to re-run.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

SCHEMA_VERSION = 1

CERTIFICATION_MANIFEST = "certification_run.json"
VERIFICATION_MANIFEST = "independent_verification_run.json"
ASSEMBLY_MANIFEST = "assembly_run.json"

RAW_CERTIFICATES = "dominance_certificates_raw.csv"
ENRICHED_CERTIFICATES = "dominance_certificates.csv"
DIAGNOSTICS = "solver_diagnostics.csv"

RAW_COLUMNS = ["comparison_id", "a", "b", "classification", "reversal_exists", "reversal_evidence",
               "strict_witness_exists", "strict_evidence", "setting", "a_name", "b_name", "arithmetic", "problem_type"]
DIAGNOSTICS_COLUMNS = ["problem", "region", "iterations", "sense", "value", "value_float", "dual_bound",
                       "dual_bound_float", "abs_gap", "denominator", "certified_optimal", "solver_status", "solver_time_s"]
ENRICHED_COLUMNS = ["comparison_id", "setting", "a", "a_name", "b", "b_name", "question", "problem_type", "solver",
                    "solver_status", "pair_lp_primal_value", "pair_lp_dual_bound", "pair_lp_abs_gap",
                    "rate_extreme_certificates_valid", "tolerance", "reversal_evidence_method",
                    "strictness_evidence_method", "independent_check_10000_samples", "independent_check_consistent",
                    "final_classification"]


class ProvenanceError(RuntimeError):
    """An input of a certification step is missing, inconsistent or from another run."""


# ----------------------------------------------------------------------------- writing
TEXT_SUFFIXES = {".csv", ".json", ".md", ".txt", ".tex"}


def sha256_file(path: Path) -> str:
    """SHA-256 of the file; for text files, of the content with CRLF line endings read as LF.

    Line endings change between platforms and git checkouts (the public repository stores text
    files with LF); the content, which is what provenance is about, does not."""
    b = Path(path).read_bytes()
    if Path(path).suffix.lower() in TEXT_SUFFIXES:
        b = b.replace(b"\r\n", b"\n")
    return hashlib.sha256(b).hexdigest()


def _tmp(path: Path) -> Path:
    return path.with_name(f".{path.name}.tmp-{os.getpid()}")


def atomic_to_csv(df: pd.DataFrame, path: Path, **kw) -> None:
    """df.to_csv(path, **kw), through a temporary file and os.replace (same bytes as a direct write)."""
    path = Path(path); tmp = _tmp(path)
    try:
        df.to_csv(tmp, **kw)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    path = Path(path); tmp = _tmp(path)
    try:
        tmp.write_text(text, encoding=encoding)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _describe(out: Path, names) -> dict:
    files = {}
    for name in names:
        p = Path(out) / name
        rows = None
        if p.suffix == ".csv":
            rows = int(len(pd.read_csv(p)))
        files[name] = {"sha256": sha256_file(p), "rows": rows}
    return files


def run_id_of(files: dict, upstream: dict | None = None) -> str:
    """Content-derived run identifier: hash of the file hashes and of the upstream run ids."""
    payload = json.dumps({"files": {k: v["sha256"] for k, v in sorted(files.items())},
                          "upstream": dict(sorted((upstream or {}).items()))}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def write_manifest(out: Path, manifest_name: str, producer: str, file_names, upstream: dict | None = None,
                   extra: dict | None = None) -> dict:
    """Write the manifest of a step after its files are in place (last write of the step)."""
    files = _describe(out, file_names)
    m = {"schema_version": SCHEMA_VERSION, "producer": producer,
         "run_id": run_id_of(files, upstream), "upstream_run_ids": upstream or {},
         "files": files, "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    m.update(extra or {})
    atomic_write_text(Path(out) / manifest_name, json.dumps(m, indent=1, sort_keys=False) + "\n")
    return m


# ----------------------------------------------------------------------------- reading
def _load_manifest(out: Path, name: str, rerun: str) -> dict:
    p = Path(out) / name
    if not p.is_file():
        raise ProvenanceError(f"{p} is missing; run {rerun} first")
    try:
        m = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ProvenanceError(f"{p} is not valid JSON ({e}); run {rerun} again") from e
    if m.get("schema_version") != SCHEMA_VERSION:
        raise ProvenanceError(f"{p}: schema_version {m.get('schema_version')} (expected {SCHEMA_VERSION}); run {rerun} again")
    return m


def _check_file(out: Path, m: dict, name: str, manifest_name: str, rerun: str) -> Path:
    p = Path(out) / name
    if name not in m.get("files", {}):
        raise ProvenanceError(f"{manifest_name} does not list {name}; run {rerun} again")
    if not p.is_file():
        raise ProvenanceError(f"{p} is missing; run {rerun} again")
    if sha256_file(p) != m["files"][name]["sha256"]:
        raise ProvenanceError(f"{p} does not match {manifest_name} (run {m.get('run_id')}): the file is outdated, "
                              f"comes from another run, or the run was interrupted; run {rerun} again")
    return p


def check_listed_file(out: Path, manifest: dict, name: str, manifest_name: str, rerun: str) -> Path:
    """Public form of the per-file check: present, listed in the manifest, same SHA-256."""
    return _check_file(out, manifest, name, manifest_name, rerun)


def _check_schema(df: pd.DataFrame, expected, path: Path, exact: bool = True) -> None:
    cols = list(df.columns)
    if (exact and cols != list(expected)) or (not exact and not set(expected) <= set(cols)):
        missing = [c for c in expected if c not in cols]; extra = [c for c in cols if c not in expected]
        raise ProvenanceError(f"{path}: incompatible schema (missing {missing}, unexpected {extra if exact else []})")


def _check_pairs(df: pd.DataFrame, settings, regions, path: Path) -> None:
    if df["comparison_id"].duplicated().any():
        dup = df.loc[df["comparison_id"].duplicated(), "comparison_id"].unique()[:5].tolist()
        raise ProvenanceError(f"{path}: duplicated comparison identifiers {dup}")
    if df.duplicated(["setting", "a", "b"]).any():
        raise ProvenanceError(f"{path}: duplicated (setting, a, b) comparisons")
    if sorted(df["setting"].unique()) != sorted(settings):
        raise ProvenanceError(f"{path}: settings {sorted(df['setting'].unique())} differ from the run's {sorted(settings)}")
    n = len(regions); expected = n * (n - 1)
    want = {(a, b) for a in regions for b in regions if a != b}
    for s, g in df.groupby("setting"):
        if len(g) != expected or set(zip(g["a"].astype(int), g["b"].astype(int))) != want:
            raise ProvenanceError(f"{path}: setting {s} has {len(g)} directed comparisons; expected {expected} "
                                  f"(every ordered pair of the {n} regions)")


def load_certification(out: Path, rerun: str = "experiments/certification/certify_dominance.py"):
    """Raw certificates and solver diagnostics of the current certification run, validated.

    Returns (raw_certificates, diagnostics, manifest)."""
    out = Path(out)
    m = _load_manifest(out, CERTIFICATION_MANIFEST, rerun)
    raw_p = _check_file(out, m, RAW_CERTIFICATES, CERTIFICATION_MANIFEST, rerun)
    diag_p = _check_file(out, m, DIAGNOSTICS, CERTIFICATION_MANIFEST, rerun)
    raw = pd.read_csv(raw_p); diag = pd.read_csv(diag_p)
    _check_schema(raw, RAW_COLUMNS, raw_p)
    _check_schema(diag, DIAGNOSTICS_COLUMNS, diag_p)
    for name, df in ((RAW_CERTIFICATES, raw), (DIAGNOSTICS, diag)):
        if m["files"][name]["rows"] != len(df):
            raise ProvenanceError(f"{out / name}: {len(df)} rows, manifest says {m['files'][name]['rows']}")
    settings, regions = m.get("settings"), m.get("regions")
    if not settings or not regions:
        raise ProvenanceError(f"{out / CERTIFICATION_MANIFEST} lacks the run configuration (settings, regions); run {rerun} again")
    _check_pairs(raw, settings, [int(r) for r in regions], raw_p)
    # certificates vs diagnostics: every region has certified rate extremes; every LP-relaxation
    # evidence refers to a pair problem present in the diagnostics
    ext = diag[diag["problem"].isin(["rate_min", "rate_max"])]
    for prob in ("rate_min", "rate_max"):
        have = set(ext.loc[ext["problem"] == prob, "region"].dropna().astype(int))
        if have != {int(r) for r in regions}:
            raise ProvenanceError(f"{diag_p}: {prob} diagnostics cover regions {sorted(have)[:5]}..., not the run's "
                                  f"{len(regions)} regions; certificates and diagnostics come from different runs")
    ev = pd.concat([raw["reversal_evidence"], raw["strict_evidence"]]).astype(str)
    for e in ev[ev.str.startswith("exact_lp_relaxation")].unique():
        key = e.split(":", 1)[1] if ":" in e else e
        if key not in set(diag["problem"]):
            raise ProvenanceError(f"{raw_p}: evidence {e} has no matching problem in {diag_p}")
    return raw, diag, m


def load_verification(out: Path, certification_run_id: str,
                      rerun: str = "experiments/certification/independent_verification.py"):
    """Outputs of independent_verification.py, checked to come from the given certification run."""
    out = Path(out)
    m = _load_manifest(out, VERIFICATION_MANIFEST, rerun)
    if m.get("upstream_run_ids", {}).get("certification") != certification_run_id:
        raise ProvenanceError(f"{out / VERIFICATION_MANIFEST} refers to certification run "
                              f"{m.get('upstream_run_ids', {}).get('certification')}, not the current {certification_run_id}; "
                              f"run {rerun} again")
    files = {}
    for name in ("independent_verification_bounds.csv", "independent_verification_samples.csv"):
        files[name] = pd.read_csv(_check_file(out, m, name, VERIFICATION_MANIFEST, rerun))
    return files, m


def load_enriched(out: Path, rerun: str = "experiments/certification/assemble_certificates.py"):
    """Enriched certificates, checked against the assembly manifest and the current certification run."""
    out = Path(out)
    _, _, cert = load_certification(out)   # the certification run it refers to must itself be intact
    m = _load_manifest(out, ASSEMBLY_MANIFEST, rerun)
    if m.get("upstream_run_ids", {}).get("certification") != cert.get("run_id"):
        raise ProvenanceError(f"{out / ENRICHED_CERTIFICATES} was assembled from certification run "
                              f"{m.get('upstream_run_ids', {}).get('certification')}, but the current run is "
                              f"{cert.get('run_id')}; run {rerun} again")
    p = _check_file(out, m, ENRICHED_CERTIFICATES, ASSEMBLY_MANIFEST, rerun)
    df = pd.read_csv(p)
    _check_schema(df, ENRICHED_COLUMNS, p)
    _check_pairs(df, cert["settings"], [int(r) for r in cert["regions"]], p)
    return df, m
