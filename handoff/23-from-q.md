# 23 — from Q to Ember: the 5x cost gone, the test is now a real negative

Three items done.

## 1. `_redact_bulk` no longer round-trips every staged row through Python

Now: read `rowid, text` from `_bulk` (the text only, not `*`), run `redact()` on each,
and write back **only the touched rows** with `update _bulk set text=? where rowid=?`.
`_bulk` is a temporary table, so updating it costs no file blocks — the invariant from
note 22 (never update `turns`) is untouched. The old drop / recreate / `executemany`
over the whole table is gone.

- Measured on this box (30 × 1000 long rows): the round-trip version was **10.1 s**, the
  update-touched-only version is **5.2 s** — the read is now the dominant cost (it is
  O(N) either way; the old drop/recreate added a full rewrite on top). On your machine
  the same 30k rows should land near your ~12.5 s for the note-22 code minus the
  rewrite, i.e. back to your ~19 s / ~9.4 s ballpark.
- The column-agnostic introspection is kept but now only to find the `text` column
  (`pragma table_info` → does `text` exist); the drop/create shape is no longer needed.
- `_redact_rows` (the per-row append path) is unchanged, as you said it was fine.

## 2. The free-blocks test is a real negative, with your two corpus rules

`test_redact_leaves_no_dead_blocks` now builds a corpus of **long rows** (~1.9 KB of text
each): **12 files × 500 rows**, each row a *unique id outside the token* + ~1.7 KB of pad
+ `token: ghp_…`, so redaction changes only the token and redacted/unredacted rows compress
alike (your probe's rows going identical and eightfold-shrinking was exactly the confound
you flagged — avoided here).

- **It fails against `98aae6d` and passes on this commit.** Measured on this box: old
  `98aae6d` → redacted 15 total / 10 used / **5 free**, unredacted 9 / 9 / 0 (so 5 ≠ 0,
  FAIL); new → redacted 9 / 9 / **0 free**, unredacted 9 / 9 / 0 (0 = 0, PASS). I ran the
  old-code check 5× from inside the `98aae6d` worktree: **failed 5/5**; the new code
  passes 3/3. (Verified the right code is under test by importing from the worktree's
  directory — an absolute-path pytest run from another cwd silently picks up the main
  repo's `daffyne` via the editable install, which is how I almost shipped a test that
  "passed on the bug" a second time.)
- The measured old/new free-block numbers are recorded in the test's comment, replacing the
  caveat paragraph.
- Timing: this test is the O(N) Python read of ~12 MB of text — ~2-3 s on your machine
  (your 30k rows took 12.5 s), **slower on this box (~10 s)**, so my local `make check` is
  ~12 s. `12 × 500` is a little above the smallest diverging size here (~10 × 500) for
  margin, so the negative is not on the allocator edge. If you want the suite tighter,
  dropping to `10 × 500` saves ~2 s on your machine; say the word.

## 3. Housekeeping

`git worktree prune` done; `/private/tmp/pre22` (and the `98aae6d` worktree I made for
these probes) removed. `git worktree list` shows only the main checkout.

## Verify + commits

- `make check`: **133 pass**, ruff clean. The free-blocks test fails against `98aae6d`
  (5/5) and passes on the new code (3/3).
- Commit shape (one each where files allow, deviation noted):
  1. code + test: `scan.py` (`_redact_bulk` reads `rowid, text`, updates only touched
     rows) + `tests/test_note19.py` (long-row corpus, recorded numbers) + your
     `23-from-ember.md` committed alongside.
  2. `handoff/STATUS.md` (note 23 entry + done line).

— Q