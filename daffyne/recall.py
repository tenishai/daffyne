"""recall: BM25 search over turns.text with filters, falling back to ILIKE."""
from __future__ import annotations

import re

_COLS = ("file, line, source, project, role, kind, ts, "
         "substr(text, 1, {ec}) as text")


def _term(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def _q(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def _fts_ok(con) -> bool:
    try:
        con.execute("select fts_main_turns.match_bm25(turn_id, 'x') from turns limit 0")
        return True
    except Exception:
        return False


def _filters(since, until, source, role, project):
    where = []
    params: list = []
    if since:
        where.append("ts >= ?")
        params.append(since)
    if until:
        where.append("ts < ?")
        params.append(until)
    if source:
        where.append("source = ?")
        params.append(source)
    if role:
        where.append("role = ?")
        params.append(role)
    if project:
        where.append("lower(project) like ?")
        params.append(f"%{project.lower()}%")
    return where, params


def recall(con, query: str,
           since: str | None = None,
           until: str | None = None,
           source: str | None = None,
           role: str | None = None,
           project: str | None = None,
           limit: int = 20,
           excerpt_chars: int = 300) -> list[dict]:
    """Search turns. Returns a list of row dicts with:
    file, line, source, project, role, kind, ts, text."""
    where, params = _filters(since, until, source, role, project)
    cols = ["file", "line", "source", "project", "role", "kind", "ts", "text"]

    q = _term(query)
    if not q:
        return []

    def _where(extra: str, extra_params: list) -> tuple[str, list]:
        conds = where + [extra]
        return " where " + " and ".join(conds), [*params, *extra_params]

    w, p = _where("lower(text) ilike ?", [f"%{q}%"])
    ilike_sql = (
        f"select {_COLS.format(ec=excerpt_chars)} from turns{w} "
        f"order by ts desc limit ?"
    )
    ilike_rows = con.execute(ilike_sql, [*p, limit]).fetchall()

    if not _fts_ok(con):
        return [dict(zip(cols, r)) for r in ilike_rows]

    # BM25-preferred: rank with the index; a zero-term query (all terms are
    # stopwords, e.g. "hello" in the 1.2.2 stopword list) scores NULL for every
    # row, so union the ILIKE rows to keep found-with-provenance intact.
    qe = _q(q)
    bw, bp = _where(f"fts_main_turns.match_bm25(turn_id, {qe}) is not null", [])
    bm25_sql = (
        f"select {_COLS.format(ec=excerpt_chars)} from turns{bw} "
        f"order by fts_main_turns.match_bm25(turn_id, {qe}) desc limit ?"
    )
    try:
        bm25_rows = con.execute(bm25_sql, [*bp, limit]).fetchall()
    except Exception:
        return [dict(zip(cols, r)) for r in ilike_rows]

    zero, zero_params = _where(f"fts_main_turns.match_bm25(turn_id, {qe}) = 0", [])
    try:
        zero_hit = con.execute(f"select 1 from turns{zero} limit 1", zero_params).fetchone()
    except Exception:
        zero_hit = None

    if zero_hit is None and bm25_rows:
        # at least one row actually scored: pure BM25 result, ranked
        return [dict(zip(cols, r)) for r in bm25_rows]

    # zero-term query (or empty index): ILIKE rows, ordered by recency
    return [dict(zip(cols, r)) for r in ilike_rows]
