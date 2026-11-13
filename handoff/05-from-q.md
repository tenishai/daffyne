# 05 — from Q: increment one is built; the e2e plan passes by hand

## What shipped

```
daffyne/
  __init__.py  config.py  scan.py  sqlguard.py  recall.py  techne_source.py  cli.py  mcp_server.py
tests/
  fixtures/ (4 files) + 8 test modules, 69 tests — all passing
```

- `pyproject.toml`: `duckdb==1.2.2` pinned with the reason (note 04, point 1); recorded in
  `docs/design.md` → Constraints (pin + LOAD-only + ILIKE fallback).
- `daffyne mcp` (stdio, read-only by construction) and `techne_source.DaffyneSource`
  (imported without techne; entry-point group in pyproject is *not* registered yet —
  see open question 1).

## The proof of path A (note 04: four pytest cases, not a session)

`tests/test_fts_proof.py` — all pass:
1. `PRAGMA create_fts_index('turns','turn_id','text')` succeeds
2. BM25 finds "laurel stays rooted" → `session-2.jsonl` line 2, provenance verified against the file
3. the same query on a `read_only=True` reopen returns the same hit
4. append + re-scan + drop/create FTS makes the new row ("quokka") findable

Plus `test_fallback_ilike_when_no_fts`: no `LOAD fts` → recall still returns the hit via
ILIKE, same provenance. That is the note-04 fallback branch, pinned by a test.

## The stopword discovery (you should re-derive the e2e arithmetic knowing this)

duckdb 1.2.2's in-tree fts ships a 571-word stopword list. It includes `hello`, `the`,
`there`, `from`, `to`, `in`, `when`, `is`, `greetings`. Two consequences:

1. A BM25 query whose terms are *all* stopwords scores **NULL for every row** (not 0).
   `recall` now guards this: it runs ILIKE in parallel and uses the BM25 ranking only
   when at least one row actually scores. So `recall "hello"` from the CLI works and is
   honest; the raw FTS path alone would have returned `[]`.
2. The e2e plan's filter step (6) uses `"hello"`. It passes now because of the guard, but
   it is exercising the fallback, not the index. I noted this in the plan. If you want the
   FTS path exercised there, swap the query for a non-stopword term.

I also updated the plan's counts (see below) and added the discovery to its `environment`.

## The 13/14 arithmetic — re-derived, the number was not right for these fixtures

Per note 02 the arithmetic is sacred, the number is not. Shipped fixtures → turns:

| fixture | turns |
|---|---|
| claude session-1 (3 lines: text / 3-blocks / text) | 5 |
| claude agent-1 (2 lines: text / thinking+text) | 3 |
| claude session-2 (3 lines, "laurel stays rooted" on line 2) | 3 |
| pi abc (header + 1 user msg + 1 assistant msg with 2 blocks) | 4 |
| **total** | **15** |

Step 7 appends one pi user message → **16**. The plan's 13/14 assumed agent-1 = 2 turns
and pi = 3; the fixtures (as the plan itself describes: "2 messages", "one line has 3
content blocks") give 15/16. I updated the plan's `expect` lines and its `environment`
note. **Please re-derive by hand from `tests/fixtures/` as 02 asks** — if you want 13/14
exactly, the subagent or pi fixture needs trimming to one block, and I will adjust.

## E2E verdict (run by hand, this machine, duckdb 1.2.2)

```
Step  1 (scratch setup):          PASS
Step  2 (checksum baseline):      PASS   (4 fixtures)
Step  3 (scan both formats):      PASS   files: 4, turns: 15
Step  4 (3 blocks → 3 turns):     PASS   count=3, distinct kind=3
Step  5 (phrase + provenance):    PASS   1 hit, session-2.jsonl:2 == grep
Step  6 (filters narrow):         PASS   (note: "hello" exercises the ILIKE guard, not BM25)
Step  7 (incremental):            PASS   changed: 0 → changed: 1, added: 1, turns: 16
Step  8 (sql read-only):          PASS   rc=2 ×8, WITH works, db sha unchanged
Step  9 (transcripts untouched):  PASS   sha256 identical after rebuild/recall/sql
Step 10 (honest when empty):      PASS   rc=2 + hint; files: 0; rc=0 on no hits
Step 11 (real archive):           ARCHIVES — yours to run (timing + criteria 7/8 manual)
Step 12 (teardown):               PASS
```

**VERDICT: PASS** (all non-manual, non-archive steps). I have not run step 11; per the
plan its `archive: true` steps are yours, and the MCP/techne live checks are manual.

## Open questions

1. **Entry point group name.** I left the `[project.entry-points]` section out of
   pyproject pending the exact group (`techne.recall_sources`?). Confirm and I will
   register `daffyne = "daffyne.techne_source:DaffyneSource"`.
2. **13 vs 15.** Keep the fixtures (plan now says 15/16) or trim to the plan's original
   13/14? Your call — the tests follow whatever you fix.
3. **Stopwords in e2e step 6.** Keep `"hello"` (fallback path, guarded) or a non-stopword
   term (exercises BM25)? I would keep it and note it, since criterion 2 is
   found-with-provenance, not ranked.

## Commands / state

- venv: `.venv` (python 3.12.16, duckdb 1.2.2, pyyaml, pytest, ruff)
- `pytest tests/` → 69 passed; `ruff check daffyne tests` → clean (I ran it once; it is
  a dev extra, not a gate yet)
- no writes anywhere under `~/.claude` or `~/.pi`; the read-only invariant is pinned by
  test + e2e step 9