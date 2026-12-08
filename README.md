# Territorial Prioritization of Household Waste Collection under Partial Identification

Companion repository of the article *Territorial Prioritization of Household Waste Collection under Partial Identification: Census Reconciliation and Certified Multicriteria Rankings*. Version 1.0.0.

## 1. Project overview

The 2022 Brazilian census publishes household waste-destination counts by census tract. IBGE suppresses small cells for statistical disclosure control. As a result, region-level indicators built from the published subtotals are not point-identified: the true counts lie in a set of values that is compatible with all published tables.

The code in this repository:

- reconciles the tract tables of the municipality of Rio de Janeiro with the official municipal totals;
- describes exactly the set of admissible values of the suppressed cells;
- builds a two-criterion territorial urgency score (TCUS) for the 32 analytical administrative regions. The two criteria are the rate of households without waste collection, and social vulnerability measured by the Social Progress Index (SPI);
- certifies which priority statements hold for every admissible value of the suppressed cells: pairwise dominance, exact rank intervals and robust top-k groups.

## 2. Scientific contributions

1. **Tract-coupled integer model of the suppressed census cells.** Its constraint matrix is totally unimodular, so region bounds are exact and are attained by integer allocations.
2. **Exact certification of multicriteria priorities under partial identification.** Every dominance relation, rank interval and top-k decision is backed by a rational dual certificate or by a feasible integer witness. On the real data, no comparison is left undecided.
3. **Validation on originally public cells.**
   - 450 paired masking runs under four masking mechanisms.
   - Registered hypotheses, multiple-testing correction and effect sizes.
   - Comparison with six baselines.
4. **Robustness, cost and transfer analyses.**
   - Suppression hypotheses.
   - Uncertainty in the vulnerability criterion, weights, normalisations and anchors.
   - Scaling to 161 units.
   - A transfer test on a second municipality (Recife).

   Negative results are reported alongside the positive ones.

## 3. Methodology

```mermaid
flowchart LR
    A[IBGE tract tables 2022<br/>with suppressed cells] --> C[Reconciliation with<br/>SIDRA municipal totals]
    B[Data.Rio neighbourhood -> region map<br/>Social Progress Index 2024] --> C
    C --> D[Tract-coupled admissible set<br/>integer, totally unimodular]
    D --> E[Exact region bounds<br/>exact rate extremes]
    E --> F[TCUS: rate + vulnerability<br/>fixed robust min-max anchors]
    F --> G[Certification<br/>dominance, rank intervals, top-k<br/>dual certificates + witnesses]
    G --> H[Validation<br/>masking benchmark, baselines,<br/>robustness, scalability]
```

- **Unit.** The 32 analytical administrative regions of Rio de Janeiro. Paquetá (region 21) is excluded because it has no 2024 SPI.
- **Admissible set.** The integer completions of the suppressed tract cells that are consistent with:
  - the IBGE suppression rule (Methodological Note 06);
  - the tract totals;
  - the SIDRA municipal totals.
- **Score.** TCUS is the equal-weight sum of the min-max-normalised no-collection rate and vulnerability (1 − SPI/100). Both terms are clipped at fixed 5%–95% anchors taken from the published data.
- **Certification.** For each ordered pair of regions, dominance is either certified or refuted:
  - certified by exact optimisation over the admissible set (Dinkelbach rate extremes, rational dual certificates);
  - refuted by an integer witness.

  Rank intervals are computed exactly, and their endpoints are attained. Region bounds are checked independently with HiGHS, CBC and a network-simplex solver.
- **Proofs.** The mathematical arguments (integrality, certificates, rate extremes, rank intervals) are in `results/certification/mathematical_validation.md`.
- **Masking benchmark.**
  - 15 configurations × 30 seeds, on originally public cells.
  - Mechanisms: MCAR, MNAR_size and MAR_tract at 5–30%; RULE_k at 5–20%.
  - Pre-registered protocol: `experiments/baselines/experimental_protocol.yaml`.
  - Statistics: paired Wilcoxon tests with Holm correction, bootstrap confidence intervals and rank-biserial effect sizes.
