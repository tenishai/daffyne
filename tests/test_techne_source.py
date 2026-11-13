"""The techne recall source: row shape and health. techne is imported inside the
class so the test runs without techne installed — we test our adapter's contract."""
from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from daffyne.scan import SCHEMA, scan_roots
from daffyne.techne_source import DaffyneSource  # must import without techne installed

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture()
def src(tmp_path: Path):
    db = tmp_path / "d.duckdb"
    c = duckdb.connect(str(db))
    c.execute("LOAD fts")
    c.execute(SCHEMA)
    scan_roots(c, {"claude-code": [FIX / "claude"], "pi": [FIX / "pi"]})
    # recall uses the FTS index when present
    try:
        c.execute("PRAGMA drop_fts_index('turns')")
    except Exception:
        pass
    c.execute("PRAGMA create_fts_index('turns','turn_id','text')")
    c.close()
    return DaffyneSource(str(db))


def test_name_and_escalation(src):
    assert src.name == "daffyne"
    assert src.escalation is False


def test_search_row_shape(src):
    rows = src.search("laurel stays rooted", limit=5)
    assert len(rows) == 1
    r = rows[0]
    assert r["content"]  # an excerpt
    assert r["source_url"].startswith("file://")
    assert r["source_url"].endswith("#L2")
    assert "session-2.jsonl" in r["source_url"]
    assert r["ts"]
    assert r["source"] == "claude-code"
    assert r["project"] == "/Users/dev/src/proj-gojira"
    # every row must carry the techne contract keys
    for key in ("content", "source_url", "ts", "source", "project"):
        assert key in r


def test_search_respects_limit(src):
    assert len(src.search("hello", limit=2)) <= 2


def test_health_true_when_fresh(src):
    assert src.health() is True


def test_health_false_without_db(tmp_path):
    assert DaffyneSource(str(tmp_path / "missing.duckdb")).health() is False
