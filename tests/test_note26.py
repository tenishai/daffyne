# Tests for note 26: provenegative (repo copy + make negcheck) and bench (the
# live-bench driver). The bench test runs bench.py on the three-file fixture
# root and checks the table has the right columns and zero shapes — no live test.
# (Ember's ask: "a fixture repo is overkill.")
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
VENV_PY = REPO / ".venv" / "bin" / "python"
BENCH = REPO / "scripts" / "bench.py"
PROVNEG = REPO / "scripts" / "provenegative"
FIXTURES = REPO / "tests" / "fixtures" / "bench"

EXPECTED_COLS = ["config", "took", "bytes", "blocks", "redacted", "marker",
                 "priv-key-header", "priv-key-footer", "url-credential", "jwt",
                 "github-token", "anchor_rows", "anchor_hit"]
SHAPE_COLS = (6, 7, 8, 9, 10)  # the five shape-count columns in EXPECTED_COLS


def _run_bench(root: Path, out: Path, anchor: str, hit: str):
    env = {**os.environ,
           "DAFFYNE_BENCH_ROOT": str(root),
           "DAFFYNE_BENCH_OUT": str(out),
           "DAFFYNE_BENCH_ANCHOR": anchor,
           "DAFFYNE_BENCH_ANCHOR_HIT": hit}
    return subprocess.run([str(VENV_PY), str(BENCH)], capture_output=True,
                          text=True, env=env, cwd=str(REPO))


def test_bench_fixture_table(tmp_path):
    """bench.py on the fixture root: one of each secret shape (secret-shapes.jsonl)
    must read 1 on every shape column in `base` and 0 in `redact` (the redactor
    kills all five, note 27 item 1), the table has the right columns, and the
    anchor lands."""
    out = tmp_path / "bench.duckdb"
    r = _run_bench(FIXTURES, out, "deploy", "deploy")
    assert r.returncode == 0, r.stderr
    lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
    # the table is the last 6 non-empty lines: header, dashes, 4 config rows
    table = lines[-6:]
    header = table[0].split()
    assert header == EXPECTED_COLS, header
    assert set(table[1]) <= {"-", " "}, repr(table[1])  # the separator row
    data = [ln.split() for ln in table[2:]]
    assert len(data) == 4, data
    for row in data:
        assert len(row) == len(EXPECTED_COLS), row
    by_cfg = {row[0]: row for row in data}
    base = by_cfg["base"]
    red = by_cfg["redact"]
    for i in SHAPE_COLS:  # one of each shape -> base sees 1, a well-redacted build 0
        assert base[i] == "1", (base, EXPECTED_COLS[i])
        assert red[i] == "0", (red, EXPECTED_COLS[i])
    assert base[EXPECTED_COLS.index("anchor_hit")] == "True"
    assert red[EXPECTED_COLS.index("redacted")] == "4"  # the four secret rows changed


def test_redactor_output_guard():
    """note 27 item 1: a residue pattern must never match the redactor's own
    output — a leak check that agrees with the redactor's *output* is useless.
    For each shape: redact a synthetic sample, then assert the RE2-stripped
    residue pattern (the one the bench counts) does NOT match the result."""
    from daffyne import redact
    for name, pat in redact.shape_patterns().items():
        redacted = redact.redact(redact.shape_sample(name))
        assert redacted is not None
        assert not re.search(pat, redacted), (
            f"residue pattern for {name} matched the redactor's own output {redacted!r}")


def test_redactor_output_guard_is_live():
    r"""Prove the guard is not vacuous: with the PRE-note-27 residue
    (the value class `[^@\s]+`, no `[` exclusion) the url-credential sample's
    redacted form `postgres://u:[redacted:url-credential]@h` WOULD match — the
    exclusion is what makes the signal real (this is the defect that dead the
    column)."""
    from daffyne import redact
    redacted = redact.redact(redact.shape_sample("url-credential"))
    pre_fix = r"[a-z][a-z0-9+.\-]*://[^/\s:@]+:[^@\s]+@"  # the dead (pre-27) residue
    assert re.search(pre_fix, redacted)  # the pre-fix residue DID count the marker
    assert not re.search(redact.shape_patterns()["url-credential"], redacted)


def test_bench_requires_env():
    r = subprocess.run([str(VENV_PY), str(BENCH)], capture_output=True, text=True,
                       env={k: v for k, v in os.environ.items()
                            if not k.startswith("DAFFYNE_BENCH")})
    assert r.returncode == 2
    assert "DAFFYNE_BENCH_ROOT" in (r.stderr + r.stdout)


def _run_provenegative(commit: str):
    """Run the repo copy of provenegative against a commit. It checks out a
    THROWAWAY worktree at <commit> and runs the test from inside it; the tool
    itself is the live (new) copy, which is what makes a not-yet-committed
    commit runnable (the worktree contains the repo's current working files)."""
    return subprocess.run(
        [str(VENV_PY), str(PROVNEG), str(REPO), commit, "daffyne",
         "tests/test_note19.py", "-k", "url_credential"],
        capture_output=True, text=True, cwd=str(REPO))


@pytest.mark.negcheck
def test_negcheck_holds():
    """A negative test must FAIL against the pre-fix commit (efa01d2).

    Marked `negcheck`: an integration test of the provenegative TOOL (it builds a
    worktree + a venv + installs the package — seconds of setup), not of Daffyne,
    so `make check` excludes it (note 27 item 3) and `make check-tools` runs it
    alone."""
    assert PROVNEG.exists() and os.access(PROVNEG, os.X_OK)
    r = _run_provenegative("efa01d2")
    assert r.returncode == 0, (r.returncode, r.stderr)
    assert "NEGATIVE HOLDS" in r.stdout
    assert "ok daffyne -> worktree" in r.stdout  # the import proof


@pytest.mark.negcheck
def test_negcheck_broken():
    """The same test PASSES against the current code (HEAD~0) -> BROKEN (exit 1).
    Marked `negcheck` (an integration test of the tool, not Daffyne; note 27 item 3)."""
    r = _run_provenegative("HEAD~0")
    assert r.returncode == 1, (r.returncode, r.stderr)
    assert "NEGATIVE BROKEN" in r.stdout
