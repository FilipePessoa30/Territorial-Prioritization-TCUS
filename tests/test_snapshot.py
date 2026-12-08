"""Checks that the packaged data match the original frozen snapshot."""
import hashlib, json
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parents[1]
_ND = ROOT / "provenance/not_distributed.json"
_NDJ = json.loads(_ND.read_text(encoding="utf-8")) if _ND.exists() else {}
NOT_DISTRIBUTED = set(_NDJ.get("files", {}))
# files distributed in a documented modified form (e.g. a column removed for licensing)
VARIANTS = {p: v["sha256"] for p, v in _NDJ.get("distributed_variants", {}).items()}


def _check(paths):
    """Verify every present file; return files that are absent but listed as not distributed."""
    changed, unlisted_missing, listed_missing = [], [], []
    for path in paths:
        p = ROOT / path
        if not p.is_file():
            (listed_missing if path in NOT_DISTRIBUTED else unlisted_missing).append(path)
        else:
            yield path, p.read_bytes()
    _check.result = (changed, unlisted_missing, listed_missing)


def test_snapshot_hashes():
    hashes = json.loads((ROOT / "provenance/snapshot_sha256.json").read_text())
    assert hashes
    changed = [path for path, b in _check(hashes)
               if hashlib.sha256(b).hexdigest() not in {hashes[path], VARIANTS.get(path)}]
    _, unlisted_missing, listed_missing = _check.result
    assert not changed, f"changed: {changed}"
    assert not unlisted_missing, f"missing: {unlisted_missing}"
    if listed_missing:
        pytest.skip(f"{len(hashes) - len(listed_missing)}/{len(hashes)} snapshot files verified; "
                    f"{len(listed_missing)} not distributed in the public package (provenance/not_distributed.json)")


