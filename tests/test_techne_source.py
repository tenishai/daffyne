"""The techne recall source: row shape and health. techne is imported inside the
class so the test runs without techne installed — we test our adapter's contract."""
from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from daffyne.scan import SCHEMA, scan_roots
from daffyne.techne_source import DaffyneSource  # must import without techne installed
import yaml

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


def test_health_true_for_a_frozen_index(src):
    """An index copied to a pod is never rescanned there (handoff/29): a scan
    30 days old is still a healthy source. Fails at 575ebad, where a scan older
    than seven days made health() False."""
    c = duckdb.connect(src.db_path)
    c.execute("update indexed_files set scanned_at = now() - interval 30 day")
    c.close()
    assert src.health() is True


def test_health_false_for_an_empty_index(tmp_path: Path):
    db = tmp_path / "empty.duckdb"
    c = duckdb.connect(str(db))
    c.execute(SCHEMA)
    c.close()
    assert DaffyneSource(str(db)).health() is False


@pytest.fixture()
def fixture_db(tmp_path: Path) -> Path:
    """A tmp duckdb built from the existing fixtures, ready for a config to point at."""
    db = tmp_path / "configured.duckdb"
    c = duckdb.connect(str(db))
    c.execute("LOAD fts")
    c.execute(SCHEMA)
    scan_roots(c, {"claude-code": [FIX / "claude"], "pi": [FIX / "pi"]})
    try:
        c.execute("PRAGMA drop_fts_index('turns')")
    except Exception:
        pass
    c.execute("PRAGMA create_fts_index('turns','turn_id','text')")
    c.close()
    return db


def test_config_path_resolves_db_and_searches(tmp_path: Path, fixture_db: Path):
    """A config file whose db: points at the tmp duckdb -> DaffyneSource(config_path)
    reads from it (search returns rows). The db path is not passed, only the config."""
    cfg = tmp_path / "config.yaml"
    cfg.write_text(yaml.safe_dump({"db": str(fixture_db)}, sort_keys=False))
    src = DaffyneSource(config_path=str(cfg))
    assert src.db_path == str(fixture_db)
    rows = src.search("hello", limit=5)
    assert len(rows) >= 1


def test_config_path_missing_db_health_false_no_raise(tmp_path: Path):
    """A config whose db: points at a file that does not exist -> construction does
    not raise, and health() is False."""
    cfg = tmp_path / "config.yaml"
    cfg.write_text(yaml.safe_dump({"db": str(tmp_path / "nope.duckdb")}, sort_keys=False))
    src = DaffyneSource(config_path=str(cfg))  # must not raise
    assert src.health() is False


def test_db_path_still_takes_precedence(tmp_path: Path, fixture_db: Path):
    """When both are given, db_path wins (existing behaviour the old tests rely on)."""
    cfg = tmp_path / "config.yaml"
    other = tmp_path / "other.duckdb"
    cfg.write_text(yaml.safe_dump({"db": str(other)}, sort_keys=False))
    src = DaffyneSource(db_path=str(fixture_db), config_path=str(cfg))
    assert src.db_path == str(fixture_db)