- **Baselines.**
  - B0: zero substitution.
  - B1: complete case.
  - B2: raking.
  - B3: independent intervals.
  - B3c: category totals only.
  - B4: MILP point reconciliation.

  The proposed method appears as B5-full (exact certification) and B5-conservative (the faster variant used in the masking benchmark). See `docs/methods/baselines_and_B5_variants.md`.

## 4. Repository structure

```
reproduce.py                command-line interface: verify, status, fetch, prepare, experiment steps
src/tcus/                   method: admissible set, exact solver, certification, baselines, masking,
                            sampler, provenance checks of the certification outputs
experiments/
  certification/            exact certification, independent solver verification, suppression hypotheses
  baselines/                baselines and ablation on real data; masking benchmark and its statistics
  robustness/               vulnerability inputs, weights, normalisation, anchors, joint uncertainty, sampler
  scalability/              runtime, memory, solver calls, scaling; transfer test (Recife)
  figures/                  figures and tables
tools/                      data acquisition (IBGE, Data.Rio) and the census/MCDM data pipeline
data/                       region-level data and provenance records of the inputs (data/README.md)
  census_v2/                census reconciliation outputs (region level)
  mcdm_v2/, mcdm_v2_final/  outputs of the MCDM stage that precedes the certification
  datario/                  Data.Rio inputs (CC BY 4.0)
  ibge_2022/                download records of the IBGE inputs; the IBGE files are fetched here
  legacy/                   region tables of the earlier (pre-correction) analysis, used as a baseline
  manifests/                manifest of the census/MCDM data outputs
config/                     frozen configuration records of the data pipeline; English translations
results/
  certification/            certificates, rank intervals, bounds, run manifests, mathematical validation
  baselines/                baseline, ablation and masking-benchmark results
  robustness/               sensitivity analyses
  scalability/              computational cost and transfer test
  figures/, tables/         figures (PDF, PNG) and tables (CSV, LaTeX, Markdown) of the article
  supplementary/            supplementary figures and tables
  figure_manifest.csv, table_manifest.csv   source files and generating script of every figure and table
references/references.bib   bibliography (73 entries; metadata verified against Crossref)
examples/                   engineering example on an artificial instance (no census data)
tests/                      method/ (unit, provenance, result integrity), data_pipeline/, snapshot test
provenance/                 frozen SHA-256 snapshot; files and components not distributed
docs/                       reproducibility guide, data sources, notes on baselines
```

Some file and folder names keep identifiers of the computational pipeline, for example `census_v2`, `mcdm_v2_final`, `B5_coupled_certified_exact (P1)` and `thesis_v1`. They are written into the frozen results and configuration records, so they are kept to preserve the correspondence with the frozen hashes. `docs/reproducibility.md` explains them.

## 5. Installation

Python 3.12 is required; the code was tested with Python 3.12.13 on Windows 11. The scripts run from the repository root, and the package does not need to be installed.

```bash
python3.12 -m venv .venv
source .venv/bin/activate                     # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
```

## 6. Dependencies

`pyproject.toml` and `requirements.txt` list the direct dependencies. `requirements-lock.txt` pins the complete environment in which the results were produced; it also contains three packages (scikit-learn, seaborn, pypdf) that the distributed code does not import.

| Package | Version | Use |
|---|---|---|
| numpy, pandas | 1.26.4, 2.2.2 | arrays and tables |
| scipy | 1.17.1 | HiGHS linear programming solver |
| PuLP | 3.3.0 | CBC mixed-integer solver (independent check, baseline B4) |
| networkx | 3.4.2 | network-simplex check of the bounds |
| matplotlib | 3.8.4 | figures |
| PyYAML, openpyxl, xlrd | 6.0.1, 3.1.5, 2.0.1 | configuration records and official spreadsheets |
| psutil | 7.2.2 | memory measurements |
| pytest | 9.0.3 | tests |

