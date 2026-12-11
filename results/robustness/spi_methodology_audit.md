# Audit of the Social Progress Index (IPS Rio) used as vulnerability input

## Source verified

- **Dataset:** "Base de dados do Índice de Progresso Social – IPS por Regiões Administrativas (RA) – Município do Rio de Janeiro – 2016/2018/2020/2022/2024" (Tabela 3726), Prefeitura da Cidade do Rio de Janeiro / IPP, Data.Rio (ArcGIS item `918dd39478594792a9cfa7080b84c0b5`, file `3726.xlsx`, item modified 2024-12-30; SHA-256 `22c6e308...dcb9e5`). Licence **CC BY 4.0** (item metadata).
- **Elaboration:** Prefeitura do Rio de Janeiro / IPP / CPAP and CIC (workbook footer).
- The repository file `data/datario/IPS_RA_2024.csv` matches the official 2024 column (e.g. Portuária 52.7641, Botafogo 89.0907).
- **Coverage:** 32 administrative regions; Paquetá (RA 21) absent (reason for its exclusion from the priority analysis).

## Methodology (from the workbook "Metodologia" sheet)

- 36 indicators, 12 components, 3 dimensions (Basic Human Needs, NHB; Foundations of Wellbeing, FBE; Opportunity), "defined globally" (Social Progress Imperative framework).
- Indicators are oriented (14 inverted), standardised (z-scores), checked by Cronbach's alpha (> 0.7) and KMO (> 0.5); indicator weights within each component are the first factor loadings of a factor analysis, normalised to sum 1 (components with fewer than three variables: equal weights 0.5). Component scores are weighted sums; dimension score = simple mean of its 4 components; SPI = simple mean of the 3 dimensions.
- **Reconstruction check:** the simple-mean aggregation of the published 2024 component scores reproduces the published 2024 SPI within 5.0e-9 for all 32 regions.
- **Reference years:** the methodology sheet documents data years for the 2016–2020 editions (many indicators from the 2010 Census, health and security registries). **The data years of the 2024 edition are not documented in the workbook** ("Fontes e anos dos dados: Ver metodologia", i.e. "data sources and years: see methodology"); the publication year is 2024 (item modified 2024-12-30). This is a limitation: the 2024 SPI may contain indicators older than the 2022 census.

## Overlap with the non-collection indicator

| Component (dimension) | Indicators | Relation to household waste collection |
|---|---|---|
| Environmental quality (FBE) | **Selective waste collection** (share of potentially recyclable waste collected by selective collection, COMLURB), degradation of green areas, urban mobility | selective/recycling collection, **not** household collection coverage; conceptually related service indicator |
| Water and sanitation (NHB) | access to piped water, sewage, access to a bathroom | sanitation; correlated with deprivation, not with waste disposal per se |
| Housing (NHB) | non-upgraded favelas, electricity, overcrowding | housing conditions |

**Conclusion:** the SPI contains no household waste-collection coverage indicator; direct double counting of the TCUS rate criterion is **not** supported by the documentation. A conceptual overlap exists through the selective-collection and sanitation components. Empirically, removing the environment component (V1a) or the environment and water/sanitation components (V1b), using the official component scores and the official aggregation, changes the ranking little (Kendall 0.968 / 0.939 vs canonical), preserves the certified top-3 {Jacarezinho, Guaratiba, Rocinha}, the certified top-10 (10 regions) and Jacarezinho as the only non-dominated region (`vulnerability_comparison.csv`). The correlation between the rate criterion and vulnerability is modest (Pearson 0.32; VIF 1.11).

## Alternatives built from official data

- **V2 (independent):** illiteracy rate of persons aged 15+ (IBGE 2022 neighbourhood aggregates, aggregated to regions through the official neighbourhood codes). Kendall 0.753 vs canonical; robust top-3 still {Jacarezinho, Guaratiba, Rocinha}; non-dominated set becomes {Rocinha}.
- **V3 (exploratory composite):** equal-weight mean of min–max shares (illiteracy, no sewer network, no general water network, no bathroom; waste variables excluded). Kendall 0.656; robust top-3 {São Cristóvão, Guaratiba, Rocinha}; Pearson with the rate 0.73 (VIF 2.15), i.e. the census deprivation composite is much more collinear with non-collection than the SPI.
- **V4:** rate only (w_rate = 1): Kendall 0.720; robust top-3 {São Cristóvão, Rocinha, Jacarezinho}.

The choice of vulnerability input is therefore a substantive normative decision: the leading group is stable to the SPI-component deletions but not to replacing the SPI by census deprivation measures. A modified SPI was **not** reconstructed at indicator level (indicator z-scores and factor weights for 2024 are not published); only component-level deletions, which respect the official aggregation, were used.
