#!/usr/bin/env python3
"""bench — the live bench (note 26 item 2). Runs the four bench configs (base,
redact, ship, ship_nored) against a real transcript corpus and prints ONE table:
took, bytes, blocks (total-used-free), redacted, marker rows, the five secret-
SHAPE counts, and whether the anchor recall lands.

THE RULE (note 26, non-negotiable): COUNTS ONLY. This script never prints a row's
text. The shape counts are the number of rows CONTAINING a shape (DuckDB
regexp_matches), and the anchor check is a boolean + row count — never the row.
That is what makes it fine for a local model to run on a real corpus: nothing a
person typed is emitted, only aggregates and a yes/no.

DuckDB's regex engine is RE2: no lookbehind/lookahead. The shape patterns here are
deliberately RE2-safe (plain patterns, no lookaround) — they count the *unredacted*
residue, which is why they are the bench's leak signal (a well-redacted build shows
0 on all of them).

The block columns (total-used-free) come from `pragma_database_size()` AFTER a
`CHECKPOINT`: DuckDB reports 0 blocks until the WAL is flushed to the main file, so
the checkpoint is what makes used/free (and their difference, the dead-block signal
from note 22) meaningful.

Env (required):
  DAFFYNE_BENCH_ROOT   the corpus root (a dir of .jsonl)
  DAFFYNE_BENCH_OUT    the output .duckdb file (deleted before each run)
Env (optional, defaults are the note-26 corpus values):
  DAFFYNE_BENCH_ANCHOR   the recall query term (default "SSO reauth")
  DAFFYNE_BENCH_ANCHOR_HIT the substring a landing row must contain (default "#129")

The live row in handoff/STATUS.md is the builder's to run (note 26 item 2); Ember
spot-checks. `make bench` invokes this.
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

import duckdb
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from daffyne.scan import init_db, scan  # noqa: E402
from daffyne.config import Config  # noqa: E402
from daffyne.recall import recall as do_recall  # noqa: E402

BENCH = Path(__file__).resolve().parent.parent / "bench"  # bench/*.yaml
CONFIGS = ["base", "redact", "ship", "ship_nored"]

# RE2-safe shape patterns (no lookaround): the five leak signals. Counted as "rows
# whose text matches" — a well-redacted build is 0 on every one.
from daffyne import redact  # noqa: E402  (shape patterns derive from the redactor)

def _re2safe(pattern: str) -> str:
    """Strip lookbehind/lookahead so a redactor pattern counts under DuckDB's RE2
    engine (which has no lookaround). The lookbehind's job (anchor at a run's
    start) is dropped; the counted residue is the pattern body, which is what
    redaction should have removed."""
    return re.sub(r"\(\?<[!=][^)]*\)", "", pattern)


def _shape_patterns() -> dict:
    """The shape patterns, DERIVED from the redactor so the bench never drifts from
    it (the count is a leak signal: a well-redacted build is 0 where the redactor
    replaces). The five: private-key header/footer + the redactor's own three
    shape classes (url-credential, jwt, github-token)."""
    by_class = {c: p.pattern for c, p, _ in redact._PATTERNS}
    return {
        "priv-key-header": redact._KEY_HEADER.pattern,
        "priv-key-footer": redact._KEY_FOOTER.pattern,
        "url-credential": _re2safe(by_class.get(
            "url-credential", r"[a-z][a-z0-9+.\-]*://[^/\s:@]+:[^@\s]+@")),
        "jwt": _re2safe(by_class.get("jwt", r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+")),
        "github-token": _re2safe(by_class.get(
            "github-token", r"gh[pousr]_[A-Za-z0-9]{20,}")),
    }


SHAPES = _shape_patterns()


def _write_config(name: str, root: str, out: str) -> Path:
    """Render bench/<name>.yaml with ${DAFFYNE_BENCH_ROOT/OUT} substituted by the
    actual env values, to a temp file, and return its path. (Config.load does not
    expand env in db:/roots:, so the resolved paths go in explicitly.)"""
    raw = (BENCH / f"{name}.yaml").read_text()
    root_v = str(Path(os.path.expanduser(root)).resolve())
    out_v = str(Path(os.path.expanduser(out)).resolve())
    text = (raw.replace("${DAFFYNE_BENCH_ROOT}", root_v)
              .replace("${DAFFYNE_BENCH_OUT}", out_v))
    data = yaml.safe_load(text)
    tmp = BENCH / f".tmp-{name}.yaml"
    tmp.write_text(yaml.safe_dump(data, sort_keys=False))
    return tmp


def _blocks(db: Path):
    """(total, used, free, size_bytes) from pragma_database_size() after a
    CHECKPOINT (blocks report 0 until the WAL is flushed)."""
    con = duckdb.connect(str(db), read_only=False)
    con.execute("CHECKPOINT")
    total, used, free = con.execute(
        "select total_blocks, used_blocks, free_blocks from pragma_database_size()"
    ).fetchone()
    con.close()
    return total, used, free, db.stat().st_size


def _shape_counts(con) -> dict:
    """Count rows whose text matches each RE2-safe shape. COUNTS ONLY."""
    return {
        name: con.execute(
            "select count(*) from turns where regexp_matches(text, ?)", [pat]
        ).fetchone()[0]
        for name, pat in SHAPES.items()
    }


def _anchor(con, anchor: str, hit: str) -> tuple[int, bool]:
    """Does recall(anchor) return a row containing `hit`? (n_rows, hit_found).
    COUNTS + BOOLEAN ONLY — never prints the row's text."""
    rows = do_recall(con, anchor, limit=50)
    found = any(hit in (r.get("text") or "") for r in rows)
    return len(rows), found


