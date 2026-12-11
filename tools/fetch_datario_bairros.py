"""Reproducible extraction of the official DataRio/IPP neighbourhood table.

Source: ArcGIS FeatureServer "Cartografia/Limites_administrativos", layer 4
("Limite de Bairros", CC BY 4.0), attributes only (no geometry). It holds the official
neighbourhood -> administrative region (codra) mapping.

Usage:
    python tools/fetch_datario_bairros.py

Outputs (data/datario/):
    limite_bairros_raw.json         raw response (all pages)
    limite_bairros_attributes.csv   processed attributes
    limite_bairros_query.json       URL, parameters, timestamp, hashes
"""
import csv
import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "data" / "datario"

LAYER = ("https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Cartografia/"
         "Limites_administrativos/FeatureServer/4")
FIELDS = "nome,regiao_adm,codbairro,codra,codbnum,area_plane,rp,cod_rp"


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.read()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()

    pages, offset = [], 0
    while True:
        url = (f"{LAYER}/query?where=1%3D1&outFields={FIELDS}"
               f"&returnGeometry=false&f=json&orderByFields=codbnum"
               f"&resultOffset={offset}")
        raw = get(url)
        page = json.loads(raw)
        feats = page.get("features", [])
        pages.append(page)
        if not feats:
            break
        offset += len(feats)
        if not page.get("exceededTransferLimit"):
            break

    raw_path = OUT / "limite_bairros_raw.json"
    raw_path.write_text(json.dumps(pages, ensure_ascii=False, indent=1),
                        encoding="utf-8")

    rows = []
    for page in pages:
        for feat in page.get("features", []):
            a = feat["attributes"]
            rows.append({
                "codbairro": str(a["codbairro"]).strip(),
                "codbnum": a["codbnum"],
                "nome": str(a["nome"]).strip(),
                "codra": a["codra"],
                "regiao_adm": str(a["regiao_adm"]).strip(),
                "area_plane": str(a["area_plane"]).strip(),
                "rp": str(a["rp"]).strip(),
                "cod_rp": str(a["cod_rp"]).strip(),
            })
    rows.sort(key=lambda r: (r["codra"], r["codbnum"]))

    csv_path = OUT / "limite_bairros_attributes.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    query = {
        "source": "DataRio / IPP - Instituto Pereira Passos",
        "service": LAYER,
        "layer_name": "Limite de Bairros",
        "query_template": f"{LAYER}/query?where=1=1&outFields={FIELDS}"
                          "&returnGeometry=false&f=json&resultOffset=<n>",
        "extraction_timestamp_utc": ts,
        "n_bairros": len(rows),
        "n_ras_distintas": len({r["codra"] for r in rows}),
        "sha256_raw": hashlib.sha256(raw_path.read_bytes()).hexdigest(),
        "sha256_processed": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
        "note": "mapeamento oficial bairro -> RA (codra) do municipio do Rio",  # official neighbourhood -> region map
    }
    (OUT / "limite_bairros_query.json").write_text(
        json.dumps(query, indent=2, ensure_ascii=False), encoding="utf-8")

    ras = sorted({r["codra"] for r in rows})
    print(f"neighbourhoods: {len(rows)} | distinct regions: {len(ras)} -> {ras}")


if __name__ == "__main__":
    main()
