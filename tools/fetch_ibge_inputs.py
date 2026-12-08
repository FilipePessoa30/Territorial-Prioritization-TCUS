"""Download the official IBGE inputs that are not distributed with the public package.

1. Downloads the three national IBGE Census 2022 files listed in tools/extract_ibge_rio.py
   (about 206 MB) to a staging folder outside version control and checks their SHA-256.
2. Extracts the Rio de Janeiro subset (tools/extract_ibge_rio.py).
3. Queries SIDRA table 6892 (tools/fetch_sidra_6892.py).
4. Compares every regenerated file with the frozen snapshot (provenance/snapshot_sha256.json),
   accepting LF or CRLF line endings, and writes it with the line endings of the snapshot.

The distributed provenance records (extraction_log.json, sidra_6892_query.json) are kept;
the logs of this run are written next to them as *_local.json.

Usage:  python tools/fetch_ibge_inputs.py [--staging DIR]
"""
import argparse
import gzip
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from extract_ibge_rio import SOURCES, sha256_file  # noqa: E402

IBGE_DIR = ROOT / "data" / "ibge_2022"
EXTRACTED = ["sectors_rio_basico.csv", "sectors_rio_domicilio2_lixo.csv", "sectors_rio_malha_atributos.csv"]
SIDRA = ["sidra_6892_rio_processed.csv", "sidra_6892_rio_raw.json", "sidra_6892_metadata_raw.json"]
# The frozen copy of the SIDRA metadata holds the gzip-encoded bytes as transmitted in 2026; the
# server may now send it uncompressed. SHA-256 of the decoded content of the frozen copy:
DECODED_SHA256 = {"sidra_6892_metadata_raw.json": "91a76c4d3bfe36d6dca3d91eebbe1b75a08687b6a992ff5db97d53c7ea9edb88"}


def match_snapshot(path: Path, expected: str) -> str:
    """Rewrite a text file with the line endings that reproduce the snapshot hash, if any."""
    b = path.read_bytes()
    lf = b.replace(b"\r\n", b"\n")
    for variant in (b, lf, lf.replace(b"\n", b"\r\n")):
        if hashlib.sha256(variant).hexdigest() == expected:
            if variant != b:
                path.write_bytes(variant)
            return "identical to the frozen snapshot"
    return "DIFFERS from the frozen snapshot (the provider may have revised the file)"


def run_keeping(script, args, keep):
    """Run a tool and keep the distributed copy of the provenance records it overwrites."""
    saved = {k: (IBGE_DIR / k).read_bytes() for k in keep if (IBGE_DIR / k).exists()}
    subprocess.run([sys.executable, str(ROOT / "tools" / script), *args], cwd=ROOT, check=True)
    for k, b in saved.items():
        new = IBGE_DIR / k
        new.replace(new.with_name(new.stem + "_local.json"))
        new.write_bytes(b)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--staging", type=Path, default=ROOT / "data" / "external" / "ibge_staging")
    a = ap.parse_args()
    a.staging.mkdir(parents=True, exist_ok=True)
    for name, meta in SOURCES.items():
        p = a.staging / name
        if not p.exists():
            print(f"downloading {meta['url']}", flush=True)
            req = urllib.request.Request(meta["url"], headers={"User-Agent": "reproducibility-script"})
            with urllib.request.urlopen(req, timeout=600) as r, open(p.with_suffix(".part"), "wb") as f:
                shutil.copyfileobj(r, f)
            p.with_suffix(".part").replace(p)
        h = sha256_file(p)
        if h != meta["sha256"]:
            raise SystemExit(f"{name}: SHA-256 {h} differs from {meta['sha256']}; the provider may have revised the file")
        print(f"{name}: SHA-256 verified")

    run_keeping("extract_ibge_rio.py", [str(a.staging)], ["extraction_log.json"])
    run_keeping("fetch_sidra_6892.py", [], ["sidra_6892_query.json"])

    snap = json.loads((ROOT / "provenance" / "snapshot_sha256.json").read_text())
    ok = True
    for name in EXTRACTED + SIDRA:
        rel = f"data/ibge_2022/{name}"
        status = match_snapshot(ROOT / rel, snap[rel])
        if not status.startswith("identical") and name in DECODED_SHA256:
            p = ROOT / rel
            b = p.read_bytes()
            try:
                b = gzip.decompress(b)
            except OSError:
                pass
            if hashlib.sha256(b).hexdigest() == DECODED_SHA256[name]:
                # same content, different transfer encoding: keep it apart so the snapshot copy stays absent
                p.replace(p.with_name(p.stem + "_local.json"))
                status = "same content as the frozen snapshot (different transfer encoding); kept as *_local.json"
        ok &= status.startswith(("identical", "same content"))
        print(f"{rel}: {status}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