Exact arithmetic uses Python's `fractions` module. All dependencies are distributed under permissive licences (BSD, MIT, PSF, Apache-2.0). The CBC binary that PuLP installs is distributed under the Eclipse Public License 1.0.

## 7. Data sources

| Source | Provider | Use | Distributed |
|---|---|---|---|
| Census 2022 tract aggregates: "Básico" (revision 2026-05-20), "Características do domicílio, parte 2" (erratum 2025-04-17), and the tract attribute table | IBGE | waste destination and occupied dwellings by tract | No; downloaded by `reproduce.py fetch` |
| SIDRA table 6892 | IBGE | municipal totals by waste destination | No; queried by `reproduce.py fetch` |
| Census 2022 neighbourhood aggregates (literacy; household characteristics) | IBGE | alternative vulnerability measures | No; downloaded by `experiments/robustness/fetch_official_inputs.py` |
| Social Progress Index by region, 2024 | Data.Rio / Instituto Pereira Passos | vulnerability criterion | Yes, CC BY 4.0 |
| Limite de Bairros (neighbourhood → region) | Data.Rio / Instituto Pereira Passos | crosswalk | Yes (attributes only), CC BY 4.0 |

`docs/data_sources.md` gives the official titles, URLs, versions and access conditions. `data/README.md` describes every data file.

IBGE files are not redistributed, because no redistribution licence was found. They are downloaded from IBGE and verified against frozen SHA-256 hashes.

## 8. Reproducibility

Four levels are distinguished. The first three run with this repository; the fourth needs components that are withheld (Section 11). `docs/reproducibility.md` gives run times, expected outputs and the explanation of every skipped test.

**Level 1: verification of the stored results (no download, about 1 minute).**

```bash
python reproduce.py verify                    # 48 of 58 snapshot files verified, 1 documented variant, 9 not distributed
python -m pytest -q                           # 101 passed, 12 skipped; each skip names the absent input
python reproduce.py status                    # completeness of every experiment's outputs
python experiments/baselines/analyze_masking.py   # recomputes the masking statistics from the stored runs
```

**What this level checks:**

- the hashes of the distributed data;
- the internal consistency of the stored results;
- the run manifests of the certification outputs: each records the SHA-256 of every file and the run identifier of the step that produced it, and `src/tcus/provenance.py` refuses files that do not match.

It does not recompute the certification.

**Level 2: the method on an artificial instance (about 1 second).**

```bash
python examples/synthetic_certification.py
```

This runs the certification method end to end on a small artificial instance and checks every classification against full enumeration. The instance is not census data, and its output is not a result of the article.

**Level 3: partial reproduction from the official data (about 206 MB from IBGE).**

```bash
python reproduce.py fetch                     # IBGE inputs, checked against the frozen SHA-256 snapshot
python reproduce.py prepare                   # re-runs the census reconciliation step: 7 outputs, all identical
python reproduce.py verify                    # 53 of 58 verified, 1 documented variant (54 counted by the snapshot test)
python -m pytest -q                           # 103 passed, 10 skipped
```

**Level 4: full reproduction.** The certification, real-data baseline, robustness, scalability and figure steps need two kinds of withheld material:

- the cell-level suppression tables;
- the constructor of the admissible set from the IBGE tract tables.

These steps can be re-run only in the authors' environment. The public repository verifies their stored results; it does not reproduce them.

## 9. Computational experiments

