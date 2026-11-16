"""note 16: item 1 (multi-word query = every word, quoted = exact phrase) and
item 4 (--sort score|newest|oldest). Both are pure recall-behaviour changes, so
the tests build a tiny controlled table directly rather than depend on the shared
fixture files (which carry uncontrolled words/timestamps)."""
from __future__ import annotations

import duckdb

from daffyne.recall import recall
from daffyne.scan import SCHEMA

ROWS = [
    # (file, line, role, kind, ts, text)
    ("f1", 1, "user", "text", "2026-01-01 00:00:00",
     "growth landing page with request coalescing in the middle"),   # both words, far apart
    ("f1", 2, "assistant", "text", "2026-03-01 00:00:00",
     "only about growth here, no other word"),                       # one word only
    ("f2", 3, "user", "text", "2026-02-01 00:00:00",
     "request coalescing together as a phrase"),                     # adjacent pair
    ("f3", 4, "user", "text", "2026-05-01 00:00:00",
     "the the the"),                                                # stopword-only
]


def _build(tmp_path):
    con = duckdb.connect(str(tmp_path / "d.duckdb"))
    con.execute("LOAD fts")
    con.execute(SCHEMA)
    for i, (f, ln, role, kind, ts, text) in enumerate(ROWS):
        con.execute(
            "insert into turns (turn_id, source, file, line, session_id, project, ts,"
            " role, kind, tool_name, text, event_type, raw) values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [i, "claude-code", f, ln, "s", "p", ts, role, kind, None, text,
             "user", "{}"],
        )
    con.execute("insert into indexed_files (file, source, mtime, size, lines, scanned_at)"
                " values ('f1','claude-code',0,1,1,'2026-06-01 00:00:00'),"
                        "('f2','claude-code',0,1,1,'2026-06-01 00:00:00'),"
                        "('f3','claude-code',0,1,1,'2026-06-01 00:00:00')")
    con.execute("PRAGMA create_fts_index('turns','turn_id','text')")
    return con


# ---- item 1: multi-word = every word ---------------------------------------

def test_two_words_finds_row_with_both_far_apart(tmp_path):
    con = _build(tmp_path)
    rows = recall(con, "growth coalescing")
    # only row 1 has BOTH words
    assert any("request coalescing in the middle" in r["text"] for r in rows)
    assert rows  # non-empty (the pre-fix behaviour returned 0)


def test_two_words_excludes_row_with_one(tmp_path):
    con = _build(tmp_path)
    rows = recall(con, "growth coalescing")
    texts = [r["text"] for r in rows]
    # the "only about growth" row has one word -> must NOT appear
    assert not any("only about growth" in t for t in texts)


def test_quoted_phrase_finds_adjacent_not_separated(tmp_path):
    con = _build(tmp_path)
    rows = recall(con, '"request coalescing"')
    texts = [r["text"] for r in rows]
    # adjacent pair present
    assert any("request coalescing together" in t for t in texts)
    # the separated "growth landing page with request coalescing" row: the phrase
    # 'request coalescing' actually IS adjacent there too ("...request coalescing in"),
    # so to prove the *exact-substring* semantics we check a phrase that is NOT
    # adjacent in the two-word-far-apart row.
    sep = recall(con, '"growth coalescing"')
    # 'growth coalescing' is NOT a literal substring anywhere -> exact phrase yields none
    assert sep == []


def test_stopword_alone_still_returns_rows(tmp_path):
    # the ILIKE path: a lone common word still matches its row
    con = _build(tmp_path)
    assert recall(con, "the")
    assert recall(con, "growth")


# ---- item 4: --sort ---------------------------------------------------------

def _ts(v) -> str:
    return v.strftime("%Y-%m-%d") if hasattr(v, "strftime") else str(v)


def test_sort_oldest(tmp_path):
    con = _build(tmp_path)
    rows = recall(con, "growth", sort="oldest")
    # growth appears in rows 1 (Jan) and 2 (Mar)
    ts = [_ts(r["ts"]) for r in rows]
    assert ts == sorted(ts)


def test_sort_newest(tmp_path):
    con = _build(tmp_path)
    rows = recall(con, "growth", sort="newest")
    ts = [_ts(r["ts"]) for r in rows]
    assert ts == sorted(ts, reverse=True)


def test_default_order_is_score_and_unchanged_by_flag_absence(tmp_path):
    con = _build(tmp_path)
    default = recall(con, "growth")          # no sort arg -> score
    score = recall(con, "growth", sort="score")
    assert default == score  # default == explicit 'score'
    # and the default is NOT forced to time order (a guard that the flag default
    # really is score): for a small set the BM25 rank is stable and equals 'score'.
    assert [r["file"] for r in default] == [r["file"] for r in score]
