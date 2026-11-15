"""techne recall source adapter. techne is imported lazily so Daffyne installs
without it; the entry point is registered in pyproject.toml."""
from __future__ import annotations

import datetime as _dt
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
        if not os.path.exists(self.db_path):
            return False
        try:
            con = self._con(read_only=True)
            con.execute("select count(*) from turns")
            # last scan < 7 days
            row = con.execute(
                "select max(scanned_at) from indexed_files"
            ).fetchone()
            con.close()
            if row and row[0] is not None:
                last = row[0]
                if not isinstance(last, _dt.datetime):
                    last = _dt.datetime.fromisoformat(str(last).replace("Z", ""))
                if _dt.datetime.now(_dt.UTC).replace(tzinfo=None) - last > _dt.timedelta(days=7):
                    return False
            return True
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
