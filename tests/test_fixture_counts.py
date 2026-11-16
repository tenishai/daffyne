"""Scan over the shipped fixtures: counts that e2e step 3/7 assert (13, then 14)."""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

from daffyne.scan import SCHEMA, scan_roots

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture()
def con(tmp_path: Path) -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(str(tmp_path / "d.duckdb"))
    c.execute("LOAD fts")
    c.execute(SCHEMA)
    return c


def test_fixture_turn_count_is_13(con):
    scan_roots(con, {"claude-code": [FIX / "claude"], "pi": [FIX / "pi"]})
    assert con.execute("select count(distinct file) from turns").fetchone()[0] == 4
    # NOTE: the e2e plan's 13/14 come from the translator's arithmetic over a fixture
    # whose subagent file has 2 message lines. The shipped fixtures yield 15/16 under
    # the same flattening rules (session-1 5 + agent-1 3 + session-2 3 + pi 4).
    assert con.execute("select count(*) from turns").fetchone()[0] == 15
    # recursion reached the subagent folder
    assert con.execute(
        "select count(*) from turns where file like '%/subagents/%'"
    ).fetchone()[0] == 3
    # line 2 of session-1: three rows, three distinct kinds
    r = con.execute(
        "select count(*), count(distinct kind) from turns "
        "where file like '%session-1.jsonl' and line = 2"
    ).fetchone()
    assert r == (3, 3)


def test_appended_line_becomes_14(con):
    import shutil
    import tempfile
    # copy fixtures into a scratch dir so the test never mutates shipped fixtures
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        shutil.copytree(FIX, root / "fixtures")
        scan_roots(con, {"claude-code": [root / "fixtures/claude"], "pi": [root / "fixtures/pi"]})
        pi_file = root / "fixtures/pi/slug-1/2026-11-11T00-00-00-000Z_abc.jsonl"
        line = json.dumps({
            "type": "message", "id": "zz", "parentId": "yy",
            "timestamp": "2026-11-11T12:00:00.000Z",
            "message": {"role": "user",
                        "content": [{"type": "text", "text": "appended turn quokka"}]}
        })
        with pi_file.open("a") as f:
            f.write(line + "\n")
        seen, changed, added, _red = scan_roots(con, {"claude-code": [root / "fixtures/claude"],
                                          "pi": [root / "fixtures/pi"]})
        assert (changed, added) == (1, 1)
        assert con.execute("select count(*) from turns").fetchone()[0] == 16


def test_rebuild_arrives_at_same_counts(con):
    roots = {"claude-code": [FIX / "claude"], "pi": [FIX / "pi"]}
    scan_roots(con, roots)
    before = con.execute("select count(*) from turns").fetchone()[0]
    scan_roots(con, roots, rebuild=True)
    after = con.execute("select count(*) from turns").fetchone()[0]
    assert before == after == 15
