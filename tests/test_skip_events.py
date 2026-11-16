"""note 16 item 2: skip_events (default [progress, queue-operation]) is applied at
scan time — the event is still counted in `files seen` but emits no row. The
fixture carries one progress and one queue-operation event plus real message turns."""
from __future__ import annotations

import json
from pathlib import Path

import duckdb

from daffyne.config import Config
from daffyne.scan import SCHEMA, scan_roots, parse_line
from daffyne.recall import recall


def _write_skip_fixture(tmp_path: Path) -> Path:
    d = tmp_path / "proj-skip"
    d.mkdir(parents=True)
    f = d / "sess-skip.jsonl"
    ts0 = "2026-06-01T10:00:00.000Z"
    ts1 = "2026-06-01T10:00:01.000Z"
    lines = [
        {"type": "user", "sessionId": "s", "cwd": "/p", "timestamp": ts0,
         "message": {"role": "user", "content": "a real question about coalescing"}},
        {"type": "assistant", "sessionId": "s", "cwd": "/p", "timestamp": ts1,
         "message": {"role": "assistant",
                     "content": [{"type": "text", "text": "answering coalescing"}]}},
        # the mechanics a real transcript carries (and that we skip):
        {"type": "progress", "sessionId": "s"},
        {"type": "queue-operation", "sessionId": "s"},
    ]
    f.write_text("\n".join(json.dumps(e) for e in lines) + "\n")
    return f


def test_progress_and_queue_op_emit_no_row_by_default(tmp_path):
    f = _write_skip_fixture(tmp_path)
    con = duckdb.connect(str(tmp_path / "d.duckdb"))
    con.execute("LOAD fts")
    con.execute(SCHEMA)
    # default config skip_events
    cfg = Config.load(None)
    scan_roots(con, {"claude-code": [f.parent]}, skip=cfg.skip_events)
    types = {t for (t,) in con.execute(
        "select distinct event_type from turns").fetchall()}
    assert "progress" not in types
    assert "queue-operation" not in types
    # the real turns are still there
    n = con.execute(
        "select count(*) from turns where event_type in ('user','assistant')"
    ).fetchone()[0]
    assert n == 2
    con.close()


def test_skip_events_empty_indexes_everything(tmp_path):
    f = _write_skip_fixture(tmp_path)
    con = duckdb.connect(str(tmp_path / "d.duckdb"))
    con.execute("LOAD fts")
    con.execute(SCHEMA)
    scan_roots(con, {"claude-code": [f.parent]}, skip=[])  # skip nothing
    types = {t for (t,) in con.execute("select distinct event_type from turns").fetchall()}
    assert "progress" in types and "queue-operation" in types
    con.close()


def test_duplicated_user_sentence_appears_once(tmp_path):
    # the queue-operation repeat of a user turn (the duplication Ember saw): with the
    # default skip, the queue-operation copy emits no row, so recall shows the
    # sentence exactly once (from the real user turn).
    f = _write_skip_fixture(tmp_path)
    con = duckdb.connect(str(tmp_path / "d.duckdb"))
    con.execute("LOAD fts")
    con.execute(SCHEMA)
    cfg = Config.load(None)
    scan_roots(con, {"claude-code": [f.parent]}, skip=cfg.skip_events)
    con.execute("PRAGMA create_fts_index('turns','turn_id','text')")
    hits = recall(con, "coalescing")
    assert sum("real question about coalescing" in r["text"] for r in hits) == 1
    con.close()


def test_parse_line_path_also_skips(tmp_path):
    # the per-row Python path applies the same skip (via _skip_rows)
    f = _write_skip_fixture(tmp_path)
    from daffyne.scan import _skip_rows, _read_lines
    fr = str(f)
    rows = [r for ln, ev in _read_lines(f) for r in parse_line("claude-code", fr, ln, ev)]
    kept = _skip_rows(rows, ["progress", "queue-operation"])
    assert all(r["event_type"] not in ("progress", "queue-operation") for r in kept)
    assert len(kept) < len(rows)
