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
  event_type  varchar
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


# note 17 item 2: the copy fields a non-message event may carry, joined into text
# after the bare `type`. Beyond the generic {title, prompt, content} the paths
# already read, this adds the title fields Ember found dead-but-valuable: a
# session's title is the best single line about a session we will ever get.
# Keep _other_text (Python) and _other_text_sql (SQL) on this SAME list — the
# design pins the two paths equal.
_EXTRA_TEXT_KEYS = (
    "title", "prompt", "content",
    "aiTitle", "customTitle", "summary", "prUrl", "prRepository",
)


def _other_text(event: dict) -> str:
    parts = [str(event.get("type") or "")]
    for key in _EXTRA_TEXT_KEYS:
        v = event.get(key)
        if isinstance(v, str) and v:
            parts.append(v)
    return " ".join(p for p in parts if p).strip()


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
# claude: parse_line expands message.content ONLY for user/assistant/system events;
# any other event type yields exactly one 'other' row with no content expansion.
# Gate the expansion on the event type so a non-message line with an array content
# (e.g. api-request-blob) does NOT fan out into one row per block.
MSG_TYPES = "('user','assistant','system')"
IS_MSG = "json_extract_string(ev, '$.type') in " + MSG_TYPES
# expansion bound for claude: 0 (one row) unless it is a message type with an array
N_CLAUDE = ("coalesce((case when " + IS_MSG + " and " + IS_ARR + " "
             "then json_array_length(" + MC + ") end), 0)")
# block index: a correlated per-row expansion. 1.2.2's generate_series does NOT
# row-scope a scalar bound (it cross-joins), so use LATERAL + unnest(range(...)).
# range(0, N+1) yields 0..N: for a scalar content (N=0) that is just [0] (one row,
# b=null); for an array of length L it is 0..L (L real blocks + one null-tail).
# json_array_length returns HUGEINT; cast to bigint so range() binds (HUGEINT +
# a literal promotes to HUGEINT, which range() rejects). `_bound` is the per-row
# length expression (pi: N, claude: N_CLAUDE, which is 0 for non-message types).
def _block_idx(bound: str) -> str:
    return ("LATERAL (select unnest(range(0::bigint, cast(" + bound + " as bigint) "
            "+ 1::bigint)) as i)")

BLOCK_IDX = _block_idx(N)            # pi
BLOCK_IDX_CLAUDE = _block_idx(N_CLAUDE)  # claude: no expansion for non-message types
# the block element: arrays index directly; scalars have no block (b is null).
BLOCK = "case when " + IS_ARR + " then (" + MC + " -> i) else null end"
# claude: b is null for non-message types (they emit a single 'other' row using
# _other_text, never a content block) and for scalar/null content; a real block
# only for a message type with array content.
BLOCK_CLAUDE = ("case when " + IS_MSG + " and " + IS_ARR + " then (" + MC + " -> i) "
                "else null end")

# a real block: b is non-null (true only for in-bounds array indices). The emit
# rule mirrors parse_line exactly: a pi event emits a row ONLY for each real
# block of its array content (parse_line returns [] when content is not a list),
# EXCEPT the session header, which emits one 'other' row even without list content.
# The null-tail (i == N on an array) has b=null and is dropped.
# Note: json_type(null) is NULL (not FALSE), so IS_ARR must be coalesced for the
# session-header branch to fire on events that have no message at all.
IS_ARRF = "coalesce(" + IS_ARR + ", false)"
IS_REALBLOCK = "b is not null"
IS_SESSION = "json_extract_string(ev, '$.type') = 'session'"
# pi: one row per real content block, plus the single session-header row.
EMIT_WHERE = ("(" + IS_ARR + " and " + IS_REALBLOCK + ") or "
              "(" + IS_SESSION + " and i = 0)")
# claude: only message types (user/assistant/system) expand content. A message
# type with an array emits its real blocks (b non-null); with STRING content
# emits the single i=0 row (kind=text); with null/absent content emits NO row
# (matching parse_line, which returns [] for a message type whose content is
# neither a str nor a list). Any non-message event type emits exactly one i=0
# row (kind=other, _other_text) — never a content expansion.
EMIT_WHERE_CLAUDE = ("(" + IS_MSG + " and ((" + IS_ARR + " and " + IS_REALBLOCK + ") or "
                     "(" + IS_STR + " and i = 0))) or "
                     "(not " + IS_MSG + " and i = 0)")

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


