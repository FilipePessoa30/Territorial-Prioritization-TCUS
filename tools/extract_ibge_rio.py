"""Extract the Rio de Janeiro municipality subset (3304557) from the IBGE Census 2022
final aggregates by census tract and from the tract attribute table.

The national files (84 MB + 15 MB + 107 MB) are downloaded to a staging folder outside
the repository and are not versioned; their SHA-256 hashes are recorded in
extraction_log.json for verification and re-download. Only the Rio subsets are saved in
data/ibge_2022/. tools/fetch_ibge_inputs.py runs the download and
this extraction. Text written to extraction_log.json keeps its original wording.

Usage:
    python tools/extract_ibge_rio.py <staging_dir>

Expected staging inputs (URLs in extraction_log.json):
    domicilio2_BR_20250417.zip   (waste destination V00397-V00402, IBGE erratum 2025-04-17)
    basico_BR_20260520.zip       (V0001-V0009, revision 2026-05-20)
    BR_setores_CD2022.csv        (tract attributes: CD_SETOR -> CD_BAIRRO etc.)

Outputs:
    sectors_rio_domicilio2_lixo.csv
    sectors_rio_basico.csv
    sectors_rio_malha_atributos.csv
    extraction_log.json
"""
import csv
import hashlib
import io
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "data" / "ibge_2022"
MUN = "3304557"

FTP = ("https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/"
       "Agregados_por_Setores_Censitarios/")
SOURCES = {
    "domicilio2_BR_20250417.zip": {
        "url": FTP + "Agregados_por_Setor_csv/"
               "Agregados_por_setores_caracteristicas_domicilio2_BR_20250417.zip",
        "sha256": "513f8a0d9c84b1325487f651f6d5d90bbc6f5ad7af60460b53598555ac008759",
        "note": "versao definitiva corrigida de 2025-04-17 (errata IBGE)",  # final corrected version (IBGE erratum)
    },
    "basico_BR_20260520.zip": {
        "url": FTP + "Agregados_por_Setor_csv/Agregados_por_setores_basico_BR_20260520.zip",
        "sha256": "ec04624286233d699ebe69c7b9625744a1cfdfc8352126f30245bdef5e9bdc63",
        "note": "revisao de 2026-05-20",  # revision of 2026-05-20
    },
    "BR_setores_CD2022.csv": {
        "url": FTP + "malha_com_atributos/setores/csv/BR_setores_CD2022.csv",
        "sha256": "798f616a667475c4abaab1960c5ff3f90fe106bbc6531fecefa2ddb4ab19f1d3",
        "note": "tabela de atributos da malha de setores CD2022 (sem geometria)",  # tract attribute table, no geometry
    },
}

WASTE_VARS = ["V00397", "V00398", "V00399", "V00400", "V00401", "V00402"]
# In the 'Basico' CSV the variables are lower case (v0001..v0009) and the file
# already includes the full territorial hierarchy (CD_BAIRRO etc.)
BASICO_VARS = ["v0001", "v0002", "v0003", "v0004", "v0005", "v0006",
               "v0007", "v0008", "v0009"]
BASICO_TERR = ["CD_SETOR", "SITUACAO", "CD_SIT", "CD_TIPO", "AREA_KM2",
               "CD_DIST", "NM_DIST", "CD_SUBDIST", "NM_SUBDIST",
               "CD_BAIRRO", "NM_BAIRRO"]
MALHA_COLS = ["CD_SETOR", "SITUACAO", "CD_SIT", "CD_TIPO", "AREA_KM2",
              "CD_MUN", "NM_MUN", "CD_DIST", "NM_DIST", "CD_SUBDIST",
              "NM_SUBDIST", "CD_BAIRRO", "NM_BAIRRO"]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sniff_encoding(raw: bytes) -> str:
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    try:
        # drop up to 4 trailing bytes so that a multibyte character is not cut
        raw[:-4].decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "latin-1"


def read_zip_csv(zpath: Path) -> pd.DataFrame:
    with zipfile.ZipFile(zpath) as z:
        inner = [n for n in z.namelist() if n.lower().endswith(".csv")]
        assert len(inner) == 1, f"expected 1 CSV in {zpath.name}: {inner}"
        with z.open(inner[0]) as f:
            raw_head = f.read(65536)
        enc = sniff_encoding(raw_head)
        head = raw_head.decode(enc, "replace")
        sep = ";" if head.count(";") > head.count(",") else ","
        with z.open(inner[0]) as f:
            df = pd.read_csv(io.TextIOWrapper(f, encoding=enc), sep=sep,
                             dtype=str, low_memory=False)
        return df, inner[0], sep


