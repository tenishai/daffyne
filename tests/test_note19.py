"""note 19: a diary that can leave the laptop — kinds, redact, env config/db.

Each item's tests must fail against the commit before its code (the note's
"done when"). Item 1 (kinds) and item 2 (redact) default OFF so the local diary
stays whole; item 3 (env) changes Config.load/DaffyneSource."""
from __future__ import annotations

import json
import re
import time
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
    # the url-credential pattern keeps scheme + user, redacts only the password,
    # and the replacement CARRIES A MARKER (note 20 item 2) so the `redacted: N`
    # counter can find it. A bare `***` would be a redaction no count can find.
    out = redact("connect via postgres://alice:s3cr3tP4ss!@db.internal:5432/app")
    assert "postgres://alice:[redacted:url-credential]@db.internal:5432/app" in out
    assert "s3cr3tP4ss!" not in out


def test_url_credential_pattern_is_not_quadratic():
    # note 24 item 1: the url-credential pattern `([a-z][a-z0-9+.\-]*://…)` used to
    # start an attempt at every position of a long lowercase/digit run, making it
    # quadratic in the run length — a 100 KB row of lowercase hex took ~2.5 s to
    # `redact()` (no credential in it). The (?<![a-z0-9+.\-]) lookbehind makes the
    # scheme matchable only at a run's start, so it is O(run). This asserts a 100 KB
    # hex row redacts in well under a second (budget 50 ms). Fails at efa01d2.
    big = "0123456789abcdef" * 6250  # 100 KB of lowercase hex, no credential
    assert len(big) == 100_000
    t = time.perf_counter()
    out = redact("see output:\n" + big)
    assert time.perf_counter() - t < 0.05, "url-credential regex is quadratic on long runs"
    assert out.endswith(big)  # nothing in it was a secret; it must be untouched


def test_url_credential_glued_digit_divergence():
    # the one accepted divergence of the lookbehind: a digit glued to the scheme
    # (9postgres://u:p@h) is no longer matched (no URL looks like that). Real URLs,
    # including one preceded by an underscore, still redact.
    assert "9postgres://u:[redacted:url-credential]@h" not in redact("x=9postgres://u:p@h")
    assert "foo_postgres://u:[redacted:url-credential]@h" in redact("foo_postgres://u:p@h")


# ---- note 20 item 1: a private key whose END is not in the row ----------------

def _key_body(n=80):
    # a base64 run long enough to be a real key body (64+ chars)
    return "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQC" + "A1b2C3d4E5f6" * 4


def test_redact_key_header_only_with_body():
    # BEGIN header + body, NO END (truncated at the bottom): header -> end of text
    text = "output:\n-----BEGIN RSA PRIVATE KEY-----\n" + _key_body() + "\n  more output after"
    out = redact(text)
    assert "[redacted:private-key]" in out
    assert "-----BEGIN" not in out  # the header itself is gone
    assert _key_body() not in out
    assert not re.search(r"[A-Za-z0-9+/=]{64,}", out)  # no 64+ base64 run survives
    assert "more output after" not in out  # from the header to end of text is redacted


def test_redact_key_body_and_end_only():
    # body + END line, NO BEGIN (truncated at the top): start -> END line
    text = "  first line of output\n" + _key_body() + "\n-----END RSA PRIVATE KEY-----\ntrailer"
    out = redact(text)
    assert "[redacted:private-key]" in out
    assert _key_body() not in out
    assert not re.search(r"[A-Za-z0-9+/=]{64,}", out)
    assert "trailer" in out  # text after the END line is kept


def test_redact_key_complete_pair():
    # a complete BEGIN…END pair still redacts as one block (regression: the note-19
    # path must still work once the dangling logic is in)
    text = "-----BEGIN RSA PRIVATE KEY-----\n" + _key_body() + "\n-----END RSA PRIVATE KEY-----"
    out = redact(text)
    assert "[redacted:private-key]" in out
    assert _key_body() not in out
    assert not re.search(r"[A-Za-z0-9+/=]{64,}", out)


def test_redact_extra():
    out = redact("the custom zebra1234567890token here",
                 extra=[r"zebra\d+token"])
    assert "zebra1234567890token" not in out
    assert "[redacted:extra]" in out


# ---- note 21 item 1: the assignment class redacts credentials, not names -------

def test_assignment_identifiers_left_in_place():
    # the base index showed 5,330 of these: K8s Secret names, hostnames, file paths
    # following `secret:`/`token:`/`password:`. None look like credentials, so the
    # narrowed rule (note 21 item 1) leaves them untouched.
    cases = [
        "secret: gojira-github-app",
        "token: GOJIRA_GITHUB_TOKEN",
        "password: /etc/kobo/pr-app.pem",
        "token: kobo-cabal-token",
    ]
    for c in cases:
        assert redact(c) == c, f"{c!r} should be untouched"


def test_assignment_credentials_still_redacted():
    # mixed-case letters+digits with no `.`/`/` (and not all-caps) look like a
    # credential and are redacted.
    out1 = redact("password: s3cr3tP4ss9x7q2w1e")
    assert "[redacted:assignment]" in out1
    assert "s3cr3tP4ss9x7q2w1e" not in out1
    out2 = redact("api_key = 9f8e7d6c5b4a3F2E1D0C")
    assert "[redacted:assignment]" in out2
    assert "9f8e7d6c5b4a3F2E1D0C" not in out2


