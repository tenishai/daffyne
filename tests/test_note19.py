"""note 19: a diary that can leave the laptop — kinds, redact, env config/db.

Each item's tests must fail against the commit before its code (the note's
"done when"). Item 1 (kinds) and item 2 (redact) default OFF so the local diary
stays whole; item 3 (env) changes Config.load/DaffyneSource."""
from __future__ import annotations

import json
from pathlib import Path

import duckdb

from daffyne.scan import SCHEMA, scan_roots
from daffyne.redact import redact
from daffyne.config import Config, DEFAULTS

FIX = Path(__file__).parent / "fixtures"


def _con(tmp_path: Path):
    c = duckdb.connect(str(tmp_path / "d.duckdb"))
    c.execute("LOAD fts")
    c.execute(SCHEMA)
    return c


def _write(path: Path, events: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in events))
    return path


# ---- item 1: kinds ----------------------------------------------------------

def _one_of_each_kind() -> list[dict]:
    """One message with a block of each kind (claude format)."""
    return [{
        "type": "assistant", "sessionId": "s", "cwd": "/proj",
        "timestamp": "2026-11-11T08:00:00Z",
        "message": {"role": "assistant", "content": [
            {"type": "text", "text": "the text block"},
            {"type": "thinking", "thinking": "the thinking block"},
            {"type": "tool_use", "id": "t1", "name": "read", "input": {"f": "x"}},
            {"type": "tool_result", "tool_use_id": "t1", "content": "the tool result block"},
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                        "data": "xx"}},
            {"type": "custom-thing", "foo": "the other block"},
        ]},
    }]


def test_kinds_default_indexes_all(tmp_path):
    _write(tmp_path / "p" / "s.jsonl", _one_of_each_kind())
    con = _con(tmp_path)
    scan_roots(con, {"claude-code": [tmp_path]})
    kinds = {k for (k,) in con.execute("select distinct kind from turns").fetchall()}
    assert {"text", "thinking", "tool_use", "tool_result", "image", "other"} <= kinds


def test_kinds_text_only(tmp_path):
    _write(tmp_path / "p" / "s.jsonl", _one_of_each_kind())
    con = _con(tmp_path)
    scan_roots(con, {"claude-code": [tmp_path]}, kinds=["text"])
    kinds = {k for (k,) in con.execute("select distinct kind from turns").fetchall()}
    assert kinds == {"text"}, f"expected only text rows, got {kinds}"


def test_kinds_text_and_thinking(tmp_path):
    _write(tmp_path / "p" / "s.jsonl", _one_of_each_kind())
    con = _con(tmp_path)
    scan_roots(con, {"claude-code": [tmp_path]}, kinds=["text", "thinking"])
    kinds = {k for (k,) in con.execute("select distinct kind from turns").fetchall()}
    assert kinds == {"text", "thinking"}


def test_kinds_empty_indexes_nothing(tmp_path):
    _write(tmp_path / "p" / "s.jsonl", _one_of_each_kind())
    con = _con(tmp_path)
    scan_roots(con, {"claude-code": [tmp_path]}, kinds=[])
    assert con.execute("select count(*) from turns").fetchone()[0] == 0


# ---- item 2: redact ---------------------------------------------------------

def _secret_events() -> list[dict]:
    """One message whose blocks each carry a different secret shape."""
    return [{
        "type": "user", "sessionId": "s", "cwd": "/proj",
        "timestamp": "2026-11-11T08:00:00Z",
        "message": {"role": "user", "content": [
            {"type": "text",
             "text": ("db is postgres://alice:s3cr3tP4ss!@db.internal:5432/app "
                      "ghp_abc123DEF456ghi789JKL012mno345pqr6 "
                      "xoxb-1234567890-ABCDEFGHJKLMNOPQRSTUVWXYZ "
                      "AKIAABCDEFGHIJKLMNOP and ya29.abcdEfghIjklMnopQrstUvwxYz012345 "
                      "sk-abcdefghijklmnop1234567890 and the jwt "
                      "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcDEF123456")},
            {"type": "text",
             "text": ("password = hunter2supersecretvalue123 "
                      "api_key: 'abcdef1234567890abcdef1234567890' "
                      "and a key file:\n-----BEGIN RSA PRIVATE KEY-----\n"
                      "MIIEpAIBAAKCAQEA\n-----END RSA PRIVATE KEY-----")},
        ]},
    }]


