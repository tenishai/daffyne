"""Flattening + incremental scan: one transcript line -> N turn rows."""
from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

log = logging.getLogger("daffyne.scan")

SCHEMA = """
create table if not exists turns (
  turn_id     bigint,
  source      varchar,
  file        varchar,
  line        integer,
  session_id  varchar,
  project     varchar,
  ts          timestamp,
  role        varchar,
  kind        varchar,
  tool_name   varchar,
  text        varchar,
  event_type  varchar,
  raw         json
);
create table if not exists indexed_files (
  file varchar primary key, source varchar, mtime double, size bigint,
  lines integer, scanned_at timestamp
);
"""

BLOCK_KINDS = {"text", "thinking", "tool_use", "tool_result", "image"}


def _compact(obj: Any) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def _ts(value: Any) -> str | None:
    """Normalize an event timestamp to naive-UTC 'YYYY-MM-DD HH:MM:SS'."""
    if not value or not isinstance(value, str):
        return None
    v = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(UTC).replace(tzinfo=None)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _flatten_text(block: dict) -> str:
    kind = block.get("type")
    if kind == "text":
        return str(block.get("text") or "")
    if kind == "thinking":
        return str(block.get("thinking") or "")
    if kind == "tool_use":
        name = str(block.get("name") or "")
        return f"{name} {_compact(block.get('input') or {})}"
    if kind == "tool_result":
        c = block.get("content")
        if isinstance(c, str):
            return c
        if isinstance(c, list):
            return "\n".join(
                str(b.get("text") or "") for b in c
                if isinstance(b, dict) and b.get("type") == "text"
            )
        return ""
    if kind == "image":
        return "[image]"
    return ""


def _tool_name(block: dict) -> str | None:
    if block.get("type") == "tool_use":
        return str(block.get("name") or "") or None
    return None


def _other_text(event: dict) -> str:
    parts = [str(event.get("type") or "")]
    for key in ("title", "prompt", "content"):
        v = event.get(key)
        if isinstance(v, str) and v:
            parts.append(v)
    return " " .join(p for p in parts if p).strip()


# ---------------------------------------------------------------------------
# Bulk load: one read_json_auto per file, flattened in DuckDB (no per-row Python)
# ---------------------------------------------------------------------------

# read_json_auto: parse each line as a JSON value (records=false keeps the whole
# line as one column named `line`). We alias it `ev` and flatten from there.
JSONL_OPTS = "format='newline_delimited', records=false, columns={'line':'JSON'}"

# The message.content path, parenthesized for 1.2.2 arrow/binder safety.
MC = "(ev -> '$.message.content')"
IS_ARR = "json_type(" + MC + ") = 'ARRAY'"
IS_STR = "json_type(" + MC + ") = 'VARCHAR'"
# array length, or 0 when content is not an array
N = "coalesce((case when " + IS_ARR + " then json_array_length(" + MC + ") end), 0)"
# block index: a correlated per-row expansion. 1.2.2's generate_series does NOT
# row-scope a scalar bound (it cross-joins), so use LATERAL + unnest(range(...)).
# range(0, N+1) yields 0..N: for a scalar content (N=0) that is just [0] (one row,
# b=null); for an array of length L it is 0..L (L real blocks + one null-tail).
# json_array_length returns HUGEINT; cast to bigint so range() binds (HUGEINT +
# a literal promotes to HUGEINT, which range() rejects).
BLOCK_IDX = "LATERAL (select unnest(range(0::bigint, cast(" + N + " as bigint) + 1::bigint)) as i)"
# the block element: arrays index directly; scalars have no block (b is null).
BLOCK = "case when " + IS_ARR + " then (" + MC + " -> i) else null end"

# a real block: b is non-null (true only for in-bounds array indices). The emit
# rule mirrors parse_line exactly: an event with no array content yields exactly
# one 'other'/'text' row (i=0, b=null); an array yields one row per real block.
# The null-tail (i == N on an array) has b=null and is dropped.
# Note: json_type(null) is NULL (not FALSE), so IS_ARR must be coalesced for the
# "not IS_ARR" branch to fire on events that have no message at all (e.g. a pi
# session header).
IS_ARRF = "coalesce(" + IS_ARR + ", false)"
IS_REALBLOCK = "b is not null"
EMIT_WHERE = ("(" + IS_ARR + " and " + IS_REALBLOCK + ") or "
              "(not " + IS_ARRF + " and i = 0)")

_BULK_HEAD = (
    "with base as (select line as ev, row_number() over () as ln "
    "from read_json_auto(?1, " + JSONL_OPTS + "))"
)