def main() -> None:
    staging = Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    log = {
        "extraction_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "municipality_code": MUN,
        "sources": {},
        "outputs": {},
        # "Full-Brazil files kept OUTSIDE the repository (size); recorded hashes allow
        # re-download and verification." / "Territorial filter: CD_MUN == 3304557 (grid)
        # and CD_SETOR prefix == 3304557 (aggregates)." Kept in Portuguese: frozen output.
        "notes": [
            "Arquivos BR-completos mantidos FORA do repositorio (tamanho); "
            "hashes registrados permitem redownload e verificacao.",
            "Filtro territorial: CD_MUN == 3304557 (malha) e prefixo do "
            "CD_SETOR == 3304557 (agregados).",
        ],
    }

    for name, meta in SOURCES.items():
        p = staging / name
        actual = sha256_file(p)
        assert actual == meta["sha256"], f"SHA-256 mismatch in {name}"
        log["sources"][name] = {**meta, "bytes": p.stat().st_size,
                                "sha256_verified": True}

    # ---- waste destination (domicilio2) ----
    df, inner, sep = read_zip_csv(staging / "domicilio2_BR_20250417.zip")
    setor_col = df.columns[0]
    rio = df[df[setor_col].str.startswith(MUN)].copy()
    keep = [setor_col] + [c for c in WASTE_VARS if c in df.columns]
    missing = [v for v in WASTE_VARS if v not in df.columns]
    assert not missing, f"variables missing in domicilio2: {missing}"
    out1 = OUT / "sectors_rio_domicilio2_lixo.csv"
    rio[keep].to_csv(out1, index=False, encoding="utf-8")
    log["outputs"][out1.name] = {
        "inner_file": inner, "sep": sep, "n_sectors_rio": len(rio),
        "columns": keep, "sha256": sha256_file(out1)}
    print(f"domicilio2: {len(df):,} tracts BR -> {len(rio):,} Rio | cols {keep}")

    # ---- basico (includes the territorial hierarchy: CD_BAIRRO etc.) ----
    df, inner, sep = read_zip_csv(staging / "basico_BR_20260520.zip")
    rio = df[df["CD_MUN"] == MUN].copy()
    keep = ([c for c in BASICO_TERR if c in df.columns]
            + [c for c in BASICO_VARS if c in df.columns])
    missing = [v for v in BASICO_VARS if v not in df.columns]
    assert not missing, f"variables missing in basico: {missing}"
    out2 = OUT / "sectors_rio_basico.csv"
    rio[keep].to_csv(out2, index=False, encoding="utf-8")
    log["outputs"][out2.name] = {
        "inner_file": inner, "sep": sep, "n_sectors_rio": len(rio),
        "columns": keep, "sha256": sha256_file(out2)}
    print(f"basico:     {len(df):,} tracts BR -> {len(rio):,} Rio | cols {keep}")

    # ---- tract attributes (streamed, 107 MB) ----
    out3 = OUT / "sectors_rio_malha_atributos.csv"
    src = staging / "BR_setores_CD2022.csv"
    with open(src, "rb") as f:
        raw_head = f.read(65536)
    enc3 = sniff_encoding(raw_head)
    sample = raw_head.decode(enc3, "replace")
    sep3 = ";" if sample.count(";") > sample.count(",") else ","
    n_rio = 0
    with open(src, encoding=enc3, newline="") as f, \
         open(out3, "w", encoding="utf-8", newline="") as g:
        rd = csv.DictReader(f, delimiter=sep3)
        cols = [c for c in MALHA_COLS if c in rd.fieldnames]
        missing = [c for c in MALHA_COLS if c not in rd.fieldnames]
        wr = csv.DictWriter(g, fieldnames=cols)
        wr.writeheader()
        for row in rd:
            if row.get("CD_MUN") == MUN:
                wr.writerow({c: row[c] for c in cols})
                n_rio += 1
    log["outputs"][out3.name] = {
        "sep": sep3, "n_sectors_rio": n_rio, "columns": cols,
        "columns_missing_in_source": missing, "sha256": sha256_file(out3)}
    print(f"attributes: {n_rio:,} tracts Rio | cols {cols} | missing: {missing}")

    (OUT / "extraction_log.json").write_text(
        json.dumps(log, indent=2, ensure_ascii=False), encoding="utf-8")
    print("extraction_log.json written")


if __name__ == "__main__":
    main()
