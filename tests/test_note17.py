"""note 17: kind filter, title extraction, daffyne show, ILIKE escaping, and the
expanded default skip list."""
from __future__ import annotations

import duckdb
from pathlib import Path

from daffyne.recall import recall
from daffyne.scan import SCHEMA, scan_roots, _other_text
from daffyne.config import DEFAULTS

FIX = Path(__file__).parent / "fixtures"


def _con(tmp_path: Path):
    c = duckdb.connect(str(tmp_path / "d.duckdb"))
    c.execute("LOAD fts")
    c.execute(SCHEMA)
    return c


# ---- item 3: --kind filter --------------------------------------------------

def test_kind_filter_restricts_to_kinds(tmp_path):
    con = _con(tmp_path)
    scan_roots(con, {"claude-code": [FIX / "claude"]})
    # with no kind filter, recall returns a mix of kinds
    allrows = recall(con, "build")
    # restrict to tool_use only
    tu = recall(con, "build", kind="tool_use")
    assert all(r["kind"] == "tool_use" for r in tu)
    # and it is a subset of the unfiltered result (same rows)
    def key(r):
        return (r["file"], r["line"], r["kind"], r["text"])
    assert {key(r) for r in tu} <= {key(r) for r in allrows}


def test_kind_filter_comma_separated(tmp_path):
    con = _con(tmp_path)
    scan_roots(con, {"claude-code": [FIX / "claude"]})
    rows = recall(con, "build", kind="tool_use,tool_result")
    assert all(r["kind"] in ("tool_use", "tool_result") for r in rows)


# ---- item 2: title/copy extraction for kind=other ---------------------------
# These must FAIL at note 16 (77a5995): the old _other_text read only type/prompt/
# content, NOT the title-family keys (aiTitle/summary/customTitle/prUrl). Using the
# NEW keys is what makes the test discriminate the change.

def test_other_text_includes_ai_title():
    # aiTitle is a NEW key (note 17 item 2); the old code read only `title`
    ev = {"type": "ai-title", "aiTitle": "Debugging the vault migration",
          "timestamp": "2026-11-11T08:00:00Z"}
    assert "Debugging the vault migration" in _other_text(ev)


def test_other_text_includes_summary_and_pr_url():
    ev = {"type": "some-event", "summary": "the summary copy", "prUrl": "https://pr.example/7",
          "timestamp": "2026-11-11T08:00:00Z"}
    t = _other_text(ev)
    assert "the summary copy" in t
    assert "https://pr.example/7" in t


def test_scan_root_picks_up_ai_title_in_text(tmp_path):
    # (b) a fixture file holding one ai-title event with aiTitle goes through
    # scan_roots and the row's text must contain the title. This exercises the
    # SQL path (the path every real file takes) and fails if the SQL key list is
    # cut - it is the test that guards the bulk path, not just parse_line.
    import json as _json
    fdir = tmp_path / "proj-x"
    fdir.mkdir()
    f = fdir / "s.jsonl"
    ev = {"type": "ai-title", "sessionId": "s", "cwd": "/proj-x",
          "timestamp": "2026-11-11T08:00:00Z", "aiTitle": "Migrating kafka to managed"}
    f.write_text(_json.dumps(ev) + "\n")
    con = _con(tmp_path)
    scan_roots(con, {"claude-code": [tmp_path]})
    rows = con.execute(
        "select text from turns where event_type='ai-title'").fetchall()
    assert rows, "ai-title row missing"
    assert any("Migrating kafka to managed" in (r[0] or "") for r in rows), \
        f"title not in SQL-path text: {[r[0] for r in rows]}"


# ---- item 4: daffyne show ----------------------------------------------------

def test_show_prints_source_line(tmp_path, capsys):
    f = tmp_path / "s.jsonl"
    f.write_text('{"type":"user","sessionId":"s","message":{"role":"user","content":"hello"}}\n'
                 '{"type":"user","sessionId":"s","message":{"role":"user","content":"world"}}\n')
    from daffyne.cli import cmd_show
    from daffyne.config import Config
    class A:  # minimal args
        file_line = str(f) + ":2"
    rc = cmd_show(Config.load(None), A())
    out = capsys.readouterr().out
    assert rc == 0
    assert '"world"' in out
    assert '"hello"' not in out  # only line 2 printed


def test_show_missing_file_exits_2(capsys):
    from daffyne.cli import cmd_show
    from daffyne.config import Config
    class A:
        file_line = "/no/such/file.jsonl:1"
    assert cmd_show(Config.load(None), A()) == 2


def test_show_line_beyond_eof_exits_2(tmp_path, capsys):
    f = tmp_path / "s.jsonl"
    f.write_text('{"a":1}\n')
    from daffyne.cli import cmd_show
    from daffyne.config import Config
    class A:
        file_line = str(f) + ":99"
    assert cmd_show(Config.load(None), A()) == 2


# ---- item 6: ILIKE wildcard escaping -----------------------------------------

def _insert(con, i, text, ts="2026-01-01 00:00:00"):
    con.execute(
        "insert into turns (turn_id, source, file, line, session_id, project, ts,"
        " role, kind, tool_name, text, event_type) values (?,?,?,?,?,?,?,?,?,?,?,?)",
        [i, "claude-code", "f", 1, "s", "p", ts, "user", "text", None, text, "user"])


def test_percent_in_term_is_literal(tmp_path):
    con = _con(tmp_path)
    _insert(con, 1, "the 100% confidence level")
    _insert(con, 2, "a completely different sentence")
    # pre-fix: % is an ILIKE wildcard, so "100%" would also match "100 something"
    rows = recall(con, "100%")
    texts = [r["text"] for r in rows]
    assert any("100% confidence" in t for t in texts)
    assert not any("completely different" in t for t in texts), \
        "a literal % must not act as an ILIKE wildcard"


def test_underscore_in_term_is_literal(tmp_path):
    con = _con(tmp_path)
    _insert(con, 1, "snake_case identifier")
    _insert(con, 2, "snakeXcase identifier")  # would match if _ were a wildcard
    rows = recall(con, "snake_case")
    texts = [r["text"] for r in rows]
    assert any("snake_case identifier" in t for t in texts)
    assert not any("snakeXcase" in t for t in texts), \
        "a literal _ must not act as an ILIKE wildcard"


# ---- item 1: expanded default skip ------------------------------------------

def test_default_skip_is_the_dead_list():
    # the shipped default is Ember's 20 verified dead families (a superset of the
    # note 16 two-item default), so a fresh config skips them
    assert DEFAULTS["skip_events"] == [
        "progress", "queue-operation", "attachment", "file-history-snapshot",
        "file-history-delta", "api-request", "api-request-blob",
        "api-request-shape", "atis-latch", "mode", "permission-mode",
        "session-owner", "session", "isolation-latch", "bridge-session",
        "cost-state", "tools-used", "artifact-autoreact-ledger",
        "artifact-comment-monitor", "last-prompt"]
    # and the two note-16 items are a prefix subset of it
    assert DEFAULTS["skip_events"][:2] == ["progress", "queue-operation"]
