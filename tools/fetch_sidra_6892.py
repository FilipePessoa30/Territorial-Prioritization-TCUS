"""Reproducible extraction of IBGE SIDRA table 6892 (Census 2022) for Rio de Janeiro.

Table 6892: occupied permanent private households by waste destination
("Domicilios particulares permanentes ocupados, por destino do lixo").
Variable 381; classification 67 (waste destination); level N6 (municipality) 3304557.

Usage:
    python tools/fetch_sidra_6892.py

Outputs (data/ibge_2022/):
    sidra_6892_rio_raw.json        raw API response (bytes as received)
    sidra_6892_rio_processed.csv   processed categories (no manual transcription)
    sidra_6892_query.json          URL, parameters, timestamp, hashes
Text written to sidra_6892_query.json keeps its original wording.
"""
import csv
import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
OUT_DIR = BASE / "data" / "ibge_2022"

API_URL = ("https://apisidra.ibge.gov.br/values"
           "/t/6892/n6/3304557/v/381/p/2022/c67/all?formato=json")
META_URL = "https://servicodados.ibge.gov.br/api/v3/agregados/6892/metadados"


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()

    raw = fetch(API_URL)
    meta_raw = fetch(META_URL)

    raw_path = OUT_DIR / "sidra_6892_rio_raw.json"
    raw_path.write_bytes(raw)

    rows = json.loads(raw)
    header, records = rows[0], rows[1:]

    processed_path = OUT_DIR / "sidra_6892_rio_processed.csv"
    with open(processed_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["category_code", "category_name", "value_households",
                    "municipality_code", "municipality_name", "period",
                    "variable_code", "variable_name", "unit"])
        for rec in records:
            w.writerow([
                rec["D4C"], rec["D4N"],           # classification 67 (destination)
                rec["V"],                          # value
                rec["D1C"], rec["D1N"],            # municipality
                rec["D3C"],                        # period (year)
                rec["D2C"], rec["D2N"],            # variable
                rec["MU"] if "MU" in rec else rec.get("MN", ""),
            ])

    # Portuguese values are the official SIDRA names, plus access_method: "SIDRA API
    # (reproducible query, no manual transcription)". Kept as written: frozen output.
    query = {
        "table": 6892,
        "table_name": ("Domicilios particulares permanentes ocupados, "
                       "por destino do lixo (Censo Demografico 2022)"),
        "api_url": API_URL,
        "metadata_url": META_URL,
        "variable": {"code": 381,
                     "name": "Domicilios particulares permanentes ocupados"},
        "classification": {"code": 67, "name": "Destino do lixo"},
        "territorial_level": "N6 (municipio)",
        "municipality_code": 3304557,
        "municipality_name": "Rio de Janeiro (RJ)",
        "period": 2022,
        "extraction_timestamp_utc": ts,
        "sha256_raw": hashlib.sha256(raw).hexdigest(),
        "sha256_processed": hashlib.sha256(processed_path.read_bytes()).hexdigest(),
        "sha256_metadata": hashlib.sha256(meta_raw).hexdigest(),
        "n_records": len(records),
        "source_organization": "IBGE - Instituto Brasileiro de Geografia e Estatistica",
        "access_method": "API SIDRA (consulta reproduzivel, sem transcricao manual)",
    }
    (OUT_DIR / "sidra_6892_query.json").write_text(
        json.dumps(query, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT_DIR / "sidra_6892_metadata_raw.json").write_bytes(meta_raw)

    print(f"extracted at {ts}")
    for rec in records:
        print(f"  [{rec['D4C']}] {rec['D4N'][:58]:58s} = {rec['V']:>10s}")
    print(f"raw sha256: {query['sha256_raw'][:16]}…  ({len(records)} records)")


if __name__ == "__main__":
    main()