def run_one(name: str, root: str, out: str, anchor: str, hit: str) -> dict:
    db = Path(os.path.expanduser(out))
    if db.exists():
        db.unlink()
    db.parent.mkdir(parents=True, exist_ok=True)
    cfg_path = _write_config(name, root, out)
    saved = os.environ.get("DAFFYNE_CONFIG")
    os.environ["DAFFYNE_CONFIG"] = str(cfg_path)
    try:
        cfg = Config.load(None)  # resolves db from the temp config
        con = duckdb.connect(str(db), read_only=False)
        init_db(con)
        t0 = time.monotonic()
        seen, changed, added, redacted = scan(con, cfg, rebuild=True)
        took = time.monotonic() - t0
        shapes = _shape_counts(con)
        n, hit_found = _anchor(con, anchor, hit)
        con.close()
        total, used, free, size_bytes = _blocks(db)
        marker = duckdb.connect(str(db), read_only=False).execute(
            "select count(*) from turns where text like '%[redacted:%'"
        ).fetchone()[0]
        return {
            "config": name, "took": took, "bytes": size_bytes,
            "blocks": f"{total}-{used}-{free}",
            "redacted": redacted, "marker": marker,
            **shapes, "anchor_rows": n, "anchor_hit": hit_found,
        }
    finally:
        try:
            cfg_path.unlink()
        except Exception:
            pass
        # restore (or drop) DAFFYNE_CONFIG; each run set it itself.
        if saved is None:
            os.environ.pop("DAFFYNE_CONFIG", None)
        else:
            os.environ["DAFFYNE_CONFIG"] = saved


def main() -> int:
    root = os.environ.get("DAFFYNE_BENCH_ROOT")
    out = os.environ.get("DAFFYNE_BENCH_OUT")
    if not root or not out:
        sys.stderr.write(
            "bench: set DAFFYNE_BENCH_ROOT (corpus dir) and DAFFYNE_BENCH_OUT "
            "(output .duckdb). Anchor/hit default to the note-26 corpus values.\n")
        return 2
    anchor = os.environ.get("DAFFYNE_BENCH_ANCHOR", "SSO reauth")
    hit = os.environ.get("DAFFYNE_BENCH_ANCHOR_HIT", "#129")
    if not Path(os.path.expanduser(root)).exists():
        sys.stderr.write(f"bench: corpus root not found: {root}\n")
        return 2

    print(f"corpus: {root}\nout:    {out}\nanchor: {anchor!r} -> hit {hit!r}\n"
          f"(counts only — no row text is printed)\n")
    results = [run_one(name, root, out, anchor, hit) for name in CONFIGS]

    cols = ["config", "took", "bytes", "blocks", "redacted", "marker",
            "priv-key-header", "priv-key-footer", "url-credential", "jwt",
            "github-token", "anchor_rows", "anchor_hit"]
    widths: dict[str, int] = {}
    rows = []
    for r in results:
        cells = []
        for c in cols:
            v = r[c]
            s = (f"{v:.1f}s" if c == "took" else
                 f"{v / 1048576:.1f}MB" if c == "bytes" else
                 str(v))
            cells.append(s)
            widths[c] = max(widths.get(c, len(c)), len(s))
        rows.append(cells)
    print("  ".join(c.ljust(widths[c]) for c in cols))
    print("  ".join("-" * widths[c] for c in cols))
    for cells in rows:
        print("  ".join(cells[i].ljust(widths[cols[i]]) for i in range(len(cols))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
