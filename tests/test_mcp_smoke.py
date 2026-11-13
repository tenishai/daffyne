"""MCP smoke test (criterion 6/7): exercise the JSON-RPC logic layer (_handle)
end to end — initialize, tools/list, daffyne_recall, and daffyne_sql with both a
valid and an invalid statement. This is the logic layer, not the stdio transport
(the e2e covers the CLI; the transport is a thin newline-delimited wrapper)."""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

from daffyne import mcp_server
from daffyne.config import Config
from daffyne.scan import SCHEMA, scan_roots
from daffyne.sqlguard import validate_select


@pytest.fixture()
def mcp_db(tmp_path: Path) -> Path:
    """A small fixture-indexed read-only db for the MCP tools to query."""
    db = tmp_path / "mcp.duckdb"
    con = duckdb.connect(str(db))
    con.execute(SCHEMA)
    fixtures = Path(__file__).parent / "fixtures"
    scan_roots(con, {
        "claude-code": [str(fixtures / "claude")],
        "pi": [str(fixtures / "pi")],
    })
    con.close()
    return db


@pytest.fixture()
def cfg(mcp_db: Path) -> Config:
    c = Config(db=mcp_db)
    c.excerpt_chars = 80
    return c


def test_initialize(cfg):
    r = mcp_server._handle(cfg, "initialize", {}, 1)
    assert r["serverInfo"]["name"] == "daffyne"
    assert "tools" in r["capabilities"]


def test_tools_list(cfg):
    r = mcp_server._handle(cfg, "tools/list", {}, 2)
    names = {t["name"] for t in r["tools"]}
    assert {"daffyne_recall", "daffyne_sql"} <= names


def test_recall_tool(cfg):
    r = mcp_server._handle(
        cfg, "tools/call",
        {"name": "daffyne_recall", "arguments": {"query": "hello"}}, 3)
    assert r["content"][0]["type"] == "text"
    rows = json.loads(r["content"][0]["text"])
    assert isinstance(rows, list) and len(rows) >= 1
    assert any("hello" in (row.get("text") or "") for row in rows)


def test_sql_tool_valid_select(cfg):
    r = mcp_server._handle(
        cfg, "tools/call",
        {"name": "daffyne_sql",
         "arguments": {"select": "select count(*) as n from turns"}}, 4)
    text = r["content"][0]["text"]
    lines = text.splitlines()
    assert lines[0] == "n"  # column header
    assert int(lines[1]) > 0  # a real count


def test_sql_tool_rejects_non_select(cfg):
    r = mcp_server._handle(
        cfg, "tools/call",
        {"name": "daffyne_sql",
         "arguments": {"select": "delete from turns"}}, 5)
    text = r["content"][0]["text"]
    # the guard's rejection message, not a TSV of results
    assert validate_select("delete from turns") == text or "select" in text.lower()
    assert not text.startswith("n")  # not a TSV


def test_sql_tool_rejects_comment_injection(cfg):
    stmt = "select 1 -- \n drop table turns"
    assert validate_select(stmt) is not None  # the guard flags it
    r = mcp_server._handle(
        cfg, "tools/call",
        {"name": "daffyne_sql", "arguments": {"select": stmt}}, 6)
    # rejected by the guard, not executed
    assert validate_select(stmt) in r["content"][0]["text"]
