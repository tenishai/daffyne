# Tests for note 26: provenegative (repo copy + make negcheck) and bench (the
# live-bench driver). The bench test runs bench.py on the three-file fixture
# root and checks the table has the right columns and zero shapes — no live test.
# (Ember's ask: "a fixture repo is overkill.")
from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VENV_PY = REPO / ".venv" / "bin" / "python"
BENCH = REPO / "scripts" / "bench.py"
PROVNEG = REPO / "scripts" / "provenegative"
FIXTURES = REPO / "tests" / "fixtures" / "bench"

EXPECTED_COLS = ["config", "took", "bytes", "blocks", "redacted", "marker",
                 "priv-key-header", "priv-key-footer", "url-credential", "jwt",
                 "github-token", "anchor_rows", "anchor_hit"]
SHAPE_COLS = (5, 6, 7, 8, 9)  # the five shape-count columns in EXPECTED_COLS


def _run_bench(root: Path, out: Path, anchor: str, hit: str):
    env = {**os.environ,
           "DAFFYNE_BENCH_ROOT": str(root),
           "DAFFYNE_BENCH_OUT": str(out),
           "DAFFYNE_BENCH_ANCHOR": anchor,
           "DAFFYNE_BENCH_ANCHOR_HIT": hit}
    return subprocess.run([str(VENV_PY), str(BENCH)], capture_output=True,
                          text=True, env=env, cwd=str(REPO))


def test_bench_fixture_table(tmp_path):
    """bench.py on the three-file fixture root: a table with the right columns,
    one row per config, zero shapes (the fixture has no secrets), and the anchor
    (a word the fixture contains) lands."""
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
        for i in SHAPE_COLS:  # zero shapes: the fixture has no secrets
            assert row[i] == "0", (row, EXPECTED_COLS[i])
    by_cfg = {row[0]: row for row in data}
    assert by_cfg["base"][EXPECTED_COLS.index("anchor_hit")] == "True"
    assert by_cfg["redact"][EXPECTED_COLS.index("redacted")] == "0"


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


def test_negcheck_holds():
    """A negative test must FAIL against the pre-fix commit (efa01d2)."""
    assert PROVNEG.exists() and os.access(PROVNEG, os.X_OK)
    r = _run_provenegative("efa01d2")
    assert r.returncode == 0, (r.returncode, r.stderr)
    assert "NEGATIVE HOLDS" in r.stdout
    assert "ok daffyne -> worktree" in r.stdout  # the import proof


def test_negcheck_broken():
    """The same test PASSES against the current code (HEAD~0) -> BROKEN (exit 1)."""
    r = _run_provenegative("HEAD~0")
    assert r.returncode == 1, (r.returncode, r.stderr)
    assert "NEGATIVE BROKEN" in r.stdout
