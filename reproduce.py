"""Command-line interface: verification, data preparation and experiments.

Commands
  verify        check the SHA-256 of the frozen data and configuration snapshot (no computation);
                files that are not distributed publicly (provenance/not_distributed.json) are listed apart
  fetch         download the official IBGE inputs (about 206 MB) and check them against the snapshot
  prepare       re-run the public census reconciliation step on the fetched files and compare its
                outputs with the distributed ones (needs 'fetch')
  certify       exact certification, independent verification, suppression-hypothesis sensitivity
  baseline      baselines B0-B5 on the real data (also writes the ablation tables)
  ablation      same script as 'baseline'
  masking       masking benchmark (resumable; --seeds 0-29, --workers N) and its statistical analysis
  robustness    vulnerability inputs, weights, normalisation, joint uncertainty, sampler diagnostics
  scalability   runtime, memory, solver calls, scaling, transfer test (Recife)
  figures       figures (PDF and 300-dpi PNG) and tables (CSV, LaTeX, Markdown)
  tables        same script as 'figures'
  all           certify, baseline, masking, robustness, scalability, figures
  status        list the experiments, their expected outputs and completeness

Every run is recorded in results/run_registry.jsonl (command, start/end, status, seeds and
configuration, exit code). Steps have wall-clock limits and refuse to start when available
memory is below --min-free-gb. A step whose outputs are missing is reported as INCOMPLETE by
'status'; partial runs are never marked complete.

Public package: the inputs marked 'restricted' in provenance/not_distributed.json and the
constructor tcus.model.build_feasible_set are withheld (disclosure control). The steps that need
them (certify, baseline, robustness, scalability, figures) therefore stop with an explicit message;
their outputs are distributed and checked by the result-integrity tests. 'masking' needs only the
fetched IBGE tables.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable
REG = ROOT / "results" / "run_registry.jsonl"
PREVIOUS = ROOT / "data" / "external" / "previous_analysis_results"   # optional: results of the earlier (pre-correction) analysis

STEPS = {
    "certify": [(["experiments/certification/certify_dominance.py"], 3600),
                (["experiments/certification/independent_verification.py", str(PREVIOUS)], 3600),
                (["experiments/certification/hypothesis_sensitivity.py"], 7200),
                (["experiments/certification/assemble_certificates.py", str(PREVIOUS)], 1800),
                (["experiments/certification/pairwise_classification.py"], 600)],
    "baseline": [(["experiments/baselines/real_data_baselines_ablation.py"], 1800)],
    "masking": [(["experiments/baselines/masking_benchmark.py", "--seeds", "{seeds}", "--workers", "{workers}"], 86400),
                (["experiments/baselines/analyze_masking.py"], 1800)],
    "robustness": [(["experiments/robustness/fetch_official_inputs.py"], 1800),
                   (["experiments/robustness/robustness.py"], 7200),
                   (["experiments/robustness/sampling_diagnostics.py"], 3600),
                   (["experiments/robustness/compile_topk.py"], 600)],
    "scalability": [(["experiments/scalability/scalability.py"], 14400)],
    "figures": [(["experiments/figures/make_figures_tables.py"], 1800)],
}
STEPS["ablation"] = STEPS["baseline"]
STEPS["tables"] = STEPS["figures"]
EXPECTED = {
    "certify": ["results/certification/summary.json", "results/certification/dominance_certificates_raw.csv", "results/certification/certification_run.json",
                "results/certification/independent_verification_run.json", "results/certification/assembly_run.json",
                "results/certification/dominance_certificates.csv", "results/certification/rank_certificates.csv",
                "results/certification/pairwise_classification.csv", "results/certification/directed_comparison_summary.csv",
                "results/certification/independent_verification.csv", "results/certification/suppression_hypothesis_sensitivity.csv"],
    "baseline": ["results/baselines/baseline_results.csv", "results/baselines/ablation_results.csv"],
    "masking": ["results/baselines/masking_validation.csv", "results/baselines/statistical_tests.csv", "results/baselines/masking_hypotheses_H1_H2.json"],
    "robustness": ["results/robustness/vulnerability_comparison.csv", "results/robustness/weight_sensitivity.csv", "results/robustness/joint_uncertainty.csv",
                   "results/robustness/sampling_diagnostics.csv", "results/robustness/robust_topk_analysis.csv"],
    "scalability": ["results/scalability/runtime_benchmark.csv", "results/scalability/scalability_summary.csv", "results/scalability/solver_calls.csv"],
    "figures": ["results/figure_manifest.csv", "results/table_manifest.csv"],
}


def log(rec):
    REG.parent.mkdir(parents=True, exist_ok=True)
    with open(REG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def free_gb():
    try:
        import psutil
        return psutil.virtual_memory().available / 2**30
    except Exception:
        return float("inf")


def run_step(cmd, limit, args):
    cmd = [c.replace("{seeds}", args.seeds).replace("{workers}", str(args.workers)) for c in cmd]
    if free_gb() < args.min_free_gb:
        raise SystemExit(f"refusing to start {cmd[0]}: available memory {free_gb():.1f} GB < {args.min_free_gb} GB")
    rec = {"script": cmd[0], "args": cmd[1:], "start_utc": datetime.now(timezone.utc).isoformat(), "time_limit_s": limit}
    t = time.perf_counter()
    try:
        r = subprocess.run([PY, *cmd], cwd=ROOT, timeout=limit)
        rec.update({"exit_code": r.returncode, "status": "completed" if r.returncode == 0 else "failed"})
    except subprocess.TimeoutExpired:
        rec.update({"exit_code": None, "status": "timeout (incomplete)"})
    rec["wall_time_s"] = round(time.perf_counter() - t, 1)
    log(rec)
    if rec["status"] != "completed":
        raise SystemExit(f"{cmd[0]}: {rec['status']}")


def verify():
    manifest = json.loads((ROOT / "provenance/snapshot_sha256.json").read_text())
    nd_path = ROOT / "provenance/not_distributed.json"
    nd_all = json.loads(nd_path.read_text(encoding="utf-8")) if nd_path.exists() else {}
    nd, variants = nd_all.get("files", {}), nd_all.get("distributed_variants", {})
    absent = [p for p in manifest if not (ROOT / p).is_file() and p in nd]
    sha = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in manifest if (ROOT / p).is_file()}
    variant = [p for p in manifest if p in variants and sha.get(p) == variants[p]["sha256"]]
    bad = [p for p, h in manifest.items() if p not in absent and p not in variant and sha.get(p) != h]
    by = {}
    for p in absent:
        by.setdefault(nd[p]["regenerated_by"], []).append(p)
    print(f"Snapshot: {len(manifest) - len(bad) - len(absent) - len(variant)}/{len(manifest)} files verified.")
    for p in variant:
        print(f"  public variant (documented in provenance/not_distributed.json): {p}")
    hint = {"fetch": "obtain with 'reproduce.py fetch'", "restricted": "restricted, not regenerable with the public package",
            "not needed": "not needed by the code", "prepare": "regenerate with 'reproduce.py prepare'"}
    for k, ps in by.items():
        print(f"  not distributed ({len(ps)}, {hint.get(k, k)}): {ps}")
    restricted = [p for p, v in nd.items() if v["regenerated_by"] == "restricted" and p not in manifest]
    if restricted:
        print(f"  restricted, not distributed; hashes kept by the authors ({len(restricted)}, disclosure control): {restricted}")
    if bad:
        print(f"  MISSING/CHANGED: {bad}")
    return not bad


def status():
    short = None
    p2 = ROOT / "results/baselines/masking_hypotheses_H1_H2.json"
    if p2.exists():
        d = json.loads(p2.read_text())
        seeds = {(x["mechanism"], x["level"]): x["n_seeds"] for x in d.get("seeds_per_configuration", [])}
        short = {f"{m}@{l}": v for (m, l), v in seeds.items() if v < 30}
        infeasible = set(d.get("infeasible_configurations", []))   # structurally impossible, recorded as such
        expected = 16 - len(infeasible)
        if len(seeds) < expected:
            short["missing configurations"] = expected - len(seeds)
        if d.get("runs_with_errors"):
            short["unresolved errors"] = d["runs_with_errors"]
    for k, outs in EXPECTED.items():
        miss = [o for o in outs if not (ROOT / o).exists()]
        if k == "masking" and short:
            miss.append(f"30 seeds per configuration (short: {short})")
        print(f"{k:12s} {'COMPLETE' if not miss else 'INCOMPLETE'}" + (f"  missing: {', '.join(miss)}" if miss else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["verify", "fetch", "prepare", "status", "all", *STEPS])
    ap.add_argument("--seeds", default="0-29")
    ap.add_argument("--workers", type=int, default=6); ap.add_argument("--min-free-gb", type=float, default=1.0)
    a = ap.parse_args()
    if a.command == "verify":
        sys.exit(0 if verify() else 1)
    if a.command == "fetch":
        sys.exit(subprocess.run([PY, "tools/fetch_ibge_inputs.py"], cwd=ROOT).returncode)
    if a.command == "prepare":
        sys.exit(subprocess.run([PY, "tools/prepare_local_inputs.py"], cwd=ROOT).returncode)
    if a.command == "status":
        status(); return
    nd_path = ROOT / "provenance/not_distributed.json"
    if nd_path.exists():
        nd = json.loads(nd_path.read_text(encoding="utf-8")).get("files", {})
        missing = [p for p, v in nd.items() if v["regenerated_by"] == "restricted" and not (ROOT / p).exists()]
        if missing:
            print(f"NOTE: {len(missing)} restricted inputs are not distributed in this package "
                  f"(provenance/not_distributed.json); steps that read them stop with an explicit message.", flush=True)
    seq = ["certify", "baseline", "masking", "robustness", "scalability", "figures"] if a.command == "all" else [a.command]
    for c in seq:
        print(f"== {c}", flush=True)
        for cmd, limit in STEPS[c]:
            run_step(cmd, limit, a)
    status()


if __name__ == "__main__":
    main()
