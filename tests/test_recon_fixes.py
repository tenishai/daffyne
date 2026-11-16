"""One test per round-two reconciliation fix. Each asserts the SQL bulk path
(_bulk_insert) agrees with the Python reference (parse_line) on the specific row
shape that fix changed. Together these pin the delta-0 guarantee at the unit level
(the full-archive recon harness checks it end to end).

Fixes covered:
1. claude non-message event -> kind 'other', role null (was emitting a role-bearing row).
2. claude tool_result with list content -> text = newline-join of sub-block text.
3. pi message with non-list (scalar) content -> NO row (was emitting a stray row).
4. note 17 item 4: the anchoring proof is now "read the file:line from disk, parse
   it, extract the same block, compare" — the stronger proof that the anchor
   (file:line) is right, replacing the old "raw preserves the file's bytes" test
   (the raw column is gone; the transcript stays on disk).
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


def _write(tmp_path: Path, lines: list[str]) -> Path:
    f = tmp_path / "sess.jsonl"
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return f


def _bulk_texts(con, f: Path, source: str = "pi") -> list[str]:
    file = str(f.resolve())
    _bulk_insert(con, source, f)
    return sorted(r[0] or "" for r in con.execute(
        "select text from turns where file=?", [file]).fetchall())


def _py_texts(f: Path, source: str = "pi") -> list[str]:
    file = str(f.resolve())
    return sorted(r["text"] or "" for ln, ev in _read_lines(f)
                  for r in parse_line(source, file, ln, ev))


def test_fix1_claude_nonmessage_kind_other_role_null(con, tmp_path: Path):
    """A claude 'summary' event (no message) -> one 'other' row, role null.
    The SQL path must match: kind 'other', role null."""
    f = _write(tmp_path, [json.dumps(
        {"type": "summary", "sessionId": "s1", "timestamp": "2026-11-11T08:00:00.000Z",
         "cwd": "/p", "summary": "a summary"})])
    file = str(f.resolve())
    # Python reference
    py = [r for ln, ev in _read_lines(f) for r in parse_line(
        "claude-code", file, ln, ev)]
    assert len(py) == 1 and py[0]["kind"] == "other" and py[0]["role"] is None
    # SQL bulk: must emit exactly one row, kind 'other', role null
    _bulk_insert(con, "claude-code", f)
    rows = con.execute(
        "select kind, role from turns where file=? order by line", [file]).fetchall()
    assert len(rows) == 1, f"expected 1 row, got {rows}"
    assert rows[0][0] == "other" and rows[0][1] is None, f"got {rows[0]}"


def test_fix2_claude_tool_result_list_text(con, tmp_path: Path):
    """A claude tool_result whose content is a LIST of sub-blocks -> text is the
    newline-join of the sub-blocks' text. Both paths must agree."""
    inner = [{"type": "text", "text": "first part"},
             {"type": "text", "text": "second part"}]
    content = [{"type": "tool_use", "id": "t1", "name": "bash",
                "input": {"command": "x"}},
               {"type": "tool_result", "tool_use_id": "t1", "content": inner}]
    ev = {"type": "assistant", "sessionId": "s1",
          "timestamp": "2026-11-11T08:00:00.000Z", "cwd": "/p",
          "message": {"role": "assistant", "content": content}}
    f = _write(tmp_path, [json.dumps(ev)])
    assert _bulk_texts(con, f, "claude-code") == _py_texts(f, "claude-code")
    assert any("first part" in t and "second part" in t
               for t in _py_texts(f, "claude-code"))


def test_fix3_pi_scalar_message_no_row(con, tmp_path: Path):
    """A pi message whose content is a scalar (string), not a list -> NO row.
    The SQL path must not emit a stray row."""
    f = _write(tmp_path, [
        json.dumps({"type": "session", "id": "p1",
                    "timestamp": "2026-11-11T00:00:00.000Z", "cwd": "/p"}),
        json.dumps({"type": "message", "id": "m1", "parentId": None,
                    "timestamp": "2026-11-11T10:00:00.000Z",
                    "message": {"role": "user", "content": "a scalar, not a list"}})])
    # Python: the session header -> 1 row; the scalar message -> 0 rows
    py_rows = [r for ln, ev in _read_lines(f) for r in parse_line(
        "pi", str(f.resolve()), ln, ev)]
    assert len(py_rows) == 1 and py_rows[0]["kind"] == "other", \
        f"pi scalar message must yield no row; got {len(py_rows)} rows"
    # SQL bulk must agree: exactly 1 row (the session header)
    file = str(f.resolve())
    _bulk_insert(con, "pi", f)
    rows = con.execute("select kind from turns where file=?", [file]).fetchall()
    assert len(rows) == 1, f"pi scalar message leaked a row: {rows}"


def test_fix4_anchor_reads_source_line(con, tmp_path: Path):
    """note 17 item 4: with the raw column gone, the proof is the stronger one —
    the row's (file, line) anchor opens a line on disk whose parsed block
    reproduces the row's text. The anchor is right, not just that we copied
    bytes. A café line (\u00e9 in the file) must be found by its on-disk line."""
    line = (r'{"type":"message","id":"m1","timestamp":"2026-11-11T10:00:00.000Z",'
            r'"message":{"role":"user","content":[{"type":"text","text":"caf\u00e9"}]}}')
    f = _write(tmp_path, [
        json.dumps({"type": "session", "id": "p1",
                    "timestamp": "2026-11-11T00:00:00.000Z", "cwd": "/p"}),
        line])
    file = str(f.resolve())
    _bulk_insert(con, "pi", f)
    rows = con.execute(
        "select line, text from turns where file=? and text like '%caf%'", [file]).fetchall()
    assert rows, "no row for the café line"
    for line_no, text in rows:
        # read the SOURCE line from disk (the anchor), parse it, extract the
        # block text, and confirm the row's text matches (deNUL'd, here unchanged)
        src_line = f.read_text().splitlines()[line_no - 1]
        ev = json.loads(src_line)
        from daffyne.scan import parse_line as pl
        derived = [r["text"] for r in pl("pi", file, line_no, ev)]
        assert text in derived, \
            f"row text {text!r} not found among source-derived {derived!r}"
