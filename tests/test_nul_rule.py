"""NUL-byte edge case: U+0000 is replaced with U+FFFD at ingest in BOTH paths, so
the count gate holds at strict delta-0 by construction (DuckDB's JSON reader and
json.loads treat embedded NULs differently - one drops it, one keeps it). A NUL is
not searchable, so recall loses nothing.

The test builds its own temp transcript (never the shipped fixtures, whose counts
other tests assert) with a line whose text contains a \\u0000 escape, indexes it via
the per-file SQL bulk path, and compares against the Python parse_line reference.
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

from daffyne.scan import SCHEMA, _bulk_insert, parse_line, _read_lines


@pytest.fixture()
def con() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect()
    c.execute(SCHEMA)
    return c


def _write_pi(tmp_path: Path) -> Path:
    f = tmp_path / "nul-sess.jsonl"
    lines = [
        # session header
        json.dumps({"type": "session", "id": "n1", "timestamp":
                    "2026-11-11T00:00:00.000Z", "cwd": "/Users/dev/nul"}),
        # user message whose text contains a NUL (\u0000 escape in the file bytes)
        json.dumps({"type": "message", "id": "m1", "parentId": None,
                    "timestamp": "2026-11-11T10:00:00.000Z",
                    "message": {"role": "user",
                                "content": [{"type": "text",
                                             "text": "p\u0000thon pla\u0000ground"}]}}),
        # assistant message, no NUL (control)
        json.dumps({"type": "message", "id": "m2", "parentId": "m1",
                    "timestamp": "2026-11-11T10:00:05.000Z",
                    "message": {"role": "assistant",
                                "content": [{"type": "text", "text": "clean line"}]}}),
    ]
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return f


def test_nul_replaced_in_both_paths_delta0(con, tmp_path: Path):
    f = _write_pi(tmp_path)
    file = str(f.resolve())

    # Python reference path
    py_rows = [r for ln, ev in _read_lines(f) for r in parse_line("pi", file, ln, ev)]
    py_by_line_kind = {
        (r["line"], r["kind"]): r["text"] for r in py_rows
    }
    # the NUL line must be deNUL'd in the reference (no U+0000 in text)
    assert all("\x00" not in r["text"] for r in py_rows), \
        "Python path must replace NUL in text"

    # SQL bulk path
    _bulk_insert(con, "pi", f)
    bulk = con.execute(
        "select line, kind, text from turns where file=? order by line, kind",
        [file]).fetchall()

    # 1) no NUL anywhere in the SQL-path text
    assert all("\x00" not in (b[2] or "") for b in bulk), \
        "SQL path must replace NUL in text"

    # 2) the NUL line's text contains the replacement char, in BOTH paths
    py_nul = [r for r in py_rows if "\ufffd" in (r["text"] or "")]
    bulk_nul = [b for b in bulk if "\ufffd" in (b[2] or "")]
    assert py_nul, "Python path should carry U+FFFD where the NUL was"
    assert bulk_nul, "SQL path should carry U+FFFD where the NUL was"
    assert sorted(r["text"] for r in py_nul) == sorted(b[2] for b in bulk_nul), \
        "the deNUL'd text must be identical across both paths"

    # 3) strict set-equality over every row (line, kind, text)
    py_set = {(ln, k, t) for (ln, k), t in py_by_line_kind.items()}
    bulk_set = {(b[0], b[1], b[2]) for b in bulk}
    assert py_set == bulk_set, (
        f"delta-0 violated: py-only={sorted(py_set - bulk_set)} "
        f"bulk-only={sorted(bulk_set - py_set)}")


def test_nul_anchor_reads_source_line(con, tmp_path: Path):
    """note 17 item 4: with the raw column gone, the anchoring proof is the
    STRONGER one — read the file:line from disk, parse it, extract the same
    block, and compare its text to the row's text (deNUL'd). The anchor
    (file:line) is right, not just that we copied bytes."""
    f = _write_pi(tmp_path)
    file = str(f.resolve())
    _bulk_insert(con, "pi", f)
    rows = con.execute(
        "select line, text from turns where file=? and text like '%\ufffd%'",
        [file]).fetchall()
    assert rows, "no row for the NUL line"
    for line, text in rows:
        # read the SOURCE line from disk (the anchor `daffyne show` would open),
        # parse it, and the deNUL'd text must agree with the row's text
        src_line = f.read_text().splitlines()[line - 1]
        ev = json.loads(src_line)
        # re-derive the block text the same way parse_line does and compare
        from daffyne.scan import parse_line as pl
        derived = [r["text"] for r in pl("pi", file, line, ev)]
        assert any(text == d for d in derived), \
            f"row text {text!r} not found among source-derived {derived!r}"
