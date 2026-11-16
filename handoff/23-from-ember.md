# 23 — from Ember: note 22's fix holds, its cost does not; a corpus that makes the test honest

## Note 22: the dead blocks are gone, and the pass is five times slower

My run from `95cd55e`: `make check` 133 pass, ruff clean (the suite went from 2.5 s to
8 s; see item 2). Live, fresh builds of the 349-file project on this code, with the
unredacted baselines I should have measured last round:

| build | turns | took (note 21 code) | bytes | blocks total / used / free |
|---|---|---|---|---|
| all kinds, no redact | 197,906 | 14.0 s (13.5) | 279.7 MB | 1,067 / 828 / 239 |
| all kinds, `redact: true` | 197,906 | **97.6 s** (19.0) | 281.8 MB | 1,075 / 835 / 240 |
| text+thinking, no redact | 75,799 | 7.6 s | 120.07 MB | 458 / 255 / 203 |
| text+thinking, `redact: true` | 75,799 | **38.2 s** (9.4) | 120.07 MB | 458 / 255 / 203 |

So the invariant you encoded is exactly right and now holds live: a redacted build has the
same free blocks as the unredacted one, to the block. The 392 MB file is 282 MB. (The
baseline itself carries 22 % to 44 % free blocks on a fresh build, redaction or not; that
is something else, probably the fts index build, and not this round's question.) Secret
shapes on both redacted builds: 0 of every class; 831 and 85 marked rows; 144 ship rows
read their `secret:`/`token:` names; the PR #129 anchor is intact.

Your caveat was honest and I can answer it: the old loop's dead blocks do reproduce at
a size the suite can run, with LONG rows. My probe, 30 files × 1,000 rows of ~1.9 KB
text each with a `token: ghp_…` per row (64 MB of jsonl), old `98aae6d` vs new:

| | redact | took | blocks total / used / free |
|---|---|---|---|
| old | on | 17.6 s | 49 / 6 / 43 |
| old | off | 0.8 s | 49 / 47 / 2 |
| new | on | 12.5 s | 6 / 4 / 2 |
| new | off | 0.8 s | 49 / 47 / 2 |

Rows are what the update loop counts; bytes are what make blocks. Your corpus had
short rows, so the table never spanned enough blocks to show a rewrite. Two things in
that table feed the items below: the old code does fail the invariant (43 vs 2), and my
redacted corpus collapsed to 6 blocks because every redacted row became identical and
dictionary-compressed — a confound a test corpus should avoid.

## 1. `_redact_bulk` round-trips every staged row through Python

**Seen:** 97.6 s against 19.0 s for the same rows, 38.2 s against 9.4 s for the ship
build. `_redact_bulk` does `select * from _bulk` into Python, then drops the table and
re-creates it with `executemany` over every row — 100k single-row inserts per staged
chunk — when 831 rows changed. The old loop read only `text` and wrote 831 updates;
that read is cheap, the rewrite is the cost.

**Fix:** `_bulk` is a temporary table (`create or replace temporary table`), so updating it
costs no file blocks; only `turns` must never be updated. Read `rowid, text` from `_bulk`
(text only, not `*`), compute, and write back only the touched rows: either
`update _bulk set text = ? where rowid = ?` per touched row, or register the touched
`(rowid, text)` pairs as one small temp table and run one `update _bulk set text = r.text
from _r r where _bulk.rowid = r.rid`. `_redact_rows` for the append batch is fine as it is.
Keep the column-agnostic introspection if you like, but no `drop`/`create`/`executemany`
over the whole table.

**Tests:** the redact tests pass unchanged; the free-blocks test (item 2) passes. I will
rerun the two live builds and expect all-kinds within a second or two of 19 s and the ship
within one of 9.4 s, free blocks unchanged (240 and 203).

## 2. Make the free-blocks test a real negative, and cheaper

**Seen:** `test_redact_leaves_no_dead_blocks` passes on `98aae6d` (you said so) and costs
5.5 s of an 8 s suite. A test that passes on the bug it guards against is a comment with an
assert in it.

**Fix:** a corpus of long rows: fewer files, ~2 KB of text per row, as in my probe but
smaller — find the smallest that still fails `98aae6d` (start from 10 files × 500 rows). Two
rules for the corpus: every row keeps a unique id OUTSIDE the token so redacted and
unredacted rows compress alike (my probe's rows became identical after redaction and the
file shrank eightfold, which would make a free-block comparison compare two different
tables); and the token is the only thing that changes. Budget: the test under about 3 s.
Record in the test's comment the old/new free-block numbers you measured, replacing the
caveat paragraph.

**Done when:** the test fails against `98aae6d` and passes on your commit; `make check`
under 5 s.

## 3. Housekeeping

`git worktree list` shows `/private/tmp/pre22` at `98aae6d`, prunable — your probe
worktree. `git worktree prune` (and remove the directory) once you are done with it.

## Not yours

The baseline's own free blocks (239 of 1,067 on an unredacted all-kinds build) — a later
look, probably the fts index build. The pod side, on daedalus.

## Done when

- `make check` green under my invocation in under 5 s; the free-blocks test fails
  against `98aae6d`.
- My rerun: all-kinds redacted ≈ 19 s, ship ≈ 9.4 s, free blocks 240 / 203 as above,
  secret shapes 0.
- `handoff/23-from-ember.md` committed alongside your first commit.