# a CTE of the file's tool_use blocks, keyed by (ln, tool_use_id), for the
# tool_result -> name backfill. Built on idx (the per-block expansion).
# A tool_use block's id is at $.id (the tool_result references it via
# $.tool_use_id); the join matches a tool_result's $.tool_use_id to the
# tool_use's $.id on the same line.
_TU_CTE = (
    "tu as (select ln, "
    "json_extract_string(b, '$.id') as tuid, "
    "json_extract_string(b, '$.name') as name "
    "from idx where json_extract_string(b, '$.type') = 'tool_use')"
)


def _bulk_select(source: str) -> str:
    """The SELECT that flattens one file's events into turns-shaped columns.

    Column order MUST match _INSERT_COLS below: turn_id, source, file, line,
    session_id, project, ts, role, kind, tool_name, text, event_type, raw.
    turn_id and file are supplied by the surrounding insert (see _bulk_insert).
    """
    if source == "pi":
        # pi messages carry no per-event cwd; the header's cwd is the project.
        project = ("case when json_extract_string(ev, '$.type') = 'session' "
                   "then json_extract_string(ev, '$.cwd') else ?2 end")
        session_id = "json_extract_string(ev, '$.id')"
        role = "json_extract_string(ev, '$.message.role')"
        # pi: only array content yields block rows; non-list content (and the
        # session header) produces a single 'other' row with the event text.
        kind = (
            "case when " + IS_ARR + " then coalesce(json_extract_string(b, '$.type'), 'other') "
            "else 'other' end"
        )
        tool_name = (
            "case when json_extract_string(b, '$.type') = 'tool_use' "
            "then json_extract_string(b, '$.name') end"
        )
        text = _flatten_case("pi")
        event_type = "coalesce(json_extract_string(ev, '$.type'), '')"
        ts = "json_extract_string(ev, '$.timestamp')"
        return _build_select(session_id, project, role, kind, tool_name, text, event_type, ts)
    # claude-code
    project = "json_extract_string(ev, '$.cwd')"
    session_id = "json_extract_string(ev, '$.sessionId')"
    role = "json_extract_string(ev, '$.message.role')"
    kind = (
        "case\n"
        "  when json_extract_string(ev, '$.type') not in "
        "('user','assistant','system') then 'other'\n"
        "  when " + IS_ARR + " then\n"
        "    case when json_extract_string(b, '$.type') in "
        "('text','thinking','tool_use','tool_result','image') "
        "then json_extract_string(b, '$.type')\n"
        "         else 'other' end\n"
        "  else 'text' end"
    )
    # tool_use -> its own name; tool_result -> backfill from a tool_use block on
    # the same event line (matching parse_line's id_to_name, same-line only).
    # `tu` is a CTE of the file's tool_use blocks (ln, tool_use_id, name); the
    # main select LEFT JOINs it on line + tool_use_id so a tool_result picks up
    # its tool_use's name. tool_use blocks themselves use their own name.
    tool_name = (
        "coalesce("
        "case when json_extract_string(b, '$.type') = 'tool_use' "
        "then json_extract_string(b, '$.name') end,"
        "tu.name)"
    )
    text = _flatten_case("claude-code")
    event_type = "coalesce(json_extract_string(ev, '$.type'), '')"
    ts = "json_extract_string(ev, '$.timestamp')"
    # join the tool_use CTE so a tool_result block resolves its tool_use's name;
    # the join is null-safe (LEFT) and only matches on (line, tool_use_id), so
    # non-tool_result rows (and tool_use rows, which use their own name) are
    # unaffected — tu.name is null for them and the CASE short-circuits.
    join = (" left join tu on tu.ln = idx.ln and tu.tuid is not null and "
            "tu.tuid = json_extract_string(b, '$.tool_use_id')")
    return _build_select(session_id, project, role, kind, tool_name, text,
                         event_type, ts, join=join)


def _build_select(session_id, project, role, kind, tool_name, text, event_type, ts,
                  join: str = "") -> str:
    """Assemble the flatten SELECT from its per-source column expressions.

    Column order MUST match _BULK_OUT_COLS: line, session_id, project, ts,
    role, kind, tool_name, text, event_type, raw. ts is normalized to naive-UTC
    (matching _ts) via try_cast; an unparseable/missing ts is null (claude) or
    floored to 1970 (pi). `join` is an optional extra FROM/JOIN clause (the
    claude tool_result backfill joins a tool_use CTE).
    """
    return (
        "select\n"
        "  idx.ln as line,\n"
        "  " + session_id + " as session_id,\n"
        "  " + project + " as project,\n"
        "  try_cast(" + ts + " as timestamp) as ts,\n"
        "  " + role + " as role,\n"
        "  " + kind + " as kind,\n"
        "  " + tool_name + " as tool_name,\n"
        "  " + text + " as text,\n"
        "  " + event_type + " as event_type,\n"
        "  ev as raw\n"
        "from base, " + BLOCK_IDX + join + "\n"
        "where " + EMIT_WHERE
    )


