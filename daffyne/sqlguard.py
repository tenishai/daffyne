"""Read-only SQL guard: only a single SELECT/WITH is allowed."""
from __future__ import annotations

import re

_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|create|drop|attach|detach|copy|pragma|vacuum|explain"
    r"|begin|commit|rollback|call|set|reset|truncate|merge|alter|grant|revoke"
    r"|checkpoint|use|load|install)\b",
    re.IGNORECASE,
)


def _strip_strings(sql: str) -> str:
    """Blank out string literals and comments so their contents can't hide keywords."""
    out = []
    i = 0
    n = len(sql)
    while i < n:
        c = sql[i]
        if c == "'":
            i += 1
            while i < n:
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append("''")
            continue
        if c == '"':
            i += 1
            while i < n and sql[i] != '"':
                i += 1
            i += 1
            out.append('""')
            continue
        if c == "-" and i + 1 < n and sql[i + 1] == "-":
            while i < n and sql[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and sql[i + 1] == "*":
            i += 2
            while i + 1 < n and not (sql[i] == "*" and sql[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def validate_select(sql: str) -> str | None:
    """Return None when sql is exactly one SELECT/WITH statement, else a one-line reason."""
    if sql is None or not sql.strip():
        return "empty query"
    stripped = _strip_strings(sql).strip()
    if not stripped:
        return "empty query"
    if ";" in stripped:
        return "refused: multiple statements"
    stripped = stripped.rstrip(";").strip()
    first = stripped.split(None, 1)[0].lower()
    if first not in ("select", "with"):
        return f"refused: only SELECT or WITH queries are allowed (got {first.upper()})"
    m = _FORBIDDEN.search(stripped)
    if m:
        return f"refused: {m.group(1).upper()} is not allowed in read-only mode"
    return None


def open_sql_connection(db_path):
    """Open the index for an ad-hoc SELECT with file and network access switched off.

    read_only=True stops writes to the database file, but DuckDB table functions
    (read_text, read_csv, glob, ...) can still read any file the process can, and
    the keyword guard above does not name them. So the connection loads fts first
    (recall's match_bm25 needs it; no INSTALL, per handoff/04), then disables
    external access and extension autoload, and locks the configuration so a later
    SET cannot undo it.
    """
    import duckdb

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        try:
            con.execute("LOAD fts")
        except duckdb.Error:
            pass  # recall falls back to ILIKE without fts; the sql tool just lacks it
        con.execute("SET autoinstall_known_extensions = false")
        con.execute("SET autoload_known_extensions = false")
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")
    except BaseException:
        con.close()
        raise
    return con