| Experiment | Command | Script(s) | Results | Public re-run |
|---|---|---|---|---|
| Exact certification (dominance, rank intervals, top-k) and independent verification | `reproduce.py certify` | `experiments/certification/` | `results/certification/` | no (restricted inputs) |
| Suppression-hypothesis sensitivity | `reproduce.py certify` | `experiments/certification/hypothesis_sensitivity.py` | `results/certification/suppression_hypothesis_*.csv` | no |
| Baselines B0–B5 and ablation on real data | `reproduce.py baseline` | `experiments/baselines/real_data_baselines_ablation.py` | `results/baselines/baseline_*.csv`, `ablation_*.csv` | no |
| Masking benchmark (450 runs) and statistics | `reproduce.py masking` | `experiments/baselines/masking_benchmark.py`, `analyze_masking.py` | `results/baselines/masking_*`, `statistical_tests*.csv`, `effect_sizes.csv` | statistics: yes, from the stored runs; runs: no (restricted region table) |
| Robustness: vulnerability, weights, normalisation, anchors, joint uncertainty, sampler | `reproduce.py robustness` | `experiments/robustness/` | `results/robustness/` | no |
| Scalability and transfer test (Recife) | `reproduce.py scalability` | `experiments/scalability/` | `results/scalability/` | no |
| Figures and tables | `reproduce.py figures` | `experiments/figures/make_figures_tables.py` | `results/figures/`, `results/tables/`, `results/supplementary/` | no |

The masking benchmark stores its 2,732 run records, covering all methods and seeds, in `results/baselines/masking_runs.jsonl`. Configurations that cannot be generated are recorded as such. The 15 B4 runs that reached the 120 s MILP limit are flagged (`milp_status = 1`), and every test is repeated without them (`statistical_tests_excluding_B4_time_limited.csv`).

## 10. Main findings

| Result | Value | Source |
|---|---|---|
| Ordered pairs decided, fixed SPI | 992 of 992, 0 inconclusive | `results/certification/directed_comparison_summary.csv` |
| Unordered pairs, fixed SPI: dominance / equality / incomparable | 488 / 1 / 7 (496 pairs) | same |
| Same, SPI ±0.5 box | 475 / 1 / 20 | same |
| Non-dominated regions, fixed SPI | Jacarezinho only | `results/certification/summary.json` |
| Rank-interval endpoints attained by witnesses | 128 of 128 (64 intervals) | `results/certification/rank_certificates.csv` |
| Certified leading group (exact ranks) | Jacarezinho 1–1, Guaratiba 2–2, Rocinha 3–3 | same |
| Region bounds agreeing across HiGHS, CBC and network simplex | 132 of 132 | `results/certification/independent_verification_bounds.csv` |
| Households without collection missed by the published subtotals | 2,069 (21,007 in every admissible allocation vs 18,938 published) | `data/census_v2/feasible_allocations_ra_samples.npz` |
| Masking benchmark: interval coverage / false certifications | 1.0 / 0 in 450 runs | `results/baselines/masking_validation.csv` |
| Coupled set certifies more of the true order than independent intervals | 14 of 15 configurations | `results/baselines/statistical_tests.csv` |
| Dominance reported by sampling the admissible set (contrast) | 491 relations, 3 more than certified | `results/baselines/ablation_uncertainty_certification.csv` |

**Negative results and limits of the findings:**

- **Point estimation.** The reconciliation is not generally better than the alternatives. Zero substitution is as good or better under small-value masking and at 20–30% random masking.
- **Certification power.** It falls as the share of unknown cells grows: 17–31% of the true order is certified at 20–30% masking.
- **Joint uncertainty.** The top-10 is certified in 26% of the 80 design configurations. This is a share of the design, not a probability.
- **Normalisation.** The identity of the single non-dominated region depends on it.

## 11. Limitations and data confidentiality

**Limitations:**