def _flatten_case(source: str) -> str:
    """DuckDB CASE mirroring _flatten_text: the block's FTS text.

    When b is null (a scalar-content event, or the null-tail) the text comes from
    the event's message.content string directly (claude) or is empty (pi: a pi
    message with no array content yields no row, and a pi session header has no
    message.content to pull). The scalar case is reached only when the event has
    no array content, so json_extract_string(ev, '$.message.content') is the right
    source for claude string content.
    """
    bt = "json_extract_string(b, '$.type')"
    # pi: a non-array message emits no row (parse_line returns []), and a session
    # header's text is _other_text (type + title + prompt + content). The scalar
    # branch is reached only for the session header (the only pi event with no
    # array content that emits a row).
    if source == "pi":
        scalar = ("trim(coalesce(json_extract_string(ev, '$.type'), '') "
                  "|| ' ' || coalesce(json_extract_string(ev, '$.title'), '') "
                  "|| ' ' || coalesce(json_extract_string(ev, '$.prompt'), '') "
                  "|| ' ' || coalesce(json_extract_string(ev, '$.content'), ''))")
    else:
        scalar = "coalesce(json_extract_string(ev, '$.message.content'), '')"
    parts = [
        "case when b is null then " + scalar + " else (",
        "case " + bt,
        "  when 'text' then coalesce(json_extract_string(b, '$.text'), '')",
        "  when 'thinking' then coalesce(json_extract_string(b, '$.thinking'), '')",
        "  when 'tool_use' then coalesce(json_extract_string(b, '$.name'), '')",
        "    || ' ' || coalesce(json_extract(b, '$.input'), '')",
        "  when 'tool_result' then coalesce(json_extract_string(b, '$.content'), '')",
        "  when 'image' then '[image]'",
        "  else '' end) end",
    ]
    return "\n".join(parts)


# column order for the bulk insert; must match _bulk_select's output (minus the
# leading turn_id/file that the insert supplies).
_BULK_OUT_COLS = ("line", "session_id", "project", "ts", "role", "kind", "tool_name",
                  "text", "event_type", "raw")


def _row(source, file, line, session_id, project, ts, role, kind,
         tool_name, text, event, event_type) -> dict:
    return dict(source=source, file=file, line=line, session_id=session_id,
                project=project, ts=ts, role=role, kind=kind, tool_name=tool_name,
                text=text, event_type=event_type, raw=_compact(event))


def parse_line(source: str, file: str, line: int, event: dict,
               session_cwd: str | None = None) -> list[dict]:
    """Flatten one transcript line into turn rows. Never raises on odd shapes."""
    etype = event.get("type")
    message = event.get("message") if isinstance(event.get("message"), dict) else None
    role = message.get("role") if message else None
    content = message.get("content") if message else None

    if source == "pi":
        if etype == "session":
            return [_row("pi", file, line, event.get("id"),
                         event.get("cwd") or session_cwd, _ts(event.get("timestamp")),
                         None, "other", None, _other_text(event), event, str(etype or ""))]
        if not isinstance(content, list):
            return []
        # a pi message carries no cwd of its own; the project is the header's cwd
        # (or the config-supplied root). A missing timestamp is floored, not dropped,
        # so date filters degrade instead of silently eating rows.
        return [
            _row("pi", file, line, event.get("id"), session_cwd,
                 _ts(event.get("timestamp")) or "1970-01-01 00:00:00",
                 role, str(block.get("type") or "other"), _tool_name(block),
                 _flatten_text(block), event, str(etype or ""))
            for block in content if isinstance(block, dict)
        ]

    # claude-code
    project = event.get("cwd") or None
    session_id = event.get("sessionId")

    if etype in ("user", "assistant", "system"):
        if isinstance(content, str):
            return [_row("claude-code", file, line, session_id, project,
                         _ts(event.get("timestamp")), role, "text", None, content,
                         event, str(etype or ""))]
        if isinstance(content, list):
            # cheap tool_result name resolution: tool_use id -> name, same line only
            id_to_name = {
                str(b.get("id")): str(b.get("name"))
                for b in content
                if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("id")
            }
            rows = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                kind = str(btype) if btype in BLOCK_KINDS else "other"
                tool_name = _tool_name(block)
                if kind == "tool_result" and tool_name is None:
                    tool_name = id_to_name.get(str(block.get("tool_use_id")))
                rows.append(_row("claude-code", file, line, session_id, project,
                                 _ts(event.get("timestamp")), role, kind, tool_name,
                                 _flatten_text(block), event, str(etype or "")))
            return rows
        return []

    # other event types: kind=other, keep the type, drop nothing
    return [_row("claude-code", file, line, session_id, project,
                 _ts(event.get("timestamp")), None, "other", None,
                 _other_text(event), event, str(etype or ""))]


