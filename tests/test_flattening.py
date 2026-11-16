"""Flattening rules from docs/design.md: one transcript line -> N turn rows."""
from __future__ import annotations

import json
from pathlib import Path

from daffyne.scan import parse_line

FIXTURES = Path(__file__).parent / "fixtures"


def _load(path: Path):
    with path.open() as f:
        return [json.loads(line) for line in f if line.strip()]


def test_string_content_is_one_text_row():
    ev = {"type": "user", "sessionId": "s", "cwd": "/p", "timestamp": "2026-11-11T08:00:00Z",
          "message": {"role": "user", "content": "hello world"}}
    rows = parse_line("claude-code", "/f/x.jsonl", 1, ev)
    assert len(rows) == 1
    r = rows[0]
    assert (r["kind"], r["role"], r["text"]) == ("text", "user", "hello world")
    assert r["source"] == "claude-code"
    assert r["project"] == "/p"
    assert r["ts"] == "2026-11-11 08:00:00"
    # note 17 item 4: no `raw` field — the transcript stays on disk; the row names
    # its file:line (the anchor `daffyne show` opens). The compact-JSON shape the
    # old raw carried is now provable by re-reading the source line (see the
    # anchoring proof in test_recon_fixes / test_nul_rule).
    assert "raw" not in r


def test_three_blocks_three_rows_same_line():
    evs = _load(FIXTURES / "claude/proj-a/session-1.jsonl")
    rows = parse_line("claude-code", "/f/session-1.jsonl", 2, evs[1])
    assert len(rows) == 3
    assert all(r["line"] == 2 for r in rows)
    kinds = {r["kind"] for r in rows}
    assert kinds == {"text", "tool_use", "tool_result"}
    tool = next(r for r in rows if r["kind"] == "tool_use")
    assert tool["tool_name"] == "bash"
    assert "make build" in tool["text"]
    res = next(r for r in rows if r["kind"] == "tool_result")
    assert res["text"] == "build succeeded"


def test_tool_result_resolves_tool_name_via_id():
    ev = _load(FIXTURES / "claude/proj-a/session-1.jsonl")[1]
    rows = parse_line("claude-code", "/f/session-1.jsonl", 2, ev)
    res = next(r for r in rows if r["kind"] == "tool_result")
    # cheap resolution: a tool_use in the same line has id tu1
    assert res["tool_name"] == "bash"


def test_other_type_kept_with_type_and_content_string():
    ev = {"type": "queue-operation", "operation": "enqueue",
          "timestamp": "2026-11-11T08:00:11.000Z", "sessionId": "s1",
          "content": "background job queued"}
    rows = parse_line("claude-code", "/f/session-1.jsonl", 4, ev)
    assert len(rows) == 1
    r = rows[0]
    assert r["kind"] == "other"
    assert r["event_type"] == "queue-operation"
    assert r["role"] is None
    assert "queue-operation" in r["text"]


def test_thinking_and_text_blocks():
    rows = parse_line("claude-code", "/f/agent-1.jsonl", 2,
                      _load(FIXTURES / "claude/proj-a/subagents/agent-1.jsonl")[1])
    assert [(r["kind"], r["text"]) for r in rows] == [
        ("thinking", "checking the config file"),
        ("text", "the config looks fine"),
    ]


def test_pi_header_is_other_with_no_session_role():
    ev = _load(FIXTURES / "pi/slug-1/2026-11-11T00-00-00-000Z_abc.jsonl")[0]
    rows = parse_line("pi", "/f/slug-1/x.jsonl", 1, ev, session_cwd="/Users/dev/src/slug-1")
    assert len(rows) == 1
    assert (rows[0]["kind"], rows[0]["event_type"], rows[0]["role"]) == ("other", "session", None)
    assert rows[0]["project"] == "/Users/dev/src/slug-1"
    assert rows[0]["session_id"] == "abc"


def test_pi_message_uses_header_cwd_for_project():
    ev = _load(FIXTURES / "pi/slug-1/2026-11-11T00-00-00-000Z_abc.jsonl")[2]
    rows = parse_line("pi", "/f/slug-1/x.jsonl", 3, ev, session_cwd="/Users/dev/src/slug-1")
    assert len(rows) == 2
    assert all(r["project"] == "/Users/dev/src/slug-1" for r in rows)
    assert rows[0]["kind"] == "thinking"
    assert rows[1]["kind"] == "text"


def test_image_block():
    ev = {"type": "user", "sessionId": "s", "cwd": "/p", "timestamp": "2026-11-11T08:00:00Z",
          "message": {"role": "user", "content": [{"type": "image", "source": {"type": "base64"}}]}}
    rows = parse_line("claude-code", "/f/x.jsonl", 1, ev)
    assert len(rows) == 1 and rows[0]["kind"] == "image" and rows[0]["text"] == "[image]"


def test_tool_use_flattens_input_as_compact_json():
    ev = {"type": "assistant", "sessionId": "s", "cwd": "/p", "timestamp": "2026-11-11T08:00:00Z",
          "message": {"role": "assistant",
                      "content": [{"type": "tool_use", "id": "t9", "name": "read",
                                   "input": {"path": "/a/b", "limit": 5}}]}}
    rows = parse_line("claude-code", "/f/x.jsonl", 1, ev)
    assert rows[0]["kind"] == "tool_use"
    assert rows[0]["tool_name"] == "read"
    # compact JSON: no spaces after : or ,
    assert rows[0]["text"] == 'read {"path":"/a/b","limit":5}'