def test_assignment_vendor_token_wins_first():
    # a real github token after `token:` is caught by the github-token class (which
    # runs before assignment), not the assignment class — both leave it redacted,
    # but the class marker is github-token.
    out = redact("token: ghp_" + "a1B2" * 12)
    assert "[redacted:github-token]" in out
    assert "[redacted:assignment]" not in out
    assert "ghp_" not in out


# ---- note 20 item 2: redacted: N reports the RUN, not the table state ----------

def test_redact_count_is_the_run_not_the_table(tmp_path):
    # a scan that redacts reports the count of rows THIS run changed (a 4th value
    # from scan_roots), and a no-change rescan reports 0 — not the table state.
    f = _write(tmp_path / "s.jsonl", _secret_events())
    con = _con(tmp_path)
    s1 = scan_roots(con, {"claude-code": [f.parent]}, redact=True)
    assert s1[3] >= 2  # at least the gh_ and url rows changed this run
    # a no-change rescan: nothing reinserted, nothing re-redacted
    s2 = scan_roots(con, {"claude-code": [f.parent]}, redact=True)
    assert s2[1] == 0 and s2[3] == 0  # changed == 0, redacted == 0
    con.close()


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


# --------------------------------------------------------------------------- #
# note 22 item 1 / note 23 item 2: the redaction pass must not leave dead blocks
# in the file. It redacts on the _bulk temp table BEFORE the rows reach `turns`,
# so `turns` is never UPDATEd by redaction (the old post-insert update loop rewrote
# row groups and left free blocks DuckDB never reclaims — 40 % of the live
# all-kinds build). Invariant: a redacted build has the same free blocks as an
# unredacted build of the same rows.
#
# The corpus is LONG rows (~1.9 KB of text each), not many short ones. That is the
# size that makes the old post-insert update loop's dead blocks actually appear:
# rows are what the update loop counts, BYTES are what make blocks, and short rows
# never span enough blocks to show a rewrite (Ember's note 23 probe, reproduced
# here). Two rules (Ember's): every row keeps a UNIQUE id OUTSIDE the token so the
# redacted and unredacted rows compress alike (a token-only change would otherwise
# make all redacted rows identical and dictionary-compress the file eightfold, which
# would compare two different tables); and the token is the ONLY thing that changes.
#
# Measured on this machine (duckdb 1.2.2), 12 files x 500 rows of ~1.9 KB:
#   old 98aae6d: redact ON -> 15 total / 10 used / 5 free ; redact OFF -> 9 / 9 / 0
#   new:         redact ON ->  9 total /  9 used / 0 free ; redact OFF -> 9 / 9 / 0
# So the assertion below FAILS against 98aae6d (5 != 0) and passes on this commit.
# (The smallest corpus that diverges here is ~10 x 500; a little extra is kept for margin.)
# Timing (note 24 item 1): the cost was NOT the O(N) read — it was the url-credential
# regex, quadratic in the length of a long lowercase/digit run (the test's 1,700 p's).
# The (?<![a-z0-9+.\-]) lookbehind fix (redact.py) makes it O(run); with it the two
# builds here take ~1.8 s (the rest is mostly the 6,000 single-row update _bulk
# executes). make check should land near 4 s under Ember's invocation.
# --------------------------------------------------------------------------- #

def _free_blocks(tmp_path: Path, files_parent: Path, red: bool) -> int:
    con = duckdb.connect(str(tmp_path / ("red.duckdb" if red else "no.duckdb")))
    con.execute("LOAD fts")
    con.execute(SCHEMA)
    scan_roots(con, {"claude-code": [files_parent]}, redact=red)
    con.execute("checkpoint")
    free = int(con.execute(
        "select * from pragma_database_size()").fetchone()[5])  # blocks_free
    con.close()
    return free


def _long_corpus(root: Path, files: int = 12, rows: int = 500) -> None:
    """`files` x `rows` of ~1.9 KB text. Each row: a UNIQUE id outside the token, ~1.7 KB
    of pad, then `token: ghp_…`. Redaction changes only the token (the id and pad stay),
    so redacted and unredacted rows compress alike."""
    root.mkdir(exist_ok=True)
    for k in range(files):
        lines = [
            '{"type":"user","message":{"role":"user","content":[{"type":"text","text":"%s"}]},'
            '"timestamp":"2026-11-11T00:00:00.000Z","sessionId":"s%d","cwd":"/w"}'
            % ("row-%d-%d " % (k, i) + "p" * 1700 + " token: ghp_" + "x" * 40, k)
            for i in range(rows)
        ]
        (root / (f"s{k}.jsonl")).write_text("\n".join(lines) + "\n")


def test_redact_leaves_no_dead_blocks(tmp_path):
    root = tmp_path / "root"
    _long_corpus(root, files=12, rows=500)
    free_red = _free_blocks(tmp_path, root, red=True)
    free_no = _free_blocks(tmp_path, root, red=False)
    # the redaction pass must not introduce dead blocks: a redacted build has the
    # same free-block count as the unredacted build of the same rows. (Old 98aae6d
    # leaves 5 here; the new code leaves 0, matching the unredacted baseline.)
    assert free_red == free_no, (
        f"redacted build left {free_red} free blocks vs {free_no} unredacted — "
        "the redaction pass rewrote `turns` (it must redact on the staged rows "
        "before the insert, never update `turns`)")
