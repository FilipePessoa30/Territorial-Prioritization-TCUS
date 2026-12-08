# Reproducibility guide

All commands run from the repository root, in the environment of `requirements-lock.txt` (Python 3.12).

- Each experiment step has a wall-clock limit (`STEPS` in `reproduce.py`).
- Each step is recorded in `results/run_registry.jsonl`.
- A step whose outputs are missing is reported as INCOMPLETE by `python reproduce.py status`.

The repository distinguishes four levels:

1. verification of the stored results;
2. the method on an artificial instance;
3. partial reproduction from the official data;
4. full reproduction, possible only in the authors' environment.

## Level 1: verification of the stored results (no download)

| Command | What it checks | Expected result |
|---|---|---|
| `python reproduce.py verify` | SHA-256 of the frozen data and configuration snapshot (`provenance/snapshot_sha256.json`, 58 files) | 48 of 58 verified; 1 documented public variant; 9 not distributed (6 obtained by `fetch`, 3 not needed by the code); 5 restricted files listed without hashes |
| `python -m pytest -q` | Unit tests of the certification, exact solver, masking and provenance code; integrity tests of the stored results; snapshot test | 101 passed, 12 skipped |
| `python reproduce.py status` | Presence of every experiment's outputs | all COMPLETE |
| `python experiments/baselines/analyze_masking.py` | Recomputes every masking statistic from `results/baselines/masking_runs.jsonl` | the same values as the distributed `statistical_tests.csv`, `effect_sizes.csv`, `masking_summary.csv` and `masking_validation.csv`; on Windows, line endings may differ |

**Skipped tests at this level (12):**

- **IBGE inputs (3).** Three tests need the IBGE tables obtained by `fetch`.
- **Restricted inputs (7).** Seven tests read a restricted file (`provenance/not_distributed.json`).
- **Snapshot (1).** The snapshot test reports the 9 files that are not distributed.
- **End-to-end re-run (1).** `tests/method/test_certification_pipeline_e2e.py` re-runs the certification step. It runs only with `TCUS_RUN_SLOW=1`, and it needs the restricted inputs.

Each skip message names the input and the reason. Any FAILED test is a real failure.

## Level 2: the method on an artificial instance

`python examples/synthetic_certification.py` takes about 1 second. It:

- runs the certification method of `src/tcus` end to end on a small artificial instance generated from a fixed seed;
- checks every pairwise classification against full enumeration of the admissible set.

The instance is not census data, and its output is not a result of the article. `tests/method/test_examples.py` runs it.

## Level 3: partial reproduction from the official data

### 1. `python reproduce.py fetch`

Takes about 2–3 minutes, depending on the connection.

- Downloads the three IBGE national files (about 206 MB) to `data/external/ibge_staging/` and checks their SHA-256.
- Extracts the Rio de Janeiro subset into `data/ibge_2022/` and queries SIDRA table 6892.
- Compares every regenerated file with the frozen snapshot.

If IBGE has revised a file, the step reports the mismatch and stops with an error.

### 2. `python reproduce.py prepare`

Takes about 10 seconds.

- Runs the census reconciliation step (`tools/build_census_v2.py`) in a temporary copy of the repository.
- Compares its 7 outputs with the distributed copies, ignoring line endings. All 7 are identical, including the public variant of `legacy_vs_corrected_by_ra.csv`.
- Stops before the restricted step and lists it, together with the steps that depend on it, as not run.
- Writes `results/local_preparation_report.json`.

No cell-level suppression file is produced.

### 3. `python reproduce.py verify`

Measured in a clean environment on 2026-12-08: 53 of 58 verified, plus the documented public variant (the snapshot test counts 54 of 58). Three files remain not distributed: `data/datario/484_2022.csv` and the two IBGE dictionaries, which the code does not need. The fourth is the SIDRA metadata file described below.

One file is a special case. `fetch` keeps the SIDRA metadata as `sidra_6892_metadata_raw_local.json` when its content matches but its transfer encoding differs; in that case it is not counted as verified.

### 4. `python -m pytest -q`

Gives 103 passed and 10 skipped. Two of the three IBGE-input tests now pass. The third runs past the IBGE input and stops at a restricted file.

## Level 4: full reproduction (authors' environment)

The following steps need material that is withheld for disclosure control (`provenance/not_distributed.json`):

- `certify`;
- `baseline`;
- `masking` (the benchmark runs; its statistics are recomputable at Level 1);
- `robustness`;
- `scalability`;
- `figures`.

**Withheld material:**

- `tools/suppression_analysis_v2.py` and its five outputs: the cell-level bounds of the 4,979 suppressed cells, and region-by-category tables that isolate three single suppressed cells. These outputs include the region table `data/mcdm_v2/base_mcdm_v2.csv`.
- The constructor `tcus.model.build_feasible_set`, which builds the admissible set from the IBGE tract tables. In this repository it raises `RestrictedComponentError`, and tests that reach it are skipped.