# ---------------------------------------------------------------------------
# Incremental indexing
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")


def _pi_header_cwd(path: Path) -> str | None:
    try:
        with path.open() as f:
            first = f.readline()
        if not first.strip():
            return None
        ev = json.loads(first)
        if ev.get("type") == "session":
            return ev.get("cwd")
    except Exception:
        return None
    return None


def _read_lines(path: Path, after: int = 0) -> list[tuple[int, dict]]:
    out = []
    try:
        with path.open() as f:
            for i, line in enumerate(f, start=1):
                if i <= after:
                    continue
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append((i, json.loads(line)))
                except json.JSONDecodeError:
                    log.debug("skipping unparseable line %s:%d", path, i)
    except OSError as e:
        log.warning("cannot read %s: %s", path, e)
    return out


def _next_turn_id(con) -> int:
    return int(con.execute("select coalesce(max(turn_id), 0) + 1 from turns").fetchone()[0])


def _bulk_insert(con, source: str, path: Path, session_cwd: str | None = None) -> int:
    """Flatten one whole file in DuckDB and insert the turn rows in a single
    statement. Returns the number of rows added. Falls back to the per-row Python
    path if the bulk query fails (e.g. a line read_json_auto can't parse)."""
    file = str(path)
    sel = _bulk_select(source)
    cols = ", ".join(_BULK_OUT_COLS)
    # Materialize the file's flattened rows into a temp table, then insert them in
    # one statement, assigning turn_id = max(turn_id)+row_number(). The base CTE
    # tags each event with its 1-based line number (row_number over the file's
    # lines, matching parse_line's enumerate(f, 1)); the idx CTE carries it through
    # the block expansion so `line` is the event's line, not the block index.
    idx_cte = ("idx as (select ev, i, " + BLOCK + " as b, ln from base, " + BLOCK_IDX + ")")
    # claude needs the tool_use CTE (for the tool_result name backfill); pi does not.
    extra_cte = (",\n" + _TU_CTE) if source == "claude-code" else ""
    create_sql = ("create or replace temporary table _bulk as " +
                  _BULK_HEAD + ",\n" + idx_cte + extra_cte + "\n"
                  + sel.replace("from base, " + BLOCK_IDX, "from idx"))
    # the base CTE binds ?1 = file path; pi also binds ?2 = session_cwd
    create_params: list = [str(path.resolve())]
    if source == "pi":
        create_params.append(session_cwd)
    try:
        con.execute(create_sql, create_params)
        n = con.execute("select count(*) from _bulk").fetchone()[0]
        if n == 0:
            con.execute("drop table _bulk")
            return 0
        con.execute(
            "insert into turns (turn_id, source, file, " + cols + ") "
            "select (select coalesce(max(turn_id),0) from turns) "
            "+ row_number() over () as turn_id, "
            f"?, ?, {cols} from _bulk",
            [source, file])
        con.execute("drop table _bulk")
        return int(n)
    except Exception as e:
        log.warning("bulk insert failed for %s (%s); falling back to per-row",
                    file, str(e).splitlines()[0][:80])
        try:
            con.execute("drop table _bulk")
        except Exception:
            pass
        # fallback: the proven per-row path
        rows = [
            r
            for lineno, ev in _read_lines(path)
            for r in parse_line(source, file, lineno, ev, session_cwd=session_cwd)
        ]
        if rows:
            _insert_rows(con, rows, _next_turn_id(con))
        return len(rows)


def _insert_rows(con, rows: list[dict], start_id: int) -> None:
    for i, r in enumerate(rows):
        con.execute(
            "insert into turns (turn_id, source, file, line, session_id, project, ts,"
            " role, kind, tool_name, text, event_type, raw) values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [start_id + i, r["source"], r["file"], r["line"], r["session_id"], r["project"],
             r["ts"], r["role"], r["kind"], r["tool_name"], r["text"], r["event_type"], r["raw"]],
        )


