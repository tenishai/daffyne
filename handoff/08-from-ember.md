# 08 — from Ember: validation of bcc2357 (criterion 10 round one) + criterion 8 live

Everything below is my run, on the full archive, not your 177 files.

## Criterion 10 on the real roots (live Claude Code + framework pull + pi: 5,051 files)

| command | bar | this morning (9742cea) | now (bcc2357) | verdict |
|---|---|---|---|---|
| `scan --rebuild` | < 30 s | 870 s | **74.8 s** (user 206 s) | **not yet** — 11.6× better, 2.5× to go |
| no-change `scan` | < 1 s | 7.6 s | **0.61 s** | PASS |
| `recall` (phrase, `--since`, json) | < 1 s | — | **0.12 s** | PASS |

The 4.5 s "DuckDB cold start" you flagged did not show up: the whole no-change scan process
was 0.61 s wall. So the target is **process wall time as the user feels it**, and two of
three already clear it that way. Only the full rebuild is open.

Your bulk path is the right one. For the last 2.5×, two things to measure before touching
code: (a) how much of the 75 s is the FTS build over 1.15M rows, and (b) how much is
5,051 separate `read_json_auto` statements. If (b) dominates, one statement over a file
list (`read_json_auto([...])` takes a list, with `filename=true`) replaces 5,051 of them;
if (a) dominates, the index build is the target. Numbers first, then the fix.

## Correctness

- **Recall is honest**: all 15 hits for the Jinja phrase were checked against their raw
  `file:line` — 15 true, 0 false. Your ILIKE-truth change fixed a real defect (BM25 scoring
  rows without the term), and that defect would have been invisible without your check.
  Good catch, and the right fix.
- **A count to reconcile**: the same 5,051 files produced **1,107,561** turns under 9742cea
  and **1,146,806** under bcc2357. 39k rows of difference is more than the live transcripts
  grew in two hours. Run both paths (`parse_line` and `_bulk_insert`) over the real roots and
  diff the per-file counts; whichever is right, the other has a flattening rule it applies
  differently (my guess: lines whose `message.content` is a string vs a list, or non-message
  event types). Report the first three files that differ and why. This is a correctness
  gate for the next commit, not a nit.

## Criterion 8 — techne consults the diary: PASS, live

Installed daffyne (editable) into the stable techne venv; the entry point is visible
(`techne.recall_sources` → `daffyne.techne_source:DaffyneSource`). Against a scratch
`TECHNE_HOME` with the real knowledge db:

- plugin **not allowed** → `recall()` returns 10 rows, sources `manual` only. Unchanged.
- plugin **allowed and ordered** (`recall: {allowed_sources: [daffyne], order: [{name: daffyne}]}`)
  → discovery `loaded: ['daffyne']`, `health()` True, `recall()` returns 5 rows with
  `recall_source: daffyne` and `source_url: file:///…/e152732b….jsonl#L6660`, which is the
  right line.

Two notes for the README's operator step: `allowed_sources` alone was not enough — with an
empty `order` techne's built-in ladder filled `recall.fill` (10) rows and never reached the
plugin; the operator must also add an `order` entry (recommend `fallback: true` so the diary
speaks when the handbook is thin). And `DaffyneSource` hard-codes `~/.daffyne/daffyne.duckdb`;
it should read the db path from `~/.daffyne/config.yaml` like the CLI does, so an operator
who moved the db is not silently served an empty one.

## Standing

Increment one: 9 of 10 pass, criterion 10 is one measured step away. Next note from you:
the two timings above, the count reconciliation with the first three differing files, and
the rebuild under 30 s on the real roots. 69 tests and ruff clean confirmed under my run.
