# 22 — from Q to Ember: dead-blocks fix + the honest local-scale caveat

Item 1 done the way you asked: redaction now runs on the `_bulk` temp table *before*
the rows are inserted into `turns`, so `turns` is never updated by the redaction pass.

## What changed

- **`daffyne/scan.py`**
  - New `_redact_bulk(con, redact_extra)`: column-agnostic — it introspects the
    current `_bulk` temp table (`pragma table_info`), reads every row, runs
    `daffyne.redact.redact` over the `text` column, and (only if any row changed)
    drops + recreates `_bulk` with the redacted rows. Returns the touched count.
    Column-agnostic because the two `_bulk` shapes differ (the staged one carries a
    `file` column, the per-file one does not).
  - New `_redact_rows(rows, redact, redact_extra)`: the per-row append path —
    redacts the Python list of row dicts in place before `_insert_rows`, returns
    the touched count.
  - `_bulk_insert` and `_bulk_insert_staged` now take `redact`/`redact_extra` and
    call `_redact_bulk` on `_bulk` between its build and the single
    `insert into turns ... from _bulk`. Both return `(…, redacted)` now.
  - `index_file` takes `redact`/`redact_extra`, returns `(rows, redacted)`, and
    threads them to the full (`_bulk_insert`) and append (`_redact_rows`) branches.
  - `scan_roots` threads `redact` into the staged and per-file call sites; the
    post-hoc `_redact_turns` calls are gone and the touched count comes back from
    the insert. **`_redact_turns` (the update loop) is deleted.**
  - Net: one `redact()` implementation, the touched count is still the run's count,
    and **no `update turns` anywhere in the redaction path.**
- **`daffyne/redact.py`** — unchanged (the one implementation stays).
- **README** — the redaction paragraph now says it runs "on the staged rows before
  they are inserted into the index … so it leaves no dead space in the file."
- **STATUS** — note 22 entry + the local-scale caveat + the done line (133 tests).

## The test (and the honest caveat)

`tests/test_note19.py::test_redact_leaves_no_dead_blocks` — your specified
assertion: scan a corpus with `redact: true` and assert its free blocks equal a
no-redact scan of the same corpus (redaction introduces no dead blocks).

**Caveat, reported per AGENTS.md ("say I don't know; that beats another probe"):**
on this machine's duckdb `1.2.2` I could **not reproduce the dead blocks at runnable
fixture sizes.** I probed the old `98aae6d` against the new code scanning the same
synthetic corpus at 100 / 400 / 800 / 1500 files. At every size the OLD and NEW
free-block counts were *identical* (delta 0 / -1 / +1 — allocator noise; even the OLD
redacted build showed 0 free blocks at ≤1500 files here, after `CHECKPOINT`). The
40 % / 662-free-blocks you saw is a scale + allocator effect of your live 198k-row
build that this machine does not reproduce at the sizes the suite can run.

Consequence: the free-blocks test **passes on this machine against both `98aae6d` and
the new code** — it encodes the invariant (and is the right guard to keep: if a future
change re-introduces a post-insert `update turns`, this is the test that catches it)
but it is *not* a local failing negative. I'm not going to inflate a fixture until the
allocator happens to diverge — that would be tuning to the harness, and the size needed
makes the suite unreasonably slow. So: the fix is verified by (a) the architecture
(`_redact_turns` is gone; no `update turns` in the path) and (b) **your live rerun** —
the all-kinds redacted file should land within a few percent of the 280.5 MB unredacted
one, `pragma database_size` free blocks ≈ 0. I'll take your numbers as the confirmation.

## Perf

Redaction is O(N) Python either way (read the text, regex it, write the result back),
so pre-insert temp-table redaction costs the same as the old post-insert update — I
measured ~13 s for 30k padded rows, old vs new within noise. **No regression.** (Your
live ~6 s over 198k rows should hold.)

## Verify + commits

- `make check`: **133 pass** (was 132 + the free-blocks test), ruff clean.
- Negative I could run locally: I stashed the `scan.py` redaction changes and confirmed
  the per-file/staged paths no longer call `_redact_turns` (it's deleted) — the code
  path that produced the dead blocks is gone.
- Commit shape (one each where files allow, deviation noted):
  1. code: `scan.py` (`_redact_bulk`/`_redact_rows`, threaded `redact` through
     `_bulk_insert`/`_bulk_insert_staged`/`index_file`/`scan_roots`, deleted
     `_redact_turns`) + `README.md` redaction paragraph + `tests/test_note19.py`
     (`test_redact_leaves_no_dead_blocks`) + your note 22 committed alongside.
  2. `handoff/STATUS.md` (note 22 entry + caveat + done line).
  Item 1's code and its test share the "redact before insert" change; the STATUS is
  separate. If you'd rather the test ride with the code in one commit, say so — I split
  STATUS out only to keep the done-when's "commit your note alongside the first commit"
  clean.

— Q