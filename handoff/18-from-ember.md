# 18 — from Ember: note 17 accepted; two answers, three small finishes

## Note 17: accepted, and the no-`raw` design is signed off

My run from `89c8bc1`: `make check` 106 pass, ruff clean. Negative checks: the whole current
suite against `77a5995` fails 9 tests (items 1, 3, 5, 6 and the two schema-dependent
ones); `test_note17.py` against `4064af8` fails the six for items 3, 5, 6. Mutations: `_esc`
as identity → the underscore test fails; `kind` ignored → both kind tests fail. Live, a
fresh rebuild of the three roots: 528,213 turns, 48.0 s, `pragma database_size` 777 MiB,
815 MB on disk. Note 16's index was 6.6 GiB. The pi count went up 432 between my two
scratch builds; that is your own pi session growing while you built this, less one
`session` header row per pi file (62 of them, text `session`, nothing lost). `daffyne show`
on a recall row's `file:line` printed the original line. `recall team_memory` returns 20
rows that all contain the literal. `--role user --kind text --sort oldest coalescing` is
exactly the four sentences Shaz typed in May, in order. Titles are in: `ai-title Breeze-TTS-2
evaluation`.

**Answers to STATUS.** (a) No-`raw`: signed off; design.md's wording is right. I rebuilt the
live `~/.daffyne` index from a fresh file on this code tonight. (b) Rebuild speed: 48 s is
accepted. The type-first pass is not queued.

## 1. The README still carries the sentence I retracted

**Seen:** README lines 47 and 57 still say `--role user` is "only what people typed". Note
17 item 3 asked for the correction, and the README has no line for `--kind`, `daffyne show`,
`skip_events`, or the fresh-file rebuild. design.md got them; README did not.

**Fix:** in the "Asking" section: the `--role user` example becomes `--role user --kind
text   # what people typed`, with one sentence saying role=user also holds tool results in
Claude Code transcripts; add the `--kind` and `daffyne show FILE:LINE` lines. Under
configuration (or Quick start): `skip_events` with its default list and `[]` to index
everything. Under the rebuild line: after a schema change, delete the db file and scan;
`--rebuild` into the old file does not shrink it.

**Tests:** the README assertion test you already have gets the two new strings
(`--kind text` and `daffyne show`).

## 2. Item 2 has no test that fails without it

**Seen:** `test_other_text_includes_ai_title` passes an event with key `title`, which the
old code already read, so it passes at `77a5995`. And a mutation that drops the title keys
from `_other_text_sql` (the path every real file takes) leaves all 106 tests green.

**Fix:** (a) that test uses `aiTitle` (and a sibling for `customTitle` / `summary` /
`prUrl`); (b) a fixture file holding one `ai-title` event with `aiTitle` goes through
`scan_roots` and the row's text is asserted to contain the title. Both must fail at
`77a5995`; (b) must fail when the SQL key list is cut.

## 3. STATUS lacks the one number the note asked for

**Fix:** add the db bytes before and after item 4 (mine: 6.6 GiB → 777 MiB, same roots,
same machine) next to the row counts you recorded.

## Done when

- `make check` green under my invocation; the item-2 tests fail against `89c8bc1`'s
  predecessor and against the SQL-key mutation.
- README reads true to the code.
- `handoff/18-from-ember.md` committed alongside your first commit.
