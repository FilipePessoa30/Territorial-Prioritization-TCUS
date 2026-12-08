# Data

All distributed data are region-level aggregates or provenance records.

- **Analytical unit:** the administrative region (RA, *Região Administrativa*) of the municipality of Rio de Janeiro.
- **Regions:** 33 in the municipal control and 32 in the analysis, because Paquetá (region 21) has no 2024 SPI.
- **Not distributed:** files that are downloaded from IBGE (`python reproduce.py fetch`) or restricted. They are listed in `provenance/not_distributed.json`.

## Inputs

| Path | Content | Origin | Licence / terms | Distributed |
|---|---|---|---|---|
| `datario/limite_bairros_*` | Neighbourhood attributes with the official neighbourhood → region code (`codra`); no geometry | Data.Rio / Instituto Pereira Passos, ArcGIS item dc94b29fc3594a5bb4d297bee0c9a3f2, layer "Limite de Bairros"; fetched by `tools/fetch_datario_bairros.py` | CC BY 4.0 | Yes |
| `datario/IPS_RA_2024.csv` | Social Progress Index (IPS/SPI) by region, 2024 column | Data.Rio / Instituto Pereira Passos, table 3726, ArcGIS item 918dd39478594792a9cfa7080b84c0b5 | CC BY 4.0 | Yes |
| `ibge_2022/extraction_log.json`, `sidra_6892_query.json` | URLs, query parameters and SHA-256 of the IBGE inputs | written by the extraction tools | provenance records | Yes |
| `ibge_2022/sectors_rio_*.csv` | Rio de Janeiro subset of the IBGE Census 2022 aggregates by census tract: waste destination V00397–V00402, dwellings and persons V0001–V0009, tract attributes | IBGE, https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/ | IBGE terms of use | No: `python reproduce.py fetch` |
| `ibge_2022/sidra_6892_*` | Municipal totals by waste destination (SIDRA table 6892) | IBGE SIDRA API | IBGE terms of use | No: `python reproduce.py fetch` |
| `legacy/censo2022_coleta_lixo_por_RA_V2.csv`, `legacy/base_priority_index.csv` | Region tables of the earlier (pre-correction) analysis, derived by the authors from IBGE and Data.Rio data | authors | authors' derived data | Yes; used by the legacy baseline (ablation configuration A) and by the reconciliation comparison |

The download URLs and expected SHA-256 values of the IBGE national files are in `tools/extract_ibge_rio.py`. The neighbourhood-level IBGE files used for alternative vulnerability measures are downloaded to `external/` by `experiments/robustness/fetch_official_inputs.py`.

## Derived files

The data pipeline writes these files. It runs in four steps, in order (`tools/prepare_local_inputs.py`, `PIPELINE`):

1. `tools/build_census_v2.py`;
2. `tools/suppression_analysis_v2.py`;
3. `tools/mcdm_v2.py`;
4. `tools/mcdm_v2_final.py`.

The second step writes the cell-level suppression tables. It is a restricted component and is not part of this repository. `python reproduce.py prepare` re-runs the first step on the fetched IBGE files and compares its outputs with the distributed ones.

| Folder | Main files | Content |
|---|---|---|
| `census_v2/` | `census_v2_municipal_by_ra.csv`, `census_v2_analytical_by_ra.csv` | Published counts by region and category (suppressed cells counted as 0), and the number of suppressed cells (`supp_*`) |
| | `indicator_bounds_by_ra.csv` | Exact region bounds of the indicators (NoCollection, ExplicitInadequate, HH_occupied); each bound aggregates several cells |
| | `feasible_allocations_ra_samples.npz`, `feasible_allocations_summary.csv` | Region totals of 10,000 MCMC samples of the admissible set (no cell vectors) |
| | `sector_to_ra_crosswalk.csv` | Census tract → region assignment (codes only) |
| | `reconciliation_summary.csv`, `quality_report.json`, `suppression_quality_report.json`, `suppression_residuals_by_category.csv`, `indicator_comparison.csv`, `legacy_vs_corrected_by_ra.csv` | Municipal reconciliation and diagnostics |
| `mcdm_v2/`, `mcdm_v2_final/` | rankings, sensitivity and diagnostic tables of the MCDM stage | Input of the certification: the canonical TCUS ranking (`mcdm_v2_final/final_ranking.csv`) and the specification comparison of figure 10. Its earlier dominance procedure is superseded by the exact certification in `results/certification` |
| `manifests/` | `current_v2_manifest.json` | Manifest of the pipeline outputs. It is frozen and names the earlier folder layout (`docs/reproducibility.md`) |

**Portuguese text.** Some of these files contain Portuguese column names or text values written by the pipeline, for example `categoria`, `explicacao` and `assignment_method`. They are kept so that the outputs stay byte-identical to the frozen snapshot.

| Term | Meaning |
|---|---|
| setor | census tract |
| bairro | neighbourhood |
| RA, codra | administrative region and its official code |
| DPPO | occupied permanent private households (the rate denominator, `HH_occupied`) |
| supressão, sigilo, X | IBGE statistical disclosure control (suppressed cell) |
| publicado | published (value or subtotal) |
| factível | feasible |
| limites | bounds |

## Not distributed

`provenance/not_distributed.json` gives the complete list, with reasons.

- **Cell-level and single-cell files**, withheld for disclosure control:
  - `census_v2/suppressed_cells_inventory.csv`;
  - `census_v2/suppression_model.npz`;
  - `census_v2/suppression_bounds_by_ra.csv`;
  - `census_v2/feasible_balanced.csv`;
  - `mcdm_v2/base_mcdm_v2.csv`.

  The published tract tables determine 2,738 of the 4,979 suppressed cells exactly, and three region-by-category combinations contain a single suppressed cell. Files that tabulate these values would make them easier to obtain. Their hashes are not published either. The script that writes them, and the constructor of the admissible set from the IBGE tables, are withheld.
- **IBGE tables:** not redistributed. `python reproduce.py fetch` downloads them from the official IBGE server and verifies them by SHA-256.
- **`datario/484_2022.csv`** (resident population by region, Data.Rio): its licence was not found.
  - It feeds only the comparison column `Pop_484` of `census_v2/legacy_vs_corrected_by_ra.csv`. The distributed copy of that file has the column empty; every other column is identical to the frozen snapshot (`distributed_variants`).
  - No result uses this column. The distributed population columns are IBGE tract sums (variable v0001).

## Citation of the data

- IBGE. Censo Demográfico 2022: Agregados por setores censitários; SIDRA, tabela 6892. Rio de Janeiro: IBGE.
- Prefeitura da Cidade do Rio de Janeiro / Instituto Pereira Passos (Data.Rio). Limite de Bairros; Índice de Progresso Social por Região Administrativa (tabela 3726). CC BY 4.0.