def _upsert_file(con, file: str, source: str, mtime: float, size: int, lines: int) -> None:
    con.execute(
        "insert into indexed_files (file, source, mtime, size, lines, scanned_at) "
        "values (?,?,?,?,?,?) on conflict (file) do update set source=excluded.source,"
        " mtime=excluded.mtime, size=excluded.size, lines=excluded.lines,"
        " scanned_at=excluded.scanned_at",
        [file, source, mtime, size, lines, _now()],
    )


def decide(st: os.stat_result, prev: dict | None) -> str:
    """'skip' | 'append' | 'reindex' | 'index'.

    size is the strong signal; mtime is advisory (fs resolution varies and mtime can
      drift backwards on copy/restore):
      size equal   -> unchanged (skip)
      size grown   -> append from the last indexed line
      size shrunk  -> reindex the whole file
    """
    if prev is None:
        return "index"
    if st.st_size == prev["size"]:
        return "skip"
    if st.st_size > prev["size"]:
        return "append"
    return "reindex"


def index_file(con, source: str, path: Path) -> int:
    """Index one transcript per the incremental rules. Returns rows added."""
    st = path.stat()
    file = str(path)
    row = con.execute(
        "select file, source, mtime, size, lines from indexed_files where file = ?", [file]
    ).fetchone()
    prev = dict(zip(("file", "source", "mtime", "size", "lines"), row)) if row else None
    d = decide(st, prev)
    log.debug("%s -> %s", file, d)
    if d == "skip":
        return 0

    session_cwd = _pi_header_cwd(path) if source == "pi" else None
    if d in ("index", "reindex"):
        if d == "reindex":
            con.execute("delete from turns where file = ?", [file])
        # full-file bulk load: one DuckDB round-trip per file
        n = _bulk_insert(con, source, path, session_cwd=session_cwd)
    else:  # append: only the new lines, per-row (append is rare and small)
        events = _read_lines(path, after=int(prev["lines"]))
        rows = [
            r
            for lineno, ev in events
            for r in parse_line(source, file, lineno, ev, session_cwd=session_cwd)
        ]
        n = len(rows)
        if rows:
            _insert_rows(con, rows, _next_turn_id(con))
    with path.open() as f:
        lines = sum(1 for _ in f)
    _upsert_file(con, file, source, st.st_mtime, st.st_size, lines)
    return n


def scan_roots(con, roots: dict[str, list], rebuild: bool = False) -> tuple[int, int, int]:
    """Scan all configured roots. Returns (files_seen, files_changed, turns_added)."""
    if rebuild:
        con.execute("delete from turns")
        con.execute("delete from indexed_files")
    seen = changed = added = 0
    for source, root_list in (roots or {}).items():
        for root in root_list:
            root = Path(root)
            if not root.exists():
                continue
            for path in sorted(root.rglob("*.jsonl")):
                if not path.is_file():
                    continue
                seen += 1
                st = path.stat()
                row = con.execute(
                    "select file, source, mtime, size, lines from indexed_files where file = ?",
                    [str(path)],
                ).fetchone()
                prev = dict(zip(("file", "source", "mtime", "size", "lines"), row)) if row else None
                if decide(st, prev) == "skip":
                    continue
                changed += 1
                added += index_file(con, source, path)
    return seen, changed, added


def init_db(con) -> bool:
    """Ensure the schema exists and try to LOAD the fts extension.

    Path A (handoff/04-from-ember.md): Daffyne never INSTALLs at runtime — a network
    fetch at first run would break offline use. If LOAD fails, recall falls back to
    ILIKE and `status` reports `fts: off (reason)`. Returns True when fts is loaded.
    """
    con.execute(SCHEMA)
    try:
        con.execute("LOAD fts")
        return True
    except Exception as e:
        log.info("fts unavailable (%s); recall will fall back to ILIKE",
                 str(e).splitlines()[0][:80])
        return False


def scan(con, cfg, rebuild: bool = False) -> tuple[int, int, int]:
    """Full scan entry point (CLI/MCP). Returns (files_seen, changed, turns_added)."""
    fts = init_db(con)
    seen, changed, added = scan_roots(con, cfg.roots, rebuild=rebuild)
    # DuckDB's fts index is not incremental: create it AFTER rows exist (creating on
    # an empty table then inserting leaves a silently-empty index), and drop+recreate
    # after any changed scan.
    if changed and fts:
        try:
            con.execute("PRAGMA drop_fts_index('turns')")
        except Exception:
            pass
        try:
            con.execute("PRAGMA create_fts_index('turns','turn_id','text')")
        except Exception as e:
            log.info("fts rebuild skipped: %s", str(e).splitlines()[0][:80])
    return seen, changed, added
