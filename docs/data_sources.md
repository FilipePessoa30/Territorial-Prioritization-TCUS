# Data sources

This document lists every external source used by the repository, together with its access and redistribution conditions. Official pages were consulted on 2026-12-07.

Public availability of a file is not taken as permission to redistribute it. A source is distributed here only when its licence allows redistribution. IBGE files are therefore downloaded from IBGE by the user, with `python reproduce.py fetch`, and checked against frozen SHA-256 hashes.

## IBGE: Censo Demográfico 2022

Institution: Instituto Brasileiro de Geografia e Estatística (IBGE).

| Source | Official title | Official URL | Year / version | Access and redistribution |
|---|---|---|---|---|
| Tract aggregates, basic | Censo Demográfico 2022 – Agregados por Setores Censitários: Básico (`Agregados_por_setores_basico_BR_20260520.zip`) | https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/Agregados_por_Setor_csv/ | 2022; revision 2026-05-20 | Public download. The IBGE server states that its files are public; no redistribution licence was found. **Not redistributed**: downloaded by `reproduce.py fetch` |
| Tract aggregates, household characteristics 2 | Censo Demográfico 2022 – Agregados por Setores Censitários: Características do domicílio, parte 2 (`Agregados_por_setores_caracteristicas_domicilio2_BR_20250417.zip`) | same folder | 2022; erratum 2025-04-17 | as above |
| Tract attribute table | Malha de setores censitários com atributos (`BR_setores_CD2022.csv`) | https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/malha_com_atributos/setores/csv/ | 2022; file of 2024-11-13 | as above |
| Municipal totals | Tabela 6892: Domicílios particulares permanentes ocupados, por destino do lixo (SIDRA) | https://sidra.ibge.gov.br/tabela/6892 | 2022 | Public query. **Not redistributed**: queried by `reproduce.py fetch` |
| Neighbourhood aggregates, literacy | Censo Demográfico 2022 – Agregados por Bairro: Alfabetização (`Agregados_por_bairros_alfabetizacao_BR.zip`) | https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/Agregados_por_Bairro_csv/ | 2022; file of 2024-11-12 | Public download. **Not redistributed**: downloaded by `experiments/robustness/fetch_official_inputs.py` |
| Neighbourhood aggregates, household characteristics 2 | Censo Demográfico 2022 – Agregados por Bairro: Características do domicílio, parte 2 (`Agregados_por_bairros_caracteristicas_domicilio2_BR_20250417.zip`) | same folder | 2022; erratum 2025-04-17 | as above |
| Suppression rule | Nota metodológica n. 06 – Agregados por setores censitários (p. 28) | IBGE publication (the page could not be retrieved automatically) | 2024 | Cited only |

Cite the IBGE data as: IBGE, Censo Demográfico 2022.

## Data.Rio: Prefeitura da Cidade do Rio de Janeiro / Instituto Pereira Passos

| Source | Official title | Official URL | Year / version | Access and redistribution |
|---|---|---|---|---|
| Social Progress Index | Base de dados do Índice de Progresso Social – IPS por Regiões Administrativas (RA) – Município do Rio de Janeiro – 2016/2018/2020/2022/2024 (table 3726) | https://www.arcgis.com/home/item.html?id=918dd39478594792a9cfa7080b84c0b5 | 2024 column; item of 2024-12-30 | CC BY 4.0. **Distributed** (2024 column, `data/`) with attribution |
| Neighbourhood boundaries | Limite de Bairros (managing body: IPP) | https://www.arcgis.com/home/item.html?id=dc94b29fc3594a5bb4d297bee0c9a3f2 | item of 2023-12-06; extracted 2026-07-18 | CC BY 4.0. **Distributed** (attributes only, no geometry) with attribution |
| Resident population by region | População residente por Região Administrativa (table 484) | not located on the portal | 2022 | Licence not found. **Not redistributed**; the comparison column `Pop_484` is empty |

Attribution for the Data.Rio files: Prefeitura da Cidade do Rio de Janeiro / Instituto Pereira Passos, Data.Rio, CC BY 4.0.

## Derived data

The authors derived the region-level tables in `data/` and the results in `results/` from the sources above. They contain no tract-level census values.

Some files are withheld for disclosure control: cell-level suppression bounds, and region-by-category values that isolate single suppressed cells (README, Section "Data confidentiality"). `provenance/not_distributed.json` lists every file that is not distributed, with the reason.
