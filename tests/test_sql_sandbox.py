"""The SQL surfaces must not read files outside the index.

`read_only=True` only stops writes to the database file. DuckDB table functions
such as read_text, read_csv and glob can still read any local file, and the
keyword guard in sqlguard does not name them. An agent steered by text inside a
transcript could otherwise use daffyne_sql to read ~/.ssh or a .env file.
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

from daffyne import cli, mcp_server
from daffyne.config import Config
from daffyne.scan import SCHEMA, scan_roots

MARKER = "daffyne-sandbox-marker-7f3a"


@pytest.fixture()
def cfg(tmp_path: Path) -> Config:
    db = tmp_path / "sandbox.duckdb"
    con = duckdb.connect(str(db))
    con.execute(SCHEMA)
    fixtures = Path(__file__).parent / "fixtures"
    scan_roots(con, {"claude-code": [str(fixtures / "claude")], "pi": [str(fixtures / "pi")]})
    con.close()
    c = Config(db=db)
    c.excerpt_chars = 80
    return c


@pytest.fixture()
def outside(tmp_path: Path) -> Path:
    p = tmp_path / "outside" / "secret.txt"
    p.parent.mkdir()
    p.write_text(f"{MARKER}\n")
    return p


def _file_reads(path: Path) -> list[str]:
    s = str(path).replace("'", "''")
    d = str(path.parent).replace("'", "''")
    return [
        f"select * from read_text('{s}')",
        f"select content from read_text('{s}')",
        f"select * from read_csv('{s}', header=false)",
        f"with t as (select * from read_text('{s}')) select * from t",
        f"select * from glob('{d}/*')",
    ]


def _mcp_sql(cfg, stmt):
    r = mcp_server._handle(
        cfg, "tools/call", {"name": "daffyne_sql", "arguments": {"select": stmt}}, 1)
    return r["content"][0]["text"]


def test_mcp_sql_cannot_read_outside_files(cfg, outside):
    for stmt in _file_reads(outside):
        text = _mcp_sql(cfg, stmt)
        assert MARKER not in text, stmt
        assert text.startswith("refused:") and "\n" not in text, stmt
    # a directory listing must not name a file the caller never typed
    assert "secret.txt" not in _mcp_sql(cfg, _file_reads(outside)[-1])


def test_cli_sql_cannot_read_outside_files(cfg, outside, capsys):
    for stmt in _file_reads(outside):
        rc = cli.cmd_sql(cfg, type("A", (), {"query": stmt})())
        out, err = capsys.readouterr()
        assert rc == 2, stmt
        assert MARKER not in out + err, stmt
        assert out == "" and err.startswith("refused:"), stmt


def test_index_queries_still_work(cfg):
    text = _mcp_sql(cfg, "select count(*) as n from turns")
    assert text.splitlines()[0] == "n" and int(text.splitlines()[1]) > 0
    r = mcp_server._handle(
        cfg, "tools/call", {"name": "daffyne_recall", "arguments": {"query": "hello"}}, 2)
    assert json.loads(r["content"][0]["text"])


def test_sql_cannot_unlock_the_sandbox(cfg, outside):
    # SET is refused by the guard; this pins the connection-level lock too.
    from daffyne.sqlguard import open_sql_connection  # local: absent before the fix

    con = open_sql_connection(cfg.db)
    try:
        with pytest.raises(duckdb.Error):
            con.execute("SET enable_external_access = true")
    finally:
        con.close()
