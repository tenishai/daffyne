"""Proof of path A (handoff/04-from-ember.md): the four FTS cases as pytest.

  1. an index can be created            3. the index works on read-only reopen
  2. BM25 search finds a phrase         4. rebuild-after-scan makes new rows findable

These pin the one capability the design wants (found-with-provenance, BM25 preferred)
and the two runtime properties the contract depends on (read-only access, rebuild).
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from daffyne.scan import SCHEMA, scan_roots

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture()
def db(tmp_path: Path) -> str:
    p = str(tmp_path / "d.duckdb")
    c = duckdb.connect(p)
    c.execute("LOAD fts")
    c.execute(SCHEMA)
    c.close()
    return p


def _rooted_text() -> str:
    # a phrase that occurs exactly once in the fixtures
    return "laurel stays rooted"


def test_1_fts_index_can_be_created(db):
    con = duckdb.connect(db)
    con.execute("LOAD fts")
    scan_roots(con, {"claude-code": [FIX / "claude"], "pi": [FIX / "pi"]})
    con.execute("PRAGMA create_fts_index('turns','turn_id','text')")
    # the index exists: the scalar form of match_bm25 is callable
    con.execute("select fts_main_turns.match_bm25(turn_id, 'x') from turns limit 0")
    con.close()


def test_2_bm25_finds_phrase_with_provenance(db):
    con = duckdb.connect(db)
    con.execute("LOAD fts")
    scan_roots(con, {"claude-code": [FIX / "claude"], "pi": [FIX / "pi"]})
    con.execute("PRAGMA create_fts_index('turns','turn_id','text')")
    q = " ".join(_rooted_text().lower().split())
    rows = con.execute(
        "select file, line from turns "
        "where fts_main_turns.match_bm25(turn_id, ?) is not null order by line",
        [q],
    ).fetchall()
    con.close()
    # found, and pointing at the file/line where the phrase lives
    assert rows
    f, line = rows[0]
    assert f.endswith("session-2.jsonl")
    assert line == 2
    # provenance: the raw text at that line contains the phrase
    ev_line = open(f).readlines()[line - 1]
    assert "laurel stays rooted" in ev_line


def test_3_index_works_on_read_only_reopen(db):
    con = duckdb.connect(db)
    con.execute("LOAD fts")
    scan_roots(con, {"claude-code": [FIX / "claude"], "pi": [FIX / "pi"]})
    con.execute("PRAGMA create_fts_index('turns','turn_id','text')")
    con.close()
    con2 = duckdb.connect(db, read_only=True)
    con2.execute("LOAD fts")
    q = " ".join(_rooted_text().lower().split())
    rows = con2.execute(
        "select file, line from turns "
        "where fts_main_turns.match_bm25(turn_id, ?) is not null",
        [q],
    ).fetchall()
    con2.close()
    assert rows == [(str(FIX / "claude/proj-gojira/session-2.jsonl"), 2)]


def test_4_rebuild_after_scan_makes_new_rows_findable(db):
    import json
    import shutil
    import tempfile
    # work on a copy so the shipped fixture is never mutated
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        shutil.copytree(FIX, root / "fixtures")
        con = duckdb.connect(db)
        con.execute("LOAD fts")
        roots = {"claude-code": [root / "fixtures/claude"], "pi": [root / "fixtures/pi"]}
        scan_roots(con, roots)
        con.execute("PRAGMA create_fts_index('turns','turn_id','text')")
        assert con.execute(
            "select 1 from turns where fts_main_turns.match_bm25(turn_id, 'quokka') is not null"
        ).fetchall() == []
        # append a new line holding the new word, then scan + rebuild
        pi_file = root / "fixtures/pi/slug-1/2026-11-11T00-00-00-000Z_abc.jsonl"
        with pi_file.open("a") as f:
            f.write(json.dumps(
                {"type": "message", "id": "zz", "parentId": "yy",
                 "timestamp": "2026-11-11T12:00:00.000Z",
                 "message": {"role": "user",
                             "content": [{"type": "text", "text": "appended turn quokka"}]}}
            ) + "\n")
        scan_roots(con, roots)
        con.execute("PRAGMA drop_fts_index('turns')")
        con.execute("PRAGMA create_fts_index('turns','turn_id','text')")
        rows = con.execute(
            "select file, line, text from turns "
            "where fts_main_turns.match_bm25(turn_id, 'quokka') is not null"
        ).fetchall()
        con.close()
    assert len(rows) == 1
    assert rows[0][2].endswith("appended turn quokka")


def test_fallback_ilike_when_no_fts(db, monkeypatch):
    """Path A fallback: when the extension is unavailable, recall still finds the
    phrase (ILIKE) and orders by ts desc — found-with-provenance without BM25."""
    from daffyne import recall as R
    con = duckdb.connect(db)
    con.execute(SCHEMA)  # no LOAD fts
    scan_roots(con, {"claude-code": [FIX / "claude"], "pi": [FIX / "pi"]})
    rows = R.recall(con, _rooted_text())
    con.close()
    assert len(rows) == 1
    assert rows[0]["file"].endswith("session-2.jsonl")
    assert rows[0]["line"] == 2
