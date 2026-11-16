"""CLI: daffyne {scan,recall,sql,status,mcp}."""
from __future__ import annotations

import argparse
import json
import logging
import sys

import duckdb

from .config import Config
from .recall import recall as do_recall
from .scan import scan
from .sqlguard import validate_select


def _open_db(cfg, read_only: bool):
    if read_only and not cfg.db.exists():
        print("no database found — run `daffyne scan` first", file=sys.stderr)
        sys.exit(2)
    if not read_only:
        cfg.db.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(cfg.db), read_only=read_only)


def cmd_scan(cfg, args) -> int:
    import time
    logging.basicConfig(level=getattr(logging, cfg.log_level.upper(), logging.INFO))
    con = _open_db(cfg, read_only=False)
    # say where we looked and the db path, before the counts (note 16 item 5):
    # a fresh run with no config file used to be silent about which roots were
    # scanned, and Shaz couldn't tell a slow rebuild from a hang.
    print(f"db: {cfg.db}")
    for src, roots in cfg.roots.items():
        for r in roots:
            print(f"root {src}: {r}")
    t0 = time.monotonic()
    seen, changed, added = scan(con, cfg, rebuild=args.rebuild)
    took = time.monotonic() - t0
    con.close()
    print(f"files seen: {seen}")
    print(f"changed: {changed}")
    print(f"turns added: {added}")
    print(f"took: {took:.1f} s")
    print(f"fts: {'rebuilt' if changed else 'unchanged'}")
    return 0


def cmd_recall(cfg, args) -> int:
    con = _open_db(cfg, read_only=True)
    try:
        con.execute("LOAD fts")
    except Exception:
        pass
    rows = do_recall(
        con, args.query,
        since=args.since, until=args.until, source=args.source,
        role=args.role, project=args.project,
        limit=args.limit, excerpt_chars=cfg.excerpt_chars,
        sort=args.sort,
    )
    con.close()
    if args.json:
        print(json.dumps(rows, default=str))
        return 0
    for r in rows:
        rk = f"{r['role'] or '-'}/{r['kind']}"
        proj = r["project"] or "-"
        print(f"{r['ts']}  {r['source']}  {proj}  {rk}  {r['text']}  {r['file']}:{r['line']}")
    return 0


def cmd_sql(cfg, args) -> int:
    reason = validate_select(args.query)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    con = _open_db(cfg, read_only=True)
    try:
        res = con.execute(args.query)
        cols = [d[0] for d in res.description]
        print("\t".join(cols))
        for row in res.fetchall():
            print("\t".join("" if v is None else str(v) for v in row))
    finally:
        con.close()
    return 0


def _fts_status(con) -> str:
    """Report FTS state. The DuckDB in-tree FTS index is rebuilt by `scan` after any
    changed scan, so post-scan it is consistent with the turns table. We verify it
    is present and usable; we can't cheaply prove row-level freshness, so we report
    'on' when the index answers a probe query, else 'off (reason)'."""
    try:
        con.execute("select fts_main_turns.match_bm25(turn_id, 'x') from turns limit 0")
        return "fts: on"
    except Exception as e:
        return f"fts: off ({str(e).splitlines()[0][:80]})"


def cmd_status(cfg, args) -> int:
    if not cfg.db.exists():
        print(f"db: {cfg.db}")
        print("files: 0")
        print("turns: 0")
        print("fts: off (no database)")
        return 0
    con = _open_db(cfg, read_only=True)
    files = con.execute("select count(*) from indexed_files").fetchone()[0]
    turns = con.execute("select count(*) from turns").fetchone()[0]
    last = con.execute("select max(scanned_at) from indexed_files").fetchone()[0]
    fts = _fts_status(con)
    con.close()
    print(f"db: {cfg.db}")
    for src, roots in cfg.roots.items():
        print(f"roots[{src}]: " + ", ".join(str(r) for r in roots))
    print(f"files: {files}")
    print(f"turns: {turns}")
    print(f"last scan: {last or 'never'}")
    print(fts)
    return 0


def cmd_mcp(cfg, args) -> int:
    from .mcp_server import serve
    serve(cfg)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="daffyne")
    p.add_argument("--config", default=None,
                   help="path to config.yaml (default ~/.daffyne/config.yaml)")
    p.add_argument("--db", default=None,
                   help="override the database path from config")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("scan")
    sp.add_argument("--rebuild", action="store_true")
    sp.set_defaults(func=cmd_scan)

    sp = sub.add_parser("recall")
    sp.add_argument("query")
    sp.add_argument("--since")
    sp.add_argument("--until")
    sp.add_argument("--source")
    sp.add_argument("--role")
    sp.add_argument("--project")
    sp.add_argument("--limit", type=int, default=20)
    sp.add_argument("--sort", choices=["score", "newest", "oldest"], default="score",
                    help="order results: score (BM25, default), newest, oldest")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_recall)

    sp = sub.add_parser("sql")
    sp.add_argument("query")
    sp.set_defaults(func=cmd_sql)

    sp = sub.add_parser("status")
    sp.set_defaults(func=cmd_status)

    sp = sub.add_parser("mcp")
    sp.set_defaults(func=cmd_mcp)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = Config.load(args.config)
    if args.db:
        from pathlib import Path
        cfg.db = Path(args.db).expanduser()
    return args.func(cfg, args)


if __name__ == "__main__":
    sys.exit(main())
