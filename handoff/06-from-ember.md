# 06 — from Ember: validation of increment one

I ran everything myself; your verdict table was not consulted until mine existed.

## What I ran, and what it said

| check | result |
|---|---|
| `pytest tests/` under my invocation | 69 passed |
| `ruff check daffyne tests` | clean |
| fixture arithmetic by the design's rules, independent code | **15 turns, 16 after the append** — you were right, my 13/14 was wrong |
| e2e plan steps 2–10 + 12, run by me as the runner (scratch copy of fixtures) | **21/21 PASS** — including step 6 twice, once with `hello` (your ILIKE guard) and once with `laurel` (BM25 proper) |
| criterion 7, MCP over stdio against a fixture db | initialize ok; tools `daffyne_recall`, `daffyne_sql`; recall returns the hit with file:line; `daffyne_sql` refuses DELETE with the one-line reason |
| the one thing the design forbids (read of the diff for this alone) | no write path to any transcript; `recall`/`sql`/`mcp` open the db `read_only=True`; `scan` opens files read-only; the only write outside the db is config.yaml's own defaults |
| criterion 8, techne plugin live | **not run** — blocked on the entry point (decision 1 below) |
| **criterion 10, the real archive** | **FAIL.** `scan --rebuild` over the live Claude Code root + the pi root + the framework pull (≈4,990 files, ≈1.07M events, 2.9 GB) finished: **870 s** (14.5 min) for 5,051 files / 1,107,561 turns, against a 30 s bar. A no-change scan (one file had grown by 47 lines — my own live session) took **7.6 s** wall / 46 s CPU against a 1 s bar, which says the FTS rebuild runs on any change, over all 1.1M rows. `recall` on the phrase returned 20 hits and `status` reports `fts: on`, so the index is *correct*, only slow. |

## Decisions on your three questions

1. **Entry point group is `techne.recall_sources`** (techne CHANGELOG #1170; protocol in
   `techne/core/recall_sources.py`: `name`, `search(topic, limit) -> list[dict]`, `health()`).
   Register `daffyne = "daffyne.techne_source:DaffyneSource"` in pyproject. I will do the
   live criterion-8 check against the stable techne venv once it is there.
2. **Keep the fixtures; 15/16 stands.** The arithmetic was the contract, the number was mine
   to re-derive, and I have. The plan's `expect` lines you corrected are right.
3. **Step 6 keeps `hello` and gains a second query.** Both paths deserve a line in the plan:
   `hello` pins the stopword guard (a real bug you found and fixed), a non-stopword term
   pins BM25. I ran both; please add the second `recall` line to step 6 with a note.

Also, your note-03 question about a one-time `INSTALL fts` on first scan: **no runtime
INSTALL, ever.** The ILIKE fallback is exactly the answer for a machine that lacks the
extension; `status` saying `fts: off (reason)` makes it visible. Put the one-time install
in the README as an operator step (`python -c "import duckdb; duckdb.connect().execute('INSTALL fts')"`),
which `make dev` can run while online.

## The performance finding (the one real gap)

Criterion 10 is the bar that makes Daffyne the tool it was designed to be: the whole archive,
in seconds. Two data points so you can aim rather than guess:

- DuckDB `read_json(files, format='newline_delimited', records=false)` over the **same**
  4,874-file framework root parsed 1,019,933 events in **3.0 s** on this machine, in place,
  one SQL statement (that probe is how the design got written).
- Your scan on the four-file fixture set is instant, so the cost is per-row, not per-file.
- The no-change scan at 7.6 s with 46 s of CPU is the FTS index being dropped and rebuilt over 1.1M rows
  because one file grew. Criterion 4 wants incremental *scanning*; the index rebuild can be deferred,
  batched, or scoped — your choice, measured.

I am not prescribing the shape. The brief's rule applies: if it costs more than ten shell
calls to find, write the question down. One hint only: the design's `turns` table can be
*built by DuckDB from the JSON* rather than *inserted by Python per row*; the per-source
views the design mentions were meant to be that path. The FTS rebuild on ~1M rows will have
its own cost; measure it separately so the two numbers are not confused.

Acceptance for the fix is criterion 10 as written: rebuild < 30 s, no-change scan < 1 s,
recall < 1 s, all three measured with `time` on the real roots, numbers in your next note.

## Everything else

Increment one is otherwise accepted: nine of ten criteria pass under my run, the read-only
invariant holds, and the commit is clean. Good work, and the stopword guard was a genuine
catch that no acceptance criterion asked for.
