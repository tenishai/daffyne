"""recall filters: each narrows, combined filters intersect."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import duckdb
import pytest

from daffyne.recall import recall
from daffyne.scan import SCHEMA, scan_roots

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture()
def con(tmp_path: Path):
    c = duckdb.connect(str(tmp_path / "d.duckdb"))
    c.execute("LOAD fts")
    c.execute(SCHEMA)
    scan_roots(c, {"claude-code": [FIX / "claude"], "pi": [FIX / "pi"]})
    return c


def test_source_filter(con):
    rows = recall(con, "hello", source="pi")
    assert rows and all(r["source"] == "pi" for r in rows)
    assert recall(con, "hello", source="claude-code")
    assert all(r["source"] == "claude-code" for r in recall(con, "hello", source="claude-code"))


def test_role_filter(con):
    rows = recall(con, "hello", role="assistant")
    assert rows and all(r["role"] == "assistant" for r in rows)


def test_project_filter_substring(con):
    rows = recall(con, "hello", project="gojira")
    assert rows and all("gojira" in (r["project"] or "") for r in rows)


def _ts_str(r: dict) -> str:
    ts = r["ts"]
    return ts.strftime("%Y-%m-%d") if isinstance(ts, datetime) else str(ts)


def test_since_drops_older(con):
    assert recall(con, "hello", since="2099-01-01") == []
    rows = recall(con, "hello", since="2026-11-11")
    assert rows
    # all --since results are on/after the boundary
    assert all(_ts_str(r) >= "2026-11-11" for r in rows)


def test_until(con):
    rows = recall(con, "hello", until="2026-11-12")
    assert rows and all(_ts_str(r) <= "2026-11-11" for r in rows)


def test_combined_filters_intersect(con):
    a = recall(con, "hello")
    b = recall(con, "hello", source="pi", role="user")
    assert len(b) <= len(a)
    # b is a true subset of a keyed by (file, line, kind)
    def key(r):
        return (r["file"], r["line"], r["kind"], r["text"])
    assert {key(r) for r in b} <= {key(r) for r in a}


def test_no_hits_returns_empty(con):
    assert recall(con, "xyzzyplughnothing") == []


def test_json_row_shape(con):
    rows = recall(con, "hello")
    want = {"file", "line", "source", "project", "role", "kind", "ts", "text"}
    assert rows
    for r in rows:
        missing = want - set(r)
        assert not missing, f"row missing {missing}"
    # excerpt is truncated to excerpt_chars (default 300)
    assert all(len(r["text"]) <= 300 for r in rows)
