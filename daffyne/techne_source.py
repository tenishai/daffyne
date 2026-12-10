"""techne recall source adapter. techne is imported lazily so Daffyne installs
without it; the entry point is registered in pyproject.toml."""
from __future__ import annotations

import os

import duckdb


class DaffyneSource:
    name = "daffyne"
    escalation = False

    def __init__(self, db_path: str | None = None, config_path: str | None = None):
        if db_path:
            self.db_path = os.path.expanduser(db_path)
        else:
            # techne instantiates the entry point with no arguments, so the no-arg
            # constructor must resolve the db the same way the CLI does: from
            # ~/.daffyne/config.yaml (or --config PATH). Config.load reads the file
            # (or its defaults) and expands db to an absolute path. It consults no
            # environment variable, so there is none to honour here.
            from .config import Config
            self.db_path = str(Config.load(config_path).db)

    def _con(self, read_only: bool = True):
        return duckdb.connect(self.db_path, read_only=read_only)

    def health(self) -> bool:
        """Can this source serve rows: the db file exists, opens read-only, and
        `turns` holds at least one row. How long ago it was scanned is not asked:
        an index copied onto an agent's memory volume is never rescanned there,
        and a diary that stops being consulted a week after the copy would go
        quiet with nothing saying why (handoff/29). Freshness is the operator's
        business at `daffyne scan` time."""
        if not os.path.exists(self.db_path):
            return False
        try:
            con = self._con(read_only=True)
            try:
                (count,) = con.execute("select count(*) from turns").fetchone()
            finally:
                con.close()
            return count > 0
        except Exception:
            return False

    def search(self, topic: str, limit: int) -> list[dict]:
        from .recall import recall
        con = self._con(read_only=True)
        try:
            rows = recall(con, topic, limit=limit)
        finally:
            con.close()
        out = []
        for r in rows:
            out.append({
                "content": r["text"],
                "source_url": f"file://{r['file']}#L{r['line']}",
                "ts": str(r["ts"]),
                "source": r["source"],
                "project": r["project"],
            })
        return out
