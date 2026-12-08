"""Download the external official inputs used by the robustness experiments (not redistributed) and verify SHA-256.

  * IBGE Censo 2022 neighbourhood aggregates: literacy; household characteristics part 2
  * Data.Rio / IPP: IPS by administrative region 2016-2024 (table 3726, CC BY 4.0)
Files go to data/external/ (git-ignored). Usage: python experiments/robustness/fetch_official_inputs.py
"""
import hashlib
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "data" / "external"
IBGE = "https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/Agregados_por_Bairro_csv/"
FILES = {
    "Agregados_por_bairros_alfabetizacao_BR.zip": (IBGE + "Agregados_por_bairros_alfabetizacao_BR.zip",
                                                    "0bbdffdb0011182c4845173952548c29993a0832bac18fd1db7a559e0affcf2c"),
    "Agregados_por_bairros_caracteristicas_domicilio2_BR_20250417.zip": (
        IBGE + "Agregados_por_bairros_caracteristicas_domicilio2_BR_20250417.zip",
        "4a4f570003df6e9b549ca3c122713372b420cae251b5f7f0dfe8dacb5a7c186d"),
    "3726.xlsx": ("https://www.arcgis.com/sharing/rest/content/items/918dd39478594792a9cfa7080b84c0b5/data",
                  "22c6e30868d02095cb6e9fd7858e29cb060845fbd07aef627f553da81adcb9e5"),
}


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    ok = True
    for name, (url, sha) in FILES.items():
        p = DEST / name
        if not p.exists():
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (reproducibility script)"})
            p.write_bytes(urllib.request.urlopen(req, timeout=300).read())
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        status = "ok" if h == sha else f"SHA-256 MISMATCH (got {h}); the provider may have revised the file"
        ok &= h == sha
        print(f"{name}: {status}")
        if p.suffix == ".zip":
            zipfile.ZipFile(p).extractall(DEST / p.stem)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