def _bulk_select(source: str, skip: list[str] | None = None,
                 kinds: list[str] | None = None) -> str:
    """The SELECT that flattens one file's events into turns-shaped columns.

    Column order MUST match _INSERT_COLS below: turn_id, source, file, line,
    session_id, project, ts, role, kind, tool_name, text, event_type. (There is
    no `raw` column — note 17 item 4 dropped it; the transcript stays on disk and
    each row names its file:line, which `daffyne show` opens.)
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
        return _build_select(session_id, project, role, kind, tool_name, text,
                             event_type, ts, skip=skip, kinds=kinds)

    # claude-code
    project = "json_extract_string(ev, '$.cwd')"
    session_id = "json_extract_string(ev, '$.sessionId')"
    # role: parse_line keeps message.role for message types and None for any other
    # event type (a non-message event may still carry a message.role, but the row
    # is kind=other with no role).
    role = ("case when " + IS_MSG + " then json_extract_string(ev, '$.message.role') "
            "else null end")
    # kind mirrors parse_line: non-message event types -> 'other' (one row, no
    # content expansion); message types -> the block's kind (array) or 'text' (scalar).
    kind = (
        "case\n"
        "  when not " + IS_MSG + " then 'other'\n"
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
    # text: non-message types use _other_text (type + title + prompt + content);
    # message types use the block flatten (or the scalar content string when b
    # is null). For a non-message line b is null (BLOCK_CLAUDE), so _flatten_case
    # would use the scalar branch — which for claude pulls message.content. We
    # must override that with _other_text for non-message types, so branch on IS_MSG.
    # other_text = _other_text_sql(): the SAME _EXTRA_TEXT_KEYS list the Python path
    # uses, generated, so the per-file bulk and staged SQL cannot drift (note 19).
    other_text = _other_text_sql()
    text = ("case when not " + IS_MSG + " then " + other_text + " else ("
            + _flatten_case("claude-code") + ") end")
    event_type = "coalesce(json_extract_string(ev, '$.type'), '')"
    ts = "json_extract_string(ev, '$.timestamp')"
    # join the tool_use CTE so a tool_result block resolves its tool_use's name;
    # the join is null-safe (LEFT) and only matches on (line, tool_use_id), so
    # non-tool_result rows (and tool_use rows, which use their own name) are
    # unaffected — tu.name is null for them and the CASE short-circuits.
    join = (" left join tu on tu.ln = idx.ln and tu.tuid is not null and "
            "tu.tuid = json_extract_string(b, '$.tool_use_id')")
    return _build_select(session_id, project, role, kind, tool_name, text,
                         event_type, ts, join=join,
                         block_idx=BLOCK_IDX_CLAUDE,
                         emit_where=EMIT_WHERE_CLAUDE, skip=skip, kinds=kinds)


# claude _other_text as SQL: joins the non-empty of the SAME _EXTRA_TEXT_KEYS the
# Python _other_text uses (generated from that list, so the two paths cannot
# drift), with a single space. Build them space-separated then collapse runs of
# whitespace to one space (a null part contributes '' and would otherwise leave
# gaps). Used by _bulk_select for non-message (kind=other) claude rows.
def _other_text_sql() -> str:
    parts = []
    for key in ("type",) + _EXTRA_TEXT_KEYS:
        parts.append(f"coalesce(json_extract_string(ev, '$.{key}'), '')")
    joined = " || ' ' || ".join(parts)
    return f"regexp_replace(trim({joined}), ' +', ' ')"


def _skip_clause(skip: list[str]) -> str:
    """A WHERE clause excluding turns whose event_type is in `skip` (note 16 item
    2). Returns '' when nothing is skipped. Applied to the emit WHERE so a skipped
    event emits no row (the file is still counted in `files seen`)."""
    if not skip:
        return ""
    lit = ",".join("'" + s.replace("'", "''") + "'" for s in skip)
    return f" json_extract_string(ev, '$.type') not in ({lit})"


def _build_select(session_id, project, role, kind, tool_name, text, event_type, ts,
                  join: str = "", block_idx: str = BLOCK_IDX,
                  emit_where: str = EMIT_WHERE,
                  skip: list[str] | None = None,
                  kinds: list[str] | None = None) -> str:
    """Assemble the flatten SELECT from its per-source column expressions.

    Column order MUST match _BULK_OUT_COLS: line, session_id, project, ts,
    role, kind, tool_name, text, event_type. ts is normalized to naive-UTC
    (matching _ts) via try_cast; an unparseable/missing ts is null (claude) or
    floored to 1970 (pi). `join` is an optional extra FROM/JOIN clause (the
    claude tool_result backfill joins a tool_use CTE); `block_idx`/`emit_where`
    are the per-source expansion bound and emit rule (pi vs claude). There is no
    raw column (note 17 item 4): the transcript stays on disk, each row names
    its file:line, and `daffyne show` opens it. `skip` (by event type, note 16)
    and `kinds` (by content kind, note 19) are ANDed onto the emit where.
    """
    select = (
        "select\n"
        "  idx.ln as line,\n"
        "  " + session_id + " as session_id,\n"
        "  " + project + " as project,\n"
        "  try_cast(" + ts + " as timestamp) as ts,\n"
        "  " + role + " as role,\n"
        "  " + kind + " as kind,\n"
        "  " + tool_name + " as tool_name,\n"
        "  replace(" + text + ", chr(0), chr(65533)) as text,\n"  # NUL -> U+FFFD at ingest
        "  " + event_type + " as event_type\n"
        "from idx" + join + "\n"
        "where "
    )
    # Build the WHERE directly: the emit gate plus skip (event type, note 16) and
    # kinds (content kind, note 19), each ANDed. No string-replace — the previous
    # replace-on-emit_where was fragile to parenthesization and silently dropped
    # the skip clause (fixed note 17); building it is the only safe way.
    parts = ["(" + emit_where + ")"]
    for clause in (_skip_clause(skip or []), _kinds_clause(kinds, kind)):
        if clause:
            parts.append(clause)
    return select + " and ".join("(" + p + ")" for p in parts)


def _kinds_clause(kinds: list[str] | None, kind: str) -> str:
    """`(<kind expr>) in ('text','thinking',...)` — note 19 item 1. None = index
    all (the default, no clause); an empty list = index nothing (1=0)."""
    if kinds is None:
        return ""
    if not kinds:
        return "1=0"
    return ("(" + kind + ") in (" + ",".join("'" + k + "'" for k in kinds) + ")")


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
    # tool_result content is a string OR a list of sub-blocks. Mirror _flatten_text:
    # a string content is kept as-is; a list content is the newline-join of the
    # text fields of its type=='text' sub-blocks (non-text sub-blocks, e.g.
    # tool_reference, contribute nothing). Branch on json_type of the content.
    tr_content = "b -> '$.content'"
    tr_str = "json_type(" + tr_content + ") = 'VARCHAR'"
    tr_list = "json_type(" + tr_content + ") = 'ARRAY'"
    tr_list_text = (
        "array_to_string("
        "list_transform("
        "list_filter(json_extract_string(b, '$.content')::JSON[], "
        "(x) -> json_extract_string(x, '$.type') = 'text'), "
        "(x) -> coalesce(json_extract_string(x, '$.text'), '')), chr(10))"
    )
    tr = ("case when " + tr_str + " then coalesce(json_extract_string(b, '$.content'), '') "
          "when " + tr_list + " then " + tr_list_text + " else '' end")
    # pi: a non-array message emits no row (parse_line returns []), and a session
    # header's text is _other_text (type + title + prompt + content). The scalar
    # branch is reached only for the session header (the only pi event with no
    # array content that emits a row).
    if source == "pi":
        # the session header's text is the SAME _other_text the claude path uses
        # (_other_text_sql), so both stay on the one _EXTRA_TEXT_KEYS list.
        scalar = _other_text_sql()
    else:
        scalar = "coalesce(json_extract_string(ev, '$.message.content'), '')"
    parts = [
        "case when b is null then " + scalar + " else (",
        "case " + bt,
        "  when 'text' then coalesce(json_extract_string(b, '$.text'), '')",
        "  when 'thinking' then coalesce(json_extract_string(b, '$.thinking'), '')",
        "  when 'tool_use' then coalesce(json_extract_string(b, '$.name'), '')",
        "    || ' ' || coalesce(json_extract(b, '$.input'), '')",
        "  when 'tool_result' then " + tr,
        "  when 'image' then '[image]'",
        "  else '' end) end",
    ]
    return "\n".join(parts)


# column order for the bulk insert; must match _bulk_select's output (minus the
# leading turn_id/file that the insert supplies).
_BULK_OUT_COLS = ("line", "session_id", "project", "ts", "role", "kind", "tool_name",
                  "text", "event_type")


def _row(source, file, line, session_id, project, ts, role, kind,
         tool_name, text, event, event_type) -> dict:
    # No `raw` field (note 17 item 4): the transcript stays on disk and each row
    # names its file:line, which `daffyne show` opens.
    return dict(source=source, file=file, line=line, session_id=session_id,
                project=project, ts=ts, role=role, kind=kind, tool_name=tool_name,
                text=_deNUL(text), event_type=event_type)


def _deNUL(s: str) -> str:
    """Replace NUL (U+0000) with the replacement char (U+FFFD). A NUL is not
    searchable, so recall loses nothing; doing it at ingest in BOTH paths keeps
    the count gate at strict delta-0 by construction (DuckDB's JSON reader and
    json.loads treat embedded NULs differently - one drops it, one keeps it)."""
    return s.replace("\x00", "\ufffd")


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


# ---------------------------------------------------------------------------
# NUL reconciliation (the only per-file Python fix-up in the bulk path)
# ---------------------------------------------------------------------------


def _fix_nul_text(con, source: str, files: list[Path]) -> None:
    """Repair turns.text for lines whose verbatim text contains a NUL
    escape (\\u0000). read_json/read_json_auto DROP NUL bytes when decoding JSON,
    so the DuckDB-flattened `text` for such lines is missing the NULs that
    json.loads (and parse_line) preserve. Only the handful of affected lines are
    re-derived in Python (parse_line) and matched back by (file, line, kind).
    This is the one case where the bulk `text` is not byte-identical to
    parse_line; it is rare (terminal NUL bytes in pasted output)."""
    for f in files:
        fr = str(f.resolve())
        try:
            with f.open() as fh:
                nul_lns = [i for i, ln in enumerate(fh, start=1)
                           if ln.strip() and "\\u0000" in ln]
        except Exception:
            continue
        if not nul_lns:
            continue
        cwd = _pi_header_cwd(f) if source == "pi" else None
        # re-derive the Python rows for the NUL lines (keyed by line) and set the
        # deNUL'd text. (There is no raw column to fix anymore — note 17 item 4;
        # the text is already deNUL'd at ingest in the bulk SQL, so this is a
        # belt-and-braces reconciliation of the two paths' text.)
        fix = {}   # (line, kind) -> text
        for lineno, ev in _read_lines(f):
            if lineno not in nul_lns:
                continue
            for r in parse_line(source, fr, lineno, ev, session_cwd=cwd):
                fix[(lineno, r["kind"])] = r["text"]
        for (ln, kind), text in fix.items():
            con.execute(
                "update turns set text=? where file=? and line=? and kind=?",
                [text, fr, ln, kind])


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


def _bulk_insert(con, source: str, path: Path, session_cwd: str | None = None,
                 skip: list[str] | None = None, kinds: list[str] | None = None,
                 redact: bool = False, redact_extra: list[str] | None = None) -> tuple[int, int]:
    """Flatten one whole file in DuckDB and insert the turn rows in a single
    statement. Returns (rows_added, redacted). Falls back to the per-row Python
    path if the bulk query fails (e.g. a line read_json_auto can't parse). When
    `redact` is on the rows are redacted on the `_bulk` temp table BEFORE the
    insert (note 22 item 1), so `turns` is never updated by the redaction pass."""
    file = str(path)
    sel = _bulk_select(source, skip=skip, kinds=kinds)
    cols = ", ".join(_BULK_OUT_COLS)
    # per-source block element + expansion bound (claude gates on event type):
    # pi expands any array content; claude expands only message types' content.
    if source == "claude-code":
        block, block_idx = BLOCK_CLAUDE, BLOCK_IDX_CLAUDE
    else:
        block, block_idx = BLOCK, BLOCK_IDX
    # Materialize the file's flattened rows into a temp table, then insert them in
    # one statement, assigning turn_id = max(turn_id)+row_number(). The base CTE
    # tags each event with its 1-based line number (row_number over the file's
    # lines, matching parse_line's enumerate(f, 1)); the idx CTE carries it through
    # the block expansion so `line` is the event's line, not the block index.
    idx_cte = ("idx as (select ev, i, " + block + " as b, ln from base, " + block_idx + ")")
    # claude needs the tool_use CTE (for the tool_result name backfill); pi does not.
    extra_cte = (",\n" + _TU_CTE) if source == "claude-code" else ""
    create_sql = ("create or replace temporary table _bulk as " +
                  _BULK_HEAD + ",\n" + idx_cte + extra_cte + "\n"
                  + sel.replace("from base, " + block_idx, "from idx"))
    # the base CTE binds ?1 = file path; pi also binds ?2 = session_cwd
    create_params: list = [str(path.resolve())]
    if source == "pi":
        create_params.append(session_cwd)
    try:
        con.execute(create_sql, create_params)
        n = con.execute("select count(*) from _bulk").fetchone()[0]
        if n == 0:
            con.execute("drop table _bulk")
            return 0, 0
        red = _redact_bulk(con, redact_extra) if redact else 0
        con.execute(
            "insert into turns (turn_id, source, file, " + cols + ") "
            "select (select coalesce(max(turn_id),0) from turns) "
            "+ row_number() over () as turn_id, "
            f"?, ?, {cols} from _bulk",
            [source, file])
        con.execute("drop table _bulk")
        _fix_nul_text(con, source, [path])
        return int(n), red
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
        rows = _skip_rows(rows, skip)
        rows = _kinds_rows(rows, kinds)
        red = _redact_rows(rows, redact, redact_extra) if redact else 0
        if rows:
            _insert_rows(con, rows, _next_turn_id(con))
        return len(rows), red


def _skip_rows(rows: list[dict], skip: list[str] | None) -> list[dict]:
    """Drop rows whose event_type is in `skip` (the Python per-row path, which the
    bulk select's skip clause also enforces — keeping both paths consistent)."""
    if not skip:
        return rows
    s = set(skip)
    return [r for r in rows if r["event_type"] not in s]


def _kinds_rows(rows: list[dict], kinds: list[str] | None) -> list[dict]:
    """Drop rows whose kind is not in `kinds` (note 19 item 1). None = keep all
    (the default); an empty list keeps nothing. Mirrors the bulk select's kinds
    clause so the per-row and bulk paths agree."""
    if kinds is None:
        return rows
    k = set(kinds)
    return [r for r in rows if r["kind"] in k]


def _bulk_insert_staged(con, source: str, files: list[Path],
                        session_cwd_map: dict[str, str | None] | None = None,
                        skip: list[str] | None = None,
                        kinds: list[str] | None = None,
                        redact: bool = False,
                        redact_extra: list[str] | None = None) -> tuple[dict[str, int], int]:
    """Flatten a BATCH of files in one pass: read each file with the cheap, order-safe
    single-file read_json_auto (line numbers assigned per file via row_number() over (),
    proven deterministic), stage (file, ln, ev) rows, then run ONE flatten query over
    the whole staging table. This amortizes the expensive per-file flatten (the 3.5 ms
    query round-trip) across the batch — the per-file READ is still order-safe (no
    multi-file glob / partition window, which is non-deterministic; see docs/design.md).

    Returns {file: rows_added} (for indexed_files bookkeeping). Falls back to the
    per-file _bulk_insert for any file whose staging/flatten fails, so a single bad
    line cannot drop a whole batch.

    The flatten SQL is the same column expressions as _bulk_insert (recon-verified
    against parse_line); only the base differs — it is the staging table (which
    carries file + ln per row) instead of one read_json_auto(?1), and the tool_use
    backfill CTE is keyed by (file, ln) so it stays file-local across the batch.
    """
    if not files:
        return {}, 0
    session_cwd_map = session_cwd_map or {}
    cols = ", ".join(_BULK_OUT_COLS)
    if source == "claude-code":
        block, block_idx = BLOCK_CLAUDE, BLOCK_IDX_CLAUDE
    else:
        block, block_idx = BLOCK, BLOCK_IDX

    # 1) stage every file's ordered (file, ln, raw line) rows into a temp table. ev
    # is the line parsed to JSON (the flatten arrows on it); rawline is the verbatim
    # line (the `raw` column must be the original bytes, not a re-serialization, so
    # we keep it as a separate varchar rather than round-tripping ev through JSON).
    con.execute("create or replace temporary table _stage "
                "(file varchar, ln bigint, ev json)")
    stage_ok: list[Path] = []
    stage_sql = ("insert into _stage select $1, row_number() over (), line "
                 "from read_json_auto($2, " + JSONL_OPTS + ")")
    for f in files:
        fr = str(f.resolve())
        try:
            con.execute(stage_sql, [fr, fr])
            stage_ok.append(f)
        except Exception as e:
            log.warning("stage failed for %s (%s); per-file fallback", fr,
                        str(e).splitlines()[0][:80])
    if not stage_ok:
        con.execute("drop table _stage")
        return {}, 0

    # 2) ONE flatten over the staged rows. base = the staging table (carries file,
    # ln, ev). idx carries file/ln through the block expansion. For claude the
    # tool_use backfill CTE is keyed by (file, ln) so it never crosses files.
    base_cte = "base as (select file, ln, ev from _stage)"
    idx_cte = ("idx as (select file, ln, ev, i, " + block + " as b from base, "
               + block_idx + ")")
    if source == "claude-code":
        tu_cte = (",\ntu as (select file, ln, "
                  "json_extract_string(b, '$.id') as tuid, "
                  "json_extract_string(b, '$.name') as name "
                  "from idx where json_extract_string(b, '$.type') = 'tool_use')")
        tu_join = (" left join tu on tu.file = idx.file and tu.ln = idx.ln "
                   "and tu.tuid is not null and tu.tuid = json_extract_string(b, '$.tool_use_id')")
    else:
        tu_cte = ""
        tu_join = ""
    # reuse the per-source select (same column expressions as _bulk_insert), but on a
    # multi-file base: file comes from idx.file, and the pi header-cwd (?2) is derived
    # per file from its session row via a CTE (a batch spans many files).
    if source == "pi":
        cwd_cte = (",\npi_cwd as (select file, json_extract_string(ev, '$.cwd') as cwd "
                   "from base where json_extract_string(ev, '$.type') = 'session')")
        project_expr = "coalesce(pi_cwd.cwd, '')"
        extra_join = " left join pi_cwd on pi_cwd.file = idx.file"
    else:
        cwd_cte = ""
        project_expr = "json_extract_string(ev, '$.cwd')"
        extra_join = ""
    sel = _build_select(
        "json_extract_string(ev, '$.sessionId')" if source == "claude-code"
        else "json_extract_string(ev, '$.id')",
        project_expr,
        ("case when " + IS_MSG + " then json_extract_string(ev, '$.message.role') else null end"
         if source == "claude-code" else "json_extract_string(ev, '$.message.role')"),
        ("case\n  when not " + IS_MSG + " then 'other'\n  when " + IS_ARR + " then\n"
         "    case when json_extract_string(b, '$.type') in "
         "('text','thinking','tool_use','tool_result','image') "
         "then json_extract_string(b, '$.type')\n"
         "         else 'other' end\n  else 'text' end" if source == "claude-code"
         else ("case when " + IS_ARR + " then coalesce(json_extract_string(b, '$.type'), 'other') "
               "else 'other' end")),
        ("coalesce(case when json_extract_string(b, '$.type') = 'tool_use' "
         "then json_extract_string(b, '$.name') end, tu.name)"
         if source == "claude-code"
         else ("case when json_extract_string(b, '$.type') = 'tool_use' "
               "then json_extract_string(b, '$.name') end")),
        ("case when not " + IS_MSG + " then " + _other_text_sql() + " else ("
         + _flatten_case('claude-code') + ") end"
         if source == "claude-code" else _flatten_case('pi')),
        "coalesce(json_extract_string(ev, '$.type'), '')",
        ("json_extract_string(ev, '$.timestamp')"),
        join=tu_join + extra_join,
        block_idx=block_idx,
        emit_where=(EMIT_WHERE_CLAUDE if source == "claude-code" else EMIT_WHERE),
        skip=skip, kinds=kinds)
    # The select (from _build_select) projects `idx.ln as line` first, then the 8
    # columns. We need a `file` column as well, so inject `idx.file as file` as the
    # first projected column; the rest is unchanged.
    create_sql = ("create or replace temporary table _bulk as with " + base_cte + ",\n"
                  + idx_cte + tu_cte + cwd_cte + "\n"
                  + sel.replace("select\n  idx.ln as line,",
                               "select\n  idx.file as file,\n  idx.ln as line,", 1))
    try:
        con.execute(create_sql)
        # per-file counts (file column = the staged file)
        counts = {fr: 0 for fr in (str(f.resolve()) for f in stage_ok)}
        for fr, c in con.execute("select file, count(*) from _bulk group by 1").fetchall():
            if fr in counts:
                counts[fr] = int(c)
        n = con.execute("select count(*) from _bulk").fetchone()[0]
        if n > 0:
            red = _redact_bulk(con, redact_extra) if redact else 0
            con.execute(
                "insert into turns (turn_id, source, file, " + cols + ") "
                "select (select coalesce(max(turn_id),0) from turns) "
                "+ row_number() over () as turn_id, ?, file, " + cols + " from _bulk",
                [source])
        else:
            red = 0
        con.execute("drop table _bulk")
        con.execute("drop table _stage")
        _fix_nul_text(con, source, stage_ok)
        return counts, red
    except Exception as e:
        log.warning("staged flatten failed for %d files (%s); per-file fallback",
                    len(stage_ok), str(e).splitlines()[0][:80])
        try:
            con.execute("drop table _bulk")
        except Exception:
            pass
        counts = {}
        red = 0
        for f in stage_ok:
            cwd = session_cwd_map.get(str(f.resolve()),
                                      _pi_header_cwd(f) if source == "pi" else None)
            c, r = _bulk_insert(con, source, f, session_cwd=cwd,
                                skip=skip, kinds=kinds, redact=redact,
                                redact_extra=redact_extra)
            counts[str(f.resolve())] = c
            red += r
        con.execute("drop table _stage")
        return counts, red


def _insert_rows(con, rows: list[dict], start_id: int) -> None:
    for i, r in enumerate(rows):
        con.execute(
            "insert into turns (turn_id, source, file, line, session_id, project, ts,"
            " role, kind, tool_name, text, event_type) values (?,?,?,?,?,?,?,?,?,?,?,?)",
            [start_id + i, r["source"], r["file"], r["line"], r["session_id"], r["project"],
             r["ts"], r["role"], r["kind"], r["tool_name"], r["text"], r["event_type"]],
        )


def _redact_rows(rows: list[dict], redact: bool, redact_extra: list[str] | None) -> int:
    """Redact the `text` of a Python list of row dicts IN PLACE (the per-row
    append path, note 22 item 1). One implementation (daffyne/redact.redact);
    returns the number of rows changed. Mutates `rows` so the subsequent
    `_insert_rows` writes the redacted text — `turns` is never updated after.
    `redact` is accepted for a uniform call site (the caller guards on it)."""
    from . import redact as _r
    touched = 0
    for r in rows:
        t = r.get("text")
        if t is not None:
            nt = _r.redact(t, redact_extra)
            if nt != t:
                r["text"] = nt
                touched += 1
    return touched


def _redact_bulk(con, redact_extra: list[str] | None = None) -> int:
    """Redact the `text` column of the current `_bulk` temp table IN PLACE, before
    the rows are inserted into `turns` (note 22 item 1). One Python implementation
    (daffyne/redact.redact) over every staged row's text. Returns the number of
    rows changed. Column-agnostic: it introspects `_bulk` (which differs between
    the per-file and staged paths — the staged one carries a `file` column), so it
    works on both. Because the redaction happens on the temp table BEFORE the
    single insert into `turns`, the real table is never UPDATEd by the redaction
    pass — no row-group rewrites, no dead free blocks (note 22 item 1: the old
    `update turns set text=...` loop left ~40 % of the file as holes)."""
    from . import redact as _r
    info = con.execute("pragma table_info(_bulk)").fetchall()
    names = [r[1] for r in info]
    types = [r[2] for r in info]
    if "text" not in names:
        return 0
    tn = names.index("text")
    rows = con.execute("select * from _bulk").fetchall()
    new_rows = []
    touched = 0
    for row in rows:
        row = list(row)
        t = row[tn]
        if t is not None:
            nt = _r.redact(t, redact_extra)
            if nt != t:
                row[tn] = nt
                touched += 1
        new_rows.append(row)
    if touched:
        con.execute("drop table _bulk")
        con.execute("create or replace temporary table _bulk ("
                    + ", ".join(f"{n} {t}" for n, t in zip(names, types)) + ")")
        con.executemany("insert into _bulk values (" + ",".join("?" * len(names)) + ")",
                        new_rows)
    return touched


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


def index_file(con, source: str, path: Path, skip: list[str] | None = None,
               kinds: list[str] | None = None, redact: bool = False,
               redact_extra: list[str] | None = None) -> tuple[int, int]:
    """Index one transcript per the incremental rules. Returns (rows_added,
    redacted). Redaction happens on the staged rows BEFORE the insert (note 22
    item 1), never as an update on `turns`."""
    st = path.stat()
    file = str(path.resolve())
    row = con.execute(
        "select file, source, mtime, size, lines from indexed_files where file = ?", [file]
    ).fetchone()
    prev = dict(zip(("file", "source", "mtime", "size", "lines"), row)) if row else None
    d = decide(st, prev)
    log.debug("%s -> %s", file, d)
    if d == "skip":
        return 0, 0

    session_cwd = _pi_header_cwd(path) if source == "pi" else None
    if d in ("index", "reindex"):
        if d == "reindex":
            con.execute("delete from turns where file = ?", [file])
        # full-file bulk load: one DuckDB round-trip per file (redaction is on the
        # staged _bulk table, inside _bulk_insert)
        n, red = _bulk_insert(con, source, path, session_cwd=session_cwd,
                              skip=skip, kinds=kinds, redact=redact,
                              redact_extra=redact_extra)
    else:  # append: only the new lines, per-row (append is rare and small)
        events = _read_lines(path, after=int(prev["lines"]))
        rows = [
            r
            for lineno, ev in events
            for r in parse_line(source, file, lineno, ev, session_cwd=session_cwd)
        ]
        rows = _skip_rows(rows, skip)
        rows = _kinds_rows(rows, kinds)
        n = len(rows)
        red = _redact_rows(rows, redact, redact_extra) if redact else 0
        if rows:
            _insert_rows(con, rows, _next_turn_id(con))
    with path.open() as f:
        lines = sum(1 for _ in f)
    _upsert_file(con, file, source, st.st_mtime, st.st_size, lines)
    return n, red


def scan_roots(con, roots: dict[str, list], rebuild: bool = False,
               batch: int = 256, skip: list[str] | None = None,
               kinds: list[str] | None = None, redact: bool = False,
               redact_extra: list[str] | None = None) -> tuple[int, int, int, int]:
    """Scan all configured roots. Returns (files_seen, files_changed, turns_added).

    Changed files are split by decision:
    - 'index'/'reindex' (new or shrunk/changed) -> indexed in per-source BATCHES via
      _bulk_insert_staged (read per-file for line order, then ONE flatten over the
      batch; falls back to per-file _bulk_insert if a batch's flatten errors).
    - 'append' (size grew, line cursor intact) -> indexed per-file via index_file so
      only the new tail lines are added (the staged path re-reads the whole file and
      would double-count). Appends are rare and small, so per-file is fine.
    Rebuild clears the index first (everything is then 'index' -> batched)."""
    if rebuild:
        con.execute("delete from turns")
        con.execute("delete from indexed_files")
    seen = changed = added = redacted = 0
    for source, root_list in (roots or {}).items():
        full: list[Path] = []     # index/reindex -> staged batch
        appends: list[Path] = []   # append -> per-file index_file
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
                    [str(path.resolve())],
                ).fetchone()
                prev = dict(zip(("file", "source", "mtime", "size", "lines"), row)) if row else None
                d = decide(st, prev)
                if d == "skip":
                    continue
                changed += 1
                (appends if d == "append" else full).append(path)
        # full (re)indexes: per-source staged batches, recon-correct. Redaction is
        # on the staged _bulk table INSIDE _bulk_insert_staged (note 22 item 1), so
        # the count comes back from the insert, not a post-hoc update.
        if full:
            pmap = {str(p.resolve()): p for p in full}
            for i in range(0, len(full), batch):
                chunk = full[i:i + batch]
                counts, red = _bulk_insert_staged(con, source, chunk, skip=skip,
                                                  kinds=kinds, redact=redact,
                                                  redact_extra=redact_extra)
                redacted += red
                for fr, c in counts.items():
                    p = pmap[fr]
                    stt = p.stat()
                    with p.open() as f:
                        lines = sum(1 for _ in f)
                    _upsert_file(con, fr, source, stt.st_mtime, stt.st_size, lines)
                    added += c
        # appends: per-file, only the new tail lines (redaction inside index_file)
        for p in appends:
            a, red = index_file(con, source, p, skip=skip, kinds=kinds,
                               redact=redact, redact_extra=redact_extra)
            added += a
            redacted += red
    return seen, changed, added, redacted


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
    """Full scan entry point (CLI/MCP). Returns (files_seen, changed, turns_added,
    redacted) — redacted is the number of rows this run's redaction pass changed
    (note 20 item 2: `redacted: N` reports the run, not the table state)."""
    fts = init_db(con)
    seen, changed, added, redacted = scan_roots(con, cfg.roots, rebuild=rebuild,
                                               skip=cfg.skip_events, kinds=cfg.kinds,
                                               redact=cfg.redact,
                                               redact_extra=cfg.redact_extra)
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
    return seen, changed, added, redacted
