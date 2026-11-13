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

    # ILIKE is the ground truth: the set of rows whose text contains the term.
    # (DuckDB's match_bm25 in 1.2.2 returns non-null scores for some rows that do
    # NOT actually contain the term, so the index must never be trusted to define
    # the result set — only to RANK the ILIKE-confirmed rows.)
    w, p = _where("lower(text) ilike ?", [f"%{q}%"])
    all_sql = f"select turn_id, {_COLS.format(ec=excerpt_chars)} from turns{w}"
    all_rows = con.execute(all_sql, list(p)).fetchall()
    if not all_rows:
        return []

    ts_i = cols.index('ts')  # index of ts in the body columns (after turn_id)

    def _tskey(v) -> str:
        # ts may come back as a datetime or a str; normalize to a sortable string
        if v is None:
            return ''
        if hasattr(v, 'strftime'):
            return v.strftime('%Y-%m-%d %H:%M:%S')
        return str(v)

    def _by_recency(rows: list) -> list:
        return sorted(rows, key=lambda r: _tskey(r[1 + ts_i]), reverse=True)

    if _fts_ok(con):
        # rank the ILIKE-confirmed rows by BM25 (safe: we only score rows we
        # already confirmed contain the term, so no false positives). Scored rows
        # sort by score desc; rows the index scores NULL (stopword-only) sort
        # after them, by recency.
        qe = _q(q)
        ids = [r[0] for r in all_rows]
        score_sql = (
            f"select turn_id, fts_main_turns.match_bm25(turn_id, {qe}) as s "
            f"from turns where turn_id in ({','.join(str(int(i)) for i in ids)})"
        )
        try:
            scores = {tid: s for tid, s in con.execute(score_sql).fetchall()}
        except Exception:
            scores = {}
        scored = [r for r in all_rows if scores.get(r[0]) is not None]
        unscored = [r for r in all_rows if scores.get(r[0]) is None]
        scored.sort(key=lambda r: -scores[r[0]])
        ranked = scored + _by_recency(unscored)
        return [dict(zip(cols, r[1:])) for r in ranked[:limit]]

    # no index: order by recency
    return [dict(zip(cols, r[1:])) for r in _by_recency(all_rows)[:limit]]
