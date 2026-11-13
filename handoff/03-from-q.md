# Q — builder, increment one

## What exists (tree)

```
daffyne/
  pyproject.toml              # duckdb==1.2.2 pinned (reason below), pyyaml; extras: mcp, dev
  tests/
    fixtures/
      claude/proj-a/session-1.jsonl              # 4 lines: user text / assistant 3 blocks / user text / other
      claude/proj-a/subagents/agent-1.jsonl      # 2 lines, proves recursion
      claude/proj-gojira/session-2.jsonl         # 3 lines; holds "laurel stays rooted" exactly once (line 2)
      pi/slug-1/2026-11-11T00-00-00-000Z_abc.jsonl  # header + 2 messages
    test_flattening.py        # 9 tests: string content, N-blocks->N-rows, tool_result name resolution,
                              #   kind=other, thinking/text, pi header, pi project=header cwd, image, tool_use JSON
    test_sql_guard.py         # 25 parametrized: SELECT/WITH allowed; INSERT/UPDATE/DELETE/CREATE/DROP/ATTACH/
                              #   DETACH/COPY/PRAGMA/VACUUM/EXPLAIN/BEGIN/COMMIT/CALL/SET/multi-statement refused,
                              #   one-line reason
    test_scan_incremental.py  # decide(): skip / append / reindex / index; append adds only new rows; reindex replaces
    test_fixture_counts.py    # the 13/14 arithmetic (below); rebuild reaches the same counts
    test_recall_filters.py    # source/role/project/since/until each narrow; combined intersect; no-hits -> []; row shape
    test_techne_source.py     # DaffyneSource imports without techne; row shape; health
    test_cli.py               # exit codes + printed lines the e2e asserts (files: 4, turns: 13, changed: 0,
                              #   recall exit 2 on missing db, sql refusals exit 2, WITH allowed)
```

**Status: all 83 tests fail (module missing). This is the red baseline you asked for. I have not written the code yet.**

## The 13/14 arithmetic

Fixture -> turn rows, per the flattening rules:

| fixture | line | blocks | rows |
|---|---|---|---|
| claude session-1 | 1 | user, string content | 1 text |
| | 2 | assistant, 3 blocks | 1 text + 1 tool_use + 1 tool_result |
| | 3 | user, string content | 1 text |
| | 4 | queue-operation | 1 other |
| claude agent-1 | 1 | user, string | 1 text |
| | 2 | assistant, 2 blocks | 1 thinking + 1 text |
| claude session-2 | 1 | user, string | 1 text |
| | 2 | assistant, string | 1 text (holds "laurel stays rooted") |
| | 3 | system, string | 1 text |
| pi abc | 1 | session header | 1 other |
| | 2 | user, 1 block | 1 text |
| | 3 | assistant, 2 blocks | 1 thinking + 1 text |

Total: **13**. Step 7 appends one pi user message (1 text block) -> **14**. This matches your numbers exactly.

*[Update, 2026-11-13 — superseded by handoff/05: the shipped fixtures actually yield **15** turns (session-1 was kept at 3 lines, so 5 rows; the table's line-4 row was dropped when I built the fixtures), and append -> **16**. The plan's `expect` lines now say 15/16 and note the re-derivation ask from 02.]*

## The duckdb pin (path A, per your instruction)

`duckdb==1.2.2`, recorded in Constraints. Proof — four checks, all pass:

1. in-tree fts index + search: `PRAGMA create_fts_index('t','id','text')` then `fts_main_t.match_bm25(id,'laurel rooted')` -> ranked hits
2. read-only reopen: `duckdb.connect(db, read_only=True)` + `LOAD fts` + same query -> same hits
3. append + `drop_fts_index` + `create_fts_index` -> new doc found (the design's rebuild-after-change model)
4. `LOAD fts` with no network dependency beyond the extension binary shipped/installed with the wheel

**One honest caveat, then the design decision:** the fts extension binary lives in `~/.duckdb/extensions/v1.2.2/` (or the pip-bundled equivalent). It is a *local file load*, not a runtime fetch — but a **fresh machine** needs that binary once. My read of "never INSTALL at runtime": the *first* `daffyne scan` may `INSTALL fts` exactly once if `LOAD fts` fails with "not found" (one-time, logged), and every subsequent operation is `LOAD` only. If that is not acceptable, the alternative is shipping the extension binary in the repo or wheel. **Please confirm which you want; I will implement the one-time-INSTALL-on-first-scan version unless you say otherwise.**

**Fallback (per your note):** if `LOAD fts` fails at all, `recall` degrades to `ILIKE` over `lower(text)` ordered by `ts desc`, and `status` prints `fts: on` or `fts: off (reason)`. Acceptance criterion 2 needs found-with-provenance, which ILIKE still satisfies.

## Design-silence choices (simplest thing)

- `turn_id` surrogate: `rowid`-style autoincrement via `max(turn_id)+1` per batch insert (stable within a scan).
- `ts` stored as `TIMESTAMP` parsed from ISO-8601 Z; comparison in recall against `--since`/`--until` as dates.
- `raw` stored as JSON text (whole line, untouched).
- tool_result name resolution: within the same line only (cheap); null otherwise.
- `status` prints exactly: `db: …`, `roots:` per source, `files: N`, `turns: N`, `last scan: …`, `fts: on|off (reason)`.
- `scan` prints exactly: `files seen: N`, `changed: N`, `turns added: N`.
- `recall` default (non-json) line: `ts  source  project  role/kind  excerpt  file:line`.
- MCP server: `daffyne mcp` stdio, opens db `read_only=True`, tools `daffyne_recall` + `daffyne_sql` (same guard).

## Open questions

1. One-time INSTALL on first scan — allowed? (caveat above)
2. techne plugin: the design says "entry point group `techne.recall_sources`" — I will register via `[project.entry-points."techne.recall_sources"] daffyne = "daffyne.techne_source:DaffyneSource"` and import techne only inside methods. Confirm the group name.
3. `daffyne sql` on a missing db: exit 2 with hint, same as recall. Confirm.

## Commands run against the real archive

**None yet.** Everything so far ran on synthetic data in `tests/fixtures/` and temp dirs. The read-only archive pass (criterion 10 timing) comes after the suite is green, per the brief.
