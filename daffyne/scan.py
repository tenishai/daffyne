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
    return " ".join(p for p in parts if p).strip()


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
    if d == "append":
        events = _read_lines(path, after=int(prev["lines"]))
    else:
        if d == "reindex":
            con.execute("delete from turns where file = ?", [file])
        events = _read_lines(path)
    rows = [
        r
        for lineno, ev in events
        for r in parse_line(source, file, lineno, ev, session_cwd=session_cwd)
    ]
    if rows:
        _insert_rows(con, rows, _next_turn_id(con))
    with path.open() as f:
        lines = sum(1 for _ in f)
    _upsert_file(con, file, source, st.st_mtime, st.st_size, lines)
    return len(rows)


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