Their stored outputs are distributed in `results/` and checked by `tests/method/test_results_integrity.py`. The authors can run the complete pipeline for a reviewer on request; the frozen hashes let the reviewer confirm the outputs.

### Expected differences after a full rerun

| File(s) | Difference | Reason |
|---|---|---|
| `data/*/quality_report.json`, `suppression_quality_report.json` | `generated_utc` only | generation timestamp (`prepare` reports "identical except the generation timestamp") |
| timing columns (`time_s`, `wall_time_s`) and the runtime tables in `results/scalability` | values | wall-clock measurements depend on the machine and its load |
| `results/baselines/masking_runs.jsonl`, B4 rows with `milp_status = 1` | the point estimate may differ | 15 runs stopped at the 120 s limit with a feasible incumbent, and incumbents depend on timing. The current code also records the objective and MIP gap |
| CSV files on Windows | CRLF line endings | pandas default on Windows; the content is identical |
| `results/certification/dominance_change_decomposition.csv`; table 5 (`tab05_dominance_464_to_488`); the `*_thesis_v1*` columns of `results/certification/dominance_comparison.csv` | the three rows and three columns of the earlier (pre-correction) analysis are absent or empty | `assemble_certificates.py` reads them from the results folder of the earlier analysis, passed as an argument (`data/external/previous_analysis_results`). That folder is not distributed. The rows of the current method are identical (488 relations, non-dominated region 28), and the distributed files keep the complete comparison |

Certified results (dominance classes, rank intervals, bounds and certificates) do not depend on timing and must be identical.

## Provenance of the certification outputs (`results/certification`)

The certification steps exchange files through manifests (`src/tcus/provenance.py`):

| Step | Writes | Manifest (written last) | Reads (validated, no fallback) |
|---|---|---|---|
| `certify_dominance.py` | `dominance_certificates_raw.csv`, `solver_diagnostics.csv`, `rank_certificates.csv`, `region_exact_bounds.csv`, `summary.json` | `certification_run.json` | - |
| `independent_verification.py` | `independent_verification_bounds.csv`, `independent_verification_samples.csv`, `dominance_change_decomposition.csv` | `independent_verification_run.json` | raw certificates, diagnostics, summary |
| `assemble_certificates.py` | `dominance_certificates.csv` (enriched), `dominance_comparison.csv`, `independent_verification.csv` | `assembly_run.json` | raw certificates, diagnostics, verification outputs |
| `pairwise_classification.py`, figure 17 | `pairwise_classification.csv`, `directed_comparison_summary.csv` | - | enriched certificates |

**How the manifests work:**

- **Contents.** Each manifest records the SHA-256 and row count of its files, the run configuration (settings, regions) and the run identifier of the step it consumed. The run identifier is derived from file contents, not from timestamps.
- **Atomic writes.** Files are written atomically, and the manifest is written last.
- **Validation.** A step stops with an explicit message when an input:
  - is missing or comes from another run;
  - has an incompatible schema;
  - has duplicated comparison identifiers or an unexpected number of directed comparisons;
  - has certificates and diagnostics that do not match.

**Tests:**

- `tests/method/test_certification_provenance.py` (fast);
- `tests/method/test_certification_pipeline_e2e.py` (authors' environment, `TCUS_RUN_SLOW=1`).

`provenance/certification_results_sha256.json` lists the frozen certification results, compared with line endings normalised.

## Frozen snapshot and identifiers

`provenance/snapshot_sha256.json` holds the SHA-256 of the distributed and downloadable data and configuration files, as they were when the results were produced. The repository was reorganised after that point, and the files moved without any change of content:

| Earlier location | Location here |
|---|---|
| `Data/Corrected/` | `data/` |
| `Dataset_DataRio/IBGE_2022_official/` | `data/ibge_2022/` |
| `Dataset_DataRio/DataRio_official/` and `IPS_RA_2024.csv` | `data/datario/` |
| the region tables of the earlier analysis | `data/legacy/` |

The configuration records in `config/` and the manifest `data/manifests/current_v2_manifest.json` still name the earlier locations. They are frozen, so they were not edited.

Some identifiers in frozen results also refer to the computational history:

- method labels `B5_coupled_certified_exact (P1)` and `A_legacy_original_SAW (thesis v0; ...)`;
- columns `*_thesis_v1*`;
- folder names `census_v2` and `mcdm_v2_final`.

They are kept so that the results match their hashes. "P1" denotes the certification stage, and "thesis v0/v1" denotes the earlier, pre-correction analysis.

## Environment

- Python 3.12.13.
- Locked versions are in `requirements-lock.txt`, including SciPy 1.17.1 (HiGHS), PuLP 3.3.0 (CBC) and NetworkX 3.4.2 (network simplex).
- Random seeds are fixed in the scripts and in `experiments/baselines/experimental_protocol.yaml`.
