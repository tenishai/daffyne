"""recall: BM25 search over turns.text with filters, falling back to ILIKE."""
from __future__ import annotations

import re

_COLS = ("file, line, source, project, role, kind, ts, "
         "substr(text, 1, {ec}) as text")


def _esc(s: str) -> str:
    """note 17 item 6: escape ILIKE wildcards so a literal %, _, or backslash in a
    term matches itself (unescaped, `team_memory` would also match "team memory",
    where _ = any one character). The pattern is paired with `escape '\\'` in
    the query. (The old lowercase/strip _term helper is gone — _split_terms
    owns query splitting and the ILIKE does the lowercasing.)"""
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _split_terms(query: str) -> list[str]:
    """Split a query into terms for the ILIKE ground-truth set.

    A double-quoted phrase ("request coalescing") is ONE term (exact substring —
    today's single-phrase semantics, so a phrase search is still possible). Unquoted
    words are separate terms, each of which must match (AND) — so 'growth
    coalescing' finds rows containing BOTH words, not the literal adjacent phrase.
    Note 16 item 1.
    """
    if len(query) >= 2 and query[0] == '"' and query[-1] == '"':
        q = query[1:-1].strip()
        return [q] if q else []
    return [t for t in re.split(r"\s+", query.strip()) if t]


def _q(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def _fts_ok(con) -> bool:
    try:
        con.execute("select fts_main_turns.match_bm25(turn_id, 'x') from turns limit 0")
        return True
    except Exception:
        return False


def _filters(since, until, source, role, project, kind=None):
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
    if kind:
        # note 17 item 3: comma-separated / repeated kinds -> IN (case-insensitive)
        kinds = [k.strip() for k in kind.split(",") if k.strip()]
        if kinds:
            where.append("lower(kind) in (" + ",".join(["?"] * len(kinds)) + ")")
            params.extend(k.lower() for k in kinds)
    return where, params


def _tskey(v) -> str:
    # ts may come back as a datetime or a str; normalize to a sortable string.
    if v is None:
        return ''
    if hasattr(v, 'strftime'):
        return v.strftime('%Y-%m-%d %H:%M:%S')
    return str(v)


def recall(con, query: str,
           since: str | None = None,
           until: str | None = None,
           source: str | None = None,
           role: str | None = None,
           project: str | None = None,
           kind: str | None = None,
           limit: int = 20,
           excerpt_chars: int = 300,
           sort: str = "score") -> list[dict]:
    """Search turns. Returns a list of row dicts with:
    file, line, source, project, role, kind, ts, text.

    `sort` is one of: 'score' (BM25 rank, the default — what techne and the MCP
    tool see), 'newest' (ranked set ordered by ts desc), 'oldest' (ts asc).
    Note 16 item 4.

    `kind` (note 17 item 3): optional content-kind filter, comma-separated
    ("text" or "text,tool_result"), one of {text, thinking, tool_use,
    tool_result, image, other}. The default (None) matches every kind. Role=user
    is NOT "what people typed" — Claude Code records tool results under the user
    role, so "what people typed" is role=user AND kind=text.
    """
    where, params = _filters(since, until, source, role, project, kind)
    cols = ["file", "line", "source", "project", "role", "kind", "ts", "text"]

    # Ground truth = rows where EVERY query term matches (ILIKE per term, ANDed);
    # a double-quoted query is a single phrase (one term).
    q_terms = [t.lower() for t in _split_terms(query)]
    if not q_terms:
        return []
    q = " ".join(q_terms)  # the full query, for BM25 ranking (unchanged)

    def _where(extra: str, extra_params: list) -> tuple[str, list]:
        conds = where + [extra]
        return " where " + " and ".join(conds), [*params, *extra_params]

    # ILIKE is the ground truth: the set of rows whose text contains every term.
    # (DuckDB's match_bm25 in 1.2.2 returns non-null scores for some rows that do
    # NOT actually contain the term, so the index must never be trusted to define
    # the result set — only to RANK the ILIKE-confirmed rows. Note 13, still holds.)
    if len(q_terms) == 1:
        ilike = "lower(text) ilike ? escape '\\'"
        ip = [f"%{_esc(q_terms[0])}%"]
    else:
        ilike = ("(" + " and ".join(["lower(text) ilike ? escape '\\'"] * len(q_terms)) + ")")
        ip = [f"%{_esc(t)}%" for t in q_terms]
    w, p = _where(ilike, ip)
    all_sql = f"select turn_id, {_COLS.format(ec=excerpt_chars)} from turns{w}"
    all_rows = con.execute(all_sql, list(p)).fetchall()
    if not all_rows:
        return []

    ts_i = cols.index('ts')  # index of ts in the body columns (after turn_id)

    def _by_recency(rows: list, newest: bool = True) -> list:
        return sorted(rows, key=lambda r: _tskey(r[1 + ts_i]), reverse=newest)

    if _fts_ok(con):
        # rank the ILIKE-confirmed rows by BM25 (safe: we only score rows we
        # already confirmed contain every term, so no false positives). Scored rows
        # sort by score desc; rows the index scores NULL (e.g. a single stopword)
        # sort after them, by recency.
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
    else:
        # no index: order by recency
        ranked = _by_recency(all_rows)

    # A human-facing time order overrides the BM25 rank (note 16 item 4). 'score'
    # (the default) leaves the ranked order untouched, so techne and the MCP tool
    # see no change.
    if sort == "newest":
        ranked = _by_recency(ranked, newest=True)
    elif sort == "oldest":
        ranked = _by_recency(ranked, newest=False)

    return [dict(zip(cols, r[1:])) for r in ranked[:limit]]
