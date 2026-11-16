"""CLI behavior pinned by the e2e plan: exit codes, printed lines, config flag."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

FIX = Path(__file__).parent / "fixtures"
REPO = Path(__file__).parent.parent


def _cfg(tmp_path: Path) -> Path:
    t = tmp_path / "scratch"
    (t / "fixtures").mkdir(parents=True)
    import shutil
    shutil.copytree(FIX, t / "fixtures" / "in", dirs_exist_ok=True)
    cfg = t / "config.yaml"
    cfg.write_text(
        f"db: {t}/daffyne.duckdb\n"
        f"roots:\n  claude-code: [{t}/fixtures/in/claude]\n  pi: [{t}/fixtures/in/pi]\n"
    )
    return cfg


def _run(cfg: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "daffyne.cli", "--config", str(cfg), *args],
        capture_output=True, text=True, cwd=REPO,
    )


def test_scan_then_status_counts(tmp_path):
    cfg = _cfg(tmp_path)
    r = _run(cfg, "scan")
    assert r.returncode == 0, r.stderr
    r = _run(cfg, "status")
    assert "files: 4" in r.stdout
    assert "turns: 14" in r.stdout
    assert "fts:" in r.stdout


def test_second_scan_changed_zero(tmp_path):
    cfg = _cfg(tmp_path)
    _run(cfg, "scan")
    r = _run(cfg, "scan")
    assert "changed: 0" in r.stdout
    assert "turns added: 0" in r.stdout


def test_scan_prints_roots_db_took_fts(tmp_path):
    # note 16 item 5: scan says where it looked (one line per root), the db path,
    # and after the counts how long it took and the fts state.
    cfg = _cfg(tmp_path)
    r = _run(cfg, "scan")
    assert r.returncode == 0, r.stderr
    assert "db: " in r.stdout
    assert "root claude-code: " in r.stdout
    assert "root pi: " in r.stdout
    assert "took: " in r.stdout and "s" in r.stdout.split("took:")[-1]
    assert "fts: " in r.stdout
    # a changed scan reports fts: rebuilt
    assert "fts: rebuilt" in r.stdout


def test_recall_json_shape(tmp_path):
    cfg = _cfg(tmp_path)
    _run(cfg, "scan")
    r = _run(cfg, "recall", "laurel stays rooted", "--json")
    rows = json.loads(r.stdout)
    assert len(rows) == 1
    assert rows[0]["file"].endswith("session-2.jsonl")
    assert rows[0]["line"] == 2


def test_recall_missing_db_exit_2(tmp_path):
    cfg = tmp_path / "fresh.yaml"
    cfg.write_text(f"db: {tmp_path}/nope.duckdb\nroots:\n  claude-code: []\n  pi: []\n")
    r = _run(cfg, "recall", "anything")
    assert r.returncode == 2
    assert "scan" in (r.stderr + r.stdout)


def test_sql_refusals_exit_2(tmp_path):
    cfg = _cfg(tmp_path)
    _run(cfg, "scan")
    for q in ("delete from turns", "insert into turns values (1)",
              "create table x(a int)", "drop table turns",
              "attach 'x.db'", "copy turns to '/tmp/x'", "pragma database_list",
              "select 1; select 2"):
        r = _run(cfg, "sql", q)
        assert r.returncode == 2, (q, r.stdout, r.stderr)
    r = _run(cfg, "sql", "with t as (select 1 as a) select a from t")
    assert r.returncode == 0, r.stderr
    assert "1" in r.stdout
