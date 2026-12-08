"""Public-package support for the test suite.

Some inputs are not distributed publicly (see provenance/not_distributed.json). A test
that fails only because one of those files is absent is reported as SKIPPED with that
reason, instead of FAILED. The same applies to a test that reaches a component withheld
for disclosure control (tcus.model.RestrictedComponentError). Any other failure, including
a missing file that is not on the list, is reported as usual. In the authors' complete
environment nothing is skipped by this hook.
"""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_LIST = ROOT / "provenance" / "not_distributed.json"
NOT_DISTRIBUTED = {}
if _LIST.exists():
    NOT_DISTRIBUTED = json.loads(_LIST.read_text(encoding="utf-8"))["files"]


def _absent_listed_file(excinfo):
    """Return the listed path if the error is a missing not-distributed file."""
    exc = excinfo.value
    candidates = []
    if isinstance(exc, FileNotFoundError):
        candidates.append(str(getattr(exc, "filename", "") or ""))
        candidates.append(str(exc))
    elif isinstance(exc, AssertionError):
        candidates.append(str(exc))   # test_snapshot reports the path as the assertion message
    else:
        return None
    for rel in NOT_DISTRIBUTED:
        if (ROOT / rel).exists():
            continue
        tail = rel.replace("/", "\\"), rel
        if any(t in c for c in candidates for t in tail):
            return rel
    return None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.failed and call.excinfo is not None and call.excinfo.typename == "RestrictedComponentError":
        rep.outcome = "skipped"
        rep.longrepr = (str(item.fspath), item.location[1] or 0,
                        "Skipped: restricted component (disclosure control): " + str(call.excinfo.value).split(":")[0])
        return
    if rep.failed and call.excinfo is not None and NOT_DISTRIBUTED:
        rel = _absent_listed_file(call.excinfo)
        if rel is not None:
            rep.outcome = "skipped"
            how = NOT_DISTRIBUTED[rel]["regenerated_by"]
            hint = {"fetch": "obtain it with 'python reproduce.py fetch'",
                    "prepare": "regenerate it with 'python reproduce.py prepare'",
                    "restricted": "restricted (disclosure control); not regenerable with the public package",
                    "not needed": "not needed by the code"}.get(how, how)
            reason = (f"input not distributed in the public package: {rel} "
                      f"({NOT_DISTRIBUTED[rel]['reason']}); {hint}")
            rep.longrepr = (str(item.fspath), item.location[1] or 0, "Skipped: " + reason)
