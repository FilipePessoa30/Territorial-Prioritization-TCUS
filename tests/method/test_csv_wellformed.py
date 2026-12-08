"""Every distributed CSV table is well formed: each row has as many fields as its header."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("results", "data", "config", "provenance")


def test_all_csv_tables_have_consistent_field_counts():
    checked, bad = 0, []
    for folder in FOLDERS:
        for p in sorted((ROOT / folder).rglob("*.csv")):
            with open(p, encoding="utf-8-sig", newline="") as f:
                rows = [r for r in csv.reader(f) if r]
            checked += 1
            widths = {len(r) for r in rows}
            if len(widths) > 1:
                bad.append(f"{p.relative_to(ROOT).as_posix()}: field counts {sorted(widths)}")
    assert checked > 0
    assert not bad, "malformed CSV tables:\n" + "\n".join(bad)
