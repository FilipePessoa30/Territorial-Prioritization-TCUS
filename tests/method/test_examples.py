"""The engineering example (artificial instance, no census input) runs and agrees with enumeration."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_synthetic_certification_example():
    r = subprocess.run([sys.executable, str(ROOT / "examples" / "synthetic_certification.py")],
                       capture_output=True, text=True, cwd=ROOT, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "ARTIFICIAL INSTANCE" in r.stdout
    assert "incomparability_by_feasible_reversal" in r.stdout
    assert "All classifications agree with full enumeration." in r.stdout