- **Re-running the certification.** The certification and the experiments that depend on it cannot be re-run from this repository, because their inputs are withheld (below). Their stored results are verified, not reproduced.
- **Earlier analysis.** Rows and columns of the earlier, pre-correction analysis appear in `results/certification/dominance_change_decomposition.csv`, `dominance_comparison.csv` and table 5. They come from results that are not distributed. The distributed files keep the complete comparison.
- **Run times.** The values in `results/scalability` were measured on a single workstation, partly under concurrent load, and are indicative only.
- **Portuguese text.** The data pipeline in `tools/` writes some values and column names in Portuguese, so that its outputs stay byte-identical to the frozen snapshot. English translations of the configuration records are in `config/translations/`.
- **Superseded procedure.** `tools/mcdm_v2_final.py` contains an earlier dominance procedure, superseded by the exact certification. Its outputs are kept because the certification reads the canonical ranking from them and compares itself with them.
- **Single municipality.** The study covers Rio de Janeiro only. The Recife run is a transfer test, not an external validation.
- **SPI data years.** The data years behind the SPI 2024 are not documented in the official workbook (`results/robustness/spi_methodology_audit.md`).

**Data confidentiality:**

- The analysis uses only public IBGE and Data.Rio products. No confidential microdata were used.
- The published tract tables nevertheless determine 2,738 of the 4,979 suppressed cells exactly. The repository therefore does not distribute:
  - cell-level bounds (`suppressed_cells_inventory.csv`, `suppression_model.npz`) and their hashes;
  - region-by-category bounds (`suppression_bounds_by_ra.csv`);
  - the region-by-category balanced allocation (`feasible_balanced.csv`, `base_mcdm_v2.csv`);
  - the script that writes these files (`tools/suppression_analysis_v2.py`);
  - the constructor that builds the admissible set from the IBGE tract tables (`tcus.model.build_feasible_set`, which raises `RestrictedComponentError` in this repository).
- The generic method remains public: the admissible-set class, the exact solver, the certification, the baselines, the sampler and the masking procedures. It runs on any admissible set, for example the artificial instance of `examples/synthetic_certification.py`. The experiment scripts are distributed as run, and state which restricted input they need.
- All distributed results are region-level aggregates, or intervals over several cells. `reproduce.py prepare` stops before the restricted step.
- `provenance/not_distributed.json` lists every withheld file and component with its reason. The authors keep the complete pipeline and can run it for reviewers on request.

## 12. Citation

The article has not been published yet. Until it is, cite this repository using `CITATION.cff`:

```
Pessôa Sousa, F., Magalhães Pinto de Mendonça, A., Machado Coelho, I., Silva de Assis, L.,
Oliveira de Faria, C. Territorial Prioritization of Household Waste Collection under Partial
Identification: Census Reconciliation and Certified Multicriteria Rankings - companion
repository, version 1.0.0.
```

## 13. Authors

| Author | Affiliation |
|---|---|
| Filipe Pessôa Sousa | Universidade do Estado do Rio de Janeiro (UERJ), Instituto de Matemática e Estatística, CompMat |
| Augusto Magalhães Pinto de Mendonça | Universidade Federal Fluminense (UFF), Instituto de Computação |
| Igor Machado Coelho | UERJ, CompMat; UFF, Instituto de Computação |
| Laura Silva de Assis | Centro Federal de Educação Tecnológica Celso Suckow da Fonseca (CEFET/RJ) |
| Cristiane Oliveira de Faria | UERJ, Instituto de Matemática e Estatística, CompMat |

## 14. License

The code is released under the MIT License; see `LICENSE`.

The MIT License covers the code only. Data keep their own terms:

- **Data.Rio files** (`data/datario/`): CC BY 4.0. Attribution: Prefeitura da Cidade do Rio de Janeiro / Instituto Pereira Passos.
- **IBGE data**: not distributed (`data/ibge_2022/` holds only download records). Cite as IBGE, Censo Demográfico 2022, and follow IBGE's terms of use.
- **Derived data and results** (`data/census_v2/`, `data/mcdm_v2*/`, `data/legacy/`, `results/`): produced by the authors from the sources above. A separate licence for them has not been defined; cite the repository when using them.
- **Bibliography** (`references/references.bib`): bibliographic metadata.
- **Third-party software**: the dependencies are not bundled, and each keeps its own licence. The CBC solver installed by PuLP is under the Eclipse Public License 1.0.
