"""Incremental scan decisions: which files get re-read, and how."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import duckdb
import pytest

from daffyne.scan import SCHEMA, decide, index_file

PI_LINE = json.dumps(
    {"type": "message", "id": "zz", "parentId": "yy",
     "timestamp": "2026-11-11T12:00:00.000Z",
     "message": {"role": "user", "content": [{"type": "text", "text": "appended turn quokka"}]}}
)


@pytest.fixture()
def pi_file(tmp_path: Path) -> Path:
    d = tmp_path / "pi" / "slug-1"
    d.mkdir(parents=True)
    f = d / "s.jsonl"
    f.write_text(
        '{"type":"session","id":"abc","timestamp":"2026-11-11T00:00:00.000Z","cwd":"/w","version":3}\n'
        '{"type":"message","id":"m1","parentId":null,"timestamp":"2026-11-11T10:00:00.000Z",'
        '"message":{"role":"user","content":[{"type":"text","text":"first"}]}}\n'
    )
    return f


@pytest.fixture()
def con(tmp_path: Path) -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(str(tmp_path / "d.duckdb"))
    c.execute("LOAD fts")
    c.execute(SCHEMA)
    return c


def test_unchanged_file_is_skipped(con, pi_file):
    index_file(con, "pi", pi_file)
    st = pi_file.stat()
    d = decide(st, {"file": str(pi_file), "source": "pi", "mtime": st.st_mtime,
                    "size": st.st_size, "lines": 2})
    assert d == "skip"


def test_grown_file_is_appended(con, pi_file):
    index_file(con, "pi", pi_file)
    with pi_file.open("a") as f:
        f.write(PI_LINE + "\n")
    time.sleep(0.01)
    st = pi_file.stat()
    d = decide(st, {"file": str(pi_file), "source": "pi", "mtime": st.st_mtime - 5,
                    "size": st.st_size - len(PI_LINE) - 1, "lines": 2})
    assert d == "append"


def test_shrunk_file_is_reindexed(con, pi_file):
    index_file(con, "pi", pi_file)
    pi_file.write_text(pi_file.read_text().splitlines(True)[0])  # drop a line
    time.sleep(0.01)
    st = pi_file.stat()
    d = decide(st, {"file": str(pi_file), "source": "pi", "mtime": st.st_mtime - 5,
                    "size": st.st_size + 100, "lines": 2})
    assert d == "reindex"


def test_new_file_is_indexed(con, pi_file):
    d = decide(os.stat(str(pi_file)), None)
    assert d == "index"


def test_new_file_index_file_indexes_everything(con, pi_file):
    n, _red = index_file(con, "pi", pi_file)
    assert n == 2  # session header + one message


def test_append_indexes_only_new_lines(con, pi_file):
    index_file(con, "pi", pi_file)
    with pi_file.open("a") as f:
        f.write(PI_LINE + "\n")
    time.sleep(0.01)
    n, _red = index_file(con, "pi", pi_file)  # returns (rows added, redacted)
    assert n == 1
    rows = con.execute("select line, text from turns order by line").fetchall()
    assert rows[-1] == (3, "appended turn quokka")
    # old rows untouched
    assert con.execute("select count(*) from turns where text='first'").fetchone()[0] == 1


def test_reindex_replaces_rows(con, pi_file):
    index_file(con, "pi", pi_file)
    # shrink: keep only the session header, rewritten shorter
    pi_file.write_text(
        '{"type":"session","id":"abc","timestamp":"2026-11-11T00:00:00.000Z","cwd":"/w","version":3}\n'
    )
    time.sleep(0.02)
    n, _red = index_file(con, "pi", pi_file)
    # reindex replaced the old rows; only the header remains
    assert con.execute("select count(*) from turns").fetchone()[0] == 1
    assert n == 1