def test_redact_true_scrubs_all(tmp_path):
    _write(tmp_path / "p" / "s.jsonl", _secret_events())
    con = _con(tmp_path)
    scan_roots(con, {"claude-code": [tmp_path]}, redact=True)
    texts = [t for (t,) in con.execute(
        "select text from turns where text is not null").fetchall()]
    joined = " ".join(texts)
    # none of the secret values survive
    assert "s3cr3tP4ss!" not in joined, "url password survived"
    assert "abc123DEF456ghi789JKL012mno345pqr6" not in joined, "github token survived"
    assert "xoxb-1234567890" not in joined, "slack token survived"
    assert "AKIAABCDEFGHIJKLMNOP" not in joined, "aws key survived"
    assert "ya29.abcdEfghIjklMnopQrstUvwxYz012345" not in joined, "google token survived"
    assert "sk-abcdefghijklmnop1234567890" not in joined, "openai key survived"
    assert "eyJhbGciOiJIUzI1NiJ9" not in joined, "jwt survived"
    assert "BEGIN RSA PRIVATE KEY" not in joined, "private key survived"
    assert "hunter2supersecretvalue123" not in joined, "assignment value survived"
    assert "abcdef1234567890abcdef1234567890" not in joined, "api_key value survived"
    # markers are present
    assert "[redacted:" in joined


def test_redact_default_off_untouched(tmp_path):
    _write(tmp_path / "p" / "s.jsonl", _secret_events())
    con = _con(tmp_path)
    scan_roots(con, {"claude-code": [tmp_path]})  # redact defaults False
    texts = [t for (t,) in con.execute(
        "select text from turns where text is not null").fetchall()]
    joined = " ".join(texts)
    # default: nothing redacted
    assert "[redacted:" not in joined
    assert "s3cr3tP4ss!" in joined  # the url password is still there (local diary stays whole)


def test_redact_url_keeps_user():
    # the url-credential pattern keeps scheme + user, redacts only the password
    out = redact("connect via postgres://alice:s3cr3tP4ss!@db.internal:5432/app")
    assert "postgres://alice:***@db.internal:5432/app" in out
    assert "s3cr3tP4ss!" not in out


def test_redact_extra():
    out = redact("the custom zebra1234567890token here",
                 extra=[r"zebra\d+token"])
    assert "zebra1234567890token" not in out
    assert "[redacted:extra]" in out


def test_redact_none_safe():
    assert redact(None) is None
    assert redact("") == ""


# ---- item 3: env config / db ------------------------------------------------

def test_config_load_none_honours_da_ffyne_config(tmp_path, monkeypatch):
    cfgfile = tmp_path / "custom-config.yaml"
    cfgfile.write_text("db: /tmp/elsewhere.duckdb\n")
    monkeypatch.setenv("DAFFYNE_CONFIG", str(cfgfile))
    monkeypatch.delenv("DAFFYNE_DB", raising=False)
    c = Config.load(None)
    assert c.db == Path("/tmp/elsewhere.duckdb")


def test_config_load_da_ffyne_db_overrides(tmp_path, monkeypatch):
    # no config file present; DAFFYNE_DB overrides the default db path
    monkeypatch.setenv("DAFFYNE_CONFIG", str(tmp_path / "missing.yaml"))
    monkeypatch.setenv("DAFFYNE_DB", "/tmp/from-env.duckdb")
    c = Config.load(None)
    assert c.db == Path("/tmp/from-env.duckdb")


def test_daffyne_source_uses_env_db(tmp_path, monkeypatch):
    # build a tiny real db with one searchable row, point DAFFYNE_DB at it, and
    # the no-arg DaffyneSource must open THAT db (not the default path).
    db = tmp_path / "pod.duckdb"
    c = duckdb.connect(str(db))
    c.execute("LOAD fts")
    c.execute(SCHEMA)
    c.execute("insert into turns (turn_id, source, file, line, session_id, project, ts, "
              "role, kind, tool_name, text, event_type) values "
              "(1,'claude-code','/p/s.jsonl',1,'s','p',now(),'user',"
              "'text',null,'zephyr query','user')")
    c.close()
    monkeypatch.setenv("DAFFYNE_CONFIG", str(tmp_path / "missing.yaml"))
    monkeypatch.setenv("DAFFYNE_DB", str(db))
    from daffyne.techne_source import DaffyneSource
    src = DaffyneSource()
    # the point: the no-arg constructor resolved the db from the ENV var
    assert src.db_path == str(db), f"DaffyneSource opened {src.db_path}, not the env db"
    con = src._con(read_only=True)
    n = con.execute("select count(*) from turns").fetchone()[0]
    con.close()
    assert n == 1


# ---- the shipped defaults ----------------------------------------------------

def test_defaults_have_kinds_all_and_redact_off():
    assert set(DEFAULTS["kinds"]) == {"text", "thinking", "tool_use",
                                      "tool_result", "image", "other"}
    assert DEFAULTS["redact"] is False
    assert DEFAULTS["redact_extra"] == []
