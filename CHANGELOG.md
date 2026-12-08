# Changelog

## 1.0.0 (not yet published)

First public version of the repository. The scientific results are unchanged with respect to the frozen computational snapshot (`provenance/snapshot_sha256.json`, `provenance/certification_results_sha256.json`).

### Contents

- **Method** (`src/tcus/`):
  - tract-coupled admissible set;
  - exact solver (rate extremes, rational certificates);
  - certification of dominance, rank intervals and top-k;
  - baselines B0–B4;
  - masking procedures;
  - Metropolis sampler;
  - provenance checks of the certification outputs.
- **Experiments** (`experiments/`): certification, baselines and masking benchmark, robustness, scalability, and the figures and tables, with their stored outputs in `results/`.
- **Data** (`data/`):
  - region-level outputs of the census reconciliation and MCDM stages;
  - Data.Rio inputs (CC BY 4.0);
  - download records of the IBGE inputs.
- **Commands** (`reproduce.py`): `verify`, `status`, `fetch` (downloads the IBGE inputs and checks them by SHA-256), `prepare` (re-runs the public census reconciliation step and compares its outputs), and the experiment steps.
- **Artificial instance** (`examples/synthetic_certification.py`): runs the certification method on an instance that is not census data and checks every classification by full enumeration.
- **Tests:**
  - unit tests of the method;
  - provenance regression tests;
  - integrity tests of the stored results;
  - data-pipeline tests;
  - the snapshot test;
  - a well-formedness check of every distributed CSV table.
- **Documentation:**
  - `README.md`;
  - `docs/reproducibility.md`;
  - `docs/data_sources.md`;
  - `docs/methods/baselines_and_B5_variants.md`;
  - `data/README.md`;
  - English translations of the frozen configuration records (`config/translations/`).
- **Metadata:** `LICENSE` (MIT, code only), `CITATION.cff` (validated against the Citation File Format 1.2.0 schema), `pyproject.toml`, `VERSION`.

### Changes with respect to the computational snapshot

- **Certification hand-over.**
  - The certifier writes `dominance_certificates_raw.csv`. The assembler reads only that file, validated against `certification_run.json`, with no fallback.
  - Every output is written atomically, and each step records a manifest.
  - Consumers stop with an explicit message on a missing, inconsistent or outdated input. Manifest hashes of text files do not depend on line endings.
  - The frozen results are unchanged; a re-run reproduces them.
- **Tables and figures.**
  - Table 3 shows unordered pairs and directed comparisons side by side: 496 pairs = 488 dominance + 1 equality + 7 incomparable; 992 directed comparisons.
  - Figures and tables use the method labels B5-full and B5-conservative; the raw keys are kept in a `method_id` column.
  - Figures and tables are written deterministically.
- **Masking benchmark records.** The three run files of the benchmark are consolidated, byte for byte and in their original reading order, into `results/baselines/masking_runs.jsonl` (2,732 records). The statistics recomputed from it are identical.
- **Repository layout.**
  - Folders were reorganised with descriptive names (`data/`, `experiments/<experiment>/`, `results/<experiment>/`, `results/supplementary/`, `references/`, `tests/method/`, `tests/data_pipeline/`). Contents are unchanged.
  - `docs/reproducibility.md` maps the earlier folder names that still appear in frozen files.
  - `requirements-lock.txt` is the pinned environment.

### Not distributed

`provenance/not_distributed.json` lists every withheld item, with its reason.

- **Disclosure control.**
  - The cell-level suppression tables and their region-by-category counterparts, together with their hashes.
  - The script that writes them.
  - The constructor of the admissible set from the IBGE tract tables (`tcus.model.build_feasible_set` raises `RestrictedComponentError`).

  The certified results that depend on them are distributed and verified.
- **IBGE tables.** They are downloaded from IBGE by `reproduce.py fetch`.
- **Data.Rio table 484.** Its licence was not found. Its only use, the comparison column `Pop_484` of `data/census_v2/legacy_vs_corrected_by_ra.csv`, is empty in the distributed copy.
