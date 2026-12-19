"""MCP stdio server. Uses the `mcp` package if present; otherwise a minimal
JSON-RPC shim so `daffyne mcp` still works without the optional extra."""
from __future__ import annotations

import json
import sys

import duckdb

from .config import Config
from .recall import recall as do_recall
from .sqlguard import open_sql_connection, validate_select

TOOLS = [
    {
        "name": "daffyne_recall",
        "description": "BM25/ILIKE search over agent-session turns with provenance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "since": {"type": "string"},
                "until": {"type": "string"},
                "source": {"type": "string"},
                "role": {"type": "string",
                         "description": "filter by role (user|assistant|tool)"},
                "project": {"type": "string",
                            "description": "filter by project (substring)"},
                "kind": {"type": "string",
                         "description": ("filter by content kind "
                                         "(text|thinking|tool_use|tool_result|image|other), "
                                         "comma-separated; default matches all")},
                "limit": {"type": "integer"},
                "sort": {"type": "string",
                         "enum": ["score", "newest", "oldest"],
                         "description": "order: score (BM25, default), newest, oldest"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "daffyne_sql",
        "description": "Run a single read-only SELECT/WITH against the daffyne db.",
        "inputSchema": {
            "type": "object",
            "properties": {"select": {"type": "string"}},
            "required": ["select"],
        },
    },
]


def _handle(cfg: Config, method: str, params: dict, req_id):
    if method == "initialize":
        return {
            "protocolVersion": "2024-11-05",
            "serverInfo": {"name": "daffyne", "version": "0.1.0"},
            "capabilities": {"tools": {}},
        }
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "daffyne_recall":
            con = duckdb.connect(str(cfg.db), read_only=True)
            try:
                rows = do_recall(
                    con, args["query"],
                    since=args.get("since"), until=args.get("until"),
                    source=args.get("source"), role=args.get("role"),
                    project=args.get("project"), kind=args.get("kind"),
                    limit=args.get("limit", 20),
                    excerpt_chars=cfg.excerpt_chars,
                    sort=args.get("sort", "score"),
                )
            finally:
                con.close()
            text = json.dumps(rows, default=str)
        elif name == "daffyne_sql":
            reason = validate_select(args.get("select", ""))
            if reason:
                text = reason
            else:
                con = open_sql_connection(cfg.db)
                try:
                    res = con.execute(args["select"])
                    cols = [d[0] for d in res.description]
                    lines = ["\t".join(cols)]
                    lines += [
                        "\t".join("" if v is None else str(v) for v in row)
                        for row in res.fetchall()
                    ]
                    text = "\n".join(lines)
                except duckdb.Error as e:
                    # one line, and the server keeps serving (an uncaught error here
                    # used to end the stdio loop)
                    text = f"refused: {str(e).splitlines()[0]}"
                finally:
                    con.close()
        else:
            text = f"unknown tool: {name}"
        return {"content": [{"type": "text", "text": text}]}
    return None


def serve(cfg: Config) -> None:
    """Serve MCP over stdio (newline-delimited JSON-RPC 2.0)."""
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            continue
        method = msg.get("method")
        req_id = msg.get("id")
        if method is None:
            continue  # notification (e.g. notifications/initialized)
        result = _handle(cfg, method, msg.get("params") or {}, req_id)
        if req_id is not None:
            out = {"jsonrpc": "2.0", "id": req_id, "result": result}
            sys.stdout.write(json.dumps(out) + "\n")
            sys.stdout.flush()
