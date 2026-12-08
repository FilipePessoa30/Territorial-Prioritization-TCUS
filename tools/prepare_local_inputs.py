"""Re-run, locally, the public part of the census pipeline and compare its outputs.

Requires the IBGE inputs (python reproduce.py fetch). The steps of the census and MCDM
data pipeline (PIPELINE below) run in a temporary copy of the repository, in order, and
stop before the first step whose script is not in the package. In the public package that is
tools/suppression_analysis_v2.py: it writes cell-level bounds of IBGE-suppressed cells
and is withheld for disclosure control (provenance/not_distributed.json,
restricted_components), so only the census reconciliation step (tools/build_census_v2.py)
runs and no cell-level suppression file is produced.

The regenerated files are compared with the distributed copies, ignoring line endings,
and listed in the report; the distributed copies are not modified. Files marked
'prepare' in provenance/not_distributed.json, if any, are copied back and compared with
the frozen snapshot.

Usage:  python tools/prepare_local_inputs.py [--report PATH] [--keep-workspace]
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from fetch_ibge_inputs import match_snapshot  # noqa: E402

IGNORE = shutil.ignore_patterns(".git", ".venv", "__pycache__", ".pytest_cache", "external", "results")
# data pipeline, in execution order; the second step is withheld (it writes cell-level suppression bounds)
PIPELINE = ["build_census_v2", "suppression_analysis_v2", "mcdm_v2", "mcdm_v2_final"]


def norm(b: bytes) -> bytes:
    return b.replace(b"\r\n", b"\n")


TIMESTAMP_KEYS = {"generated_utc", "extraction_timestamp_utc"}


def without_timestamps(path: Path):
    """Parsed JSON with top-level generation timestamps removed (they record when a file was made)."""
    d = json.loads(path.read_text(encoding="utf-8-sig"))
    return {k: v for k, v in d.items() if k not in TIMESTAMP_KEYS} if isinstance(d, dict) else d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report", type=Path, default=ROOT / "results" / "local_preparation_report.json")
    ap.add_argument("--keep-workspace", action="store_true")
    a = ap.parse_args()
    nd = json.loads((ROOT / "provenance" / "not_distributed.json").read_text(encoding="utf-8"))["files"]
    # the pipeline reads the fetched tables (.csv); the raw API responses are provenance only
    missing = [p for p, v in nd.items() if v["regenerated_by"] == "fetch" and p.endswith(".csv") and not (ROOT / p).exists()]
    if missing:
        raise SystemExit(f"IBGE inputs missing ({', '.join(missing)}); run 'python reproduce.py fetch' first")
    snap = json.loads((ROOT / "provenance" / "snapshot_sha256.json").read_text())
    steps = PIPELINE

    ws = Path(tempfile.mkdtemp(prefix="tcus_prepare_")) / "repo"
    shutil.copytree(ROOT, ws, ignore=IGNORE)
    before = {f: f.stat().st_mtime_ns for f in (ws / "data").rglob("*") if f.is_file()}
    run, not_run = [], []
    for step in steps:
        if not_run or not (ws / "tools" / f"{step}.py").exists():
            not_run.append(step)   # restricted step (not distributed) and every step after it
            continue
        print(f"running tools/{step}.py", flush=True)
        subprocess.run([sys.executable, str(ws / "tools" / f"{step}.py")], cwd=ws, check=True)
        run.append(step)
    if not_run:
        print(f"not run (restricted component not distributed, or depends on it): {not_run}", flush=True)

    report = {"workspace": "temporary copy of the repository", "pipeline_steps": steps,
              "steps_run": run, "steps_not_run_restricted": not_run,
              "copied_back": {}, "other_regenerated_files": {}}
    ok = True
    for rel, v in nd.items():
        if v["regenerated_by"] != "prepare":
            continue
        dst = ROOT / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ws / rel, dst)
        status = match_snapshot(dst, snap[rel])
        ok &= status.startswith("identical")
        report["copied_back"][rel] = status
        print(f"{rel}: {status}")

    for sub in ("data",):
        for f in sorted((ws / sub).rglob("*")):
            rel = f.relative_to(ws).as_posix()
            if not f.is_file() or rel in nd or before.get(f) == f.stat().st_mtime_ns:
                continue   # restricted, or not rewritten by the steps that ran
            orig = ROOT / rel
            if not orig.exists():
                status = "new file (not distributed)"
            elif norm(orig.read_bytes()) == norm(f.read_bytes()):
                status = "identical (line endings ignored)"
            elif f.suffix == ".json" and without_timestamps(orig) == without_timestamps(f):
                status = "identical except the generation timestamp"
            else:
                status = "differs (see docs/reproducibility.md for expected differences)"
            report["other_regenerated_files"][rel] = status
    a.report.parent.mkdir(parents=True, exist_ok=True)
    a.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    n_diff = sum(not s.startswith("identical") for s in report["other_regenerated_files"].values())
    print(f"other regenerated files: {len(report['other_regenerated_files'])} compared, {n_diff} not identical; report: {a.report}")
    if not a.keep_workspace:
        shutil.rmtree(ws.parent, ignore_errors=True)
    else:
        print(f"workspace kept at {ws}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
