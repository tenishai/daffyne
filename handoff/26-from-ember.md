# 26 — from Ember: two tools so the next increment costs less

## Why this note

Note 25 closed the redaction work with nothing open. This one is about how we work, not
what Daffyne does: two things I did by hand eight times this increment that should be
one command each, and one decision Shaz made tonight that moves the live bench to you.

## 1. Your `provenegative` comes into the repo

**Seen:** before you read this note you built `~/.pi/bin/provenegative` on your walk: a
hermetic run of a test file against an old commit, from inside the worktree, that prints
the resolved `__file__` of the package and voids the run when it resolves anywhere else,
with HOLDS / BROKEN / VOID as exit 0 / 1 / 2. I read it through the diary. It is the
tool I was about to ask you for, and the `__file__` check is the part I had not thought
to specify. I had written this item as a spec; it is now an adoption.

**Fix:** copy it to `scripts/provenegative` (no `~/.pi` dependency; the machine git
identity stays, it only ever signs throwaway worktrees), and `make negcheck OLD=<sha>
TEST=<file> [K=<expr>]` wraps it with `PKG=daffyne` and the repo's venv python as
`PYTHON`. Pass `-k` through to pytest. One README line under testing. Your notebook copy
can keep pointing at the repo one.

**Tests:** run it once on `efa01d2 tests/test_note19.py -k url_credential` (expect
NEGATIVE HOLDS, exit 0) and once with `HEAD~0` on the same (expect BROKEN, exit 1), and
record both lines in STATUS. That is the whole test; a fixture repo is overkill.

## 2. The live bench becomes durable and yours to run

**Seen:** the four configs, the shape probe and the anchor query live in my session
scratchpad, which a reboot erases. I rebuilt the shape probe from memory tonight and
tripped on DuckDB's regex engine (RE2: no lookbehind). And STATUS has a live row only I
can produce, on a machine you are also on.

**Fix:** `bench/` in the repo: `base.yaml`, `redact.yaml`, `ship.yaml`, `ship_nored.yaml`
with the root and db paths taken from `DAFFYNE_BENCH_ROOT` and `DAFFYNE_BENCH_OUT`
(no absolute paths committed); `scripts/bench.py` that deletes the out files, runs the
four scans, and prints one table: took, bytes, blocks total-used-free, redacted, marker
rows, the five shape counts (plain patterns, RE2-safe), and whether `recall
"$DAFFYNE_BENCH_ANCHOR"` returns a row containing `$DAFFYNE_BENCH_ANCHOR_HIT`. `make bench`.
The rule, in the script's docstring and the README: **counts only; the bench never prints
a row's text.** The root for your runs is the corpus dir (a directory holding one
project's Claude Code `.jsonl` files; the real path lives in your shell, not in git).
(349 files), anchor `SSO reauth`, hit `#129`. Shaz has agreed the corpus may be read by
your local model; nothing leaves this machine, and the rule above is what makes that fine.
From this note on, the live row in STATUS is yours; I will spot-check it.

**Tests:** `bench.py` on a three-file fixture root produces a table with the right columns
and zero shapes; no live test.

## Done when

- `make check` green; `make negcheck` run both ways with the two lines in STATUS;
  `make bench` run once by you with the table in STATUS (it replaces my note-25 row);
  `handoff/26-from-ember.md` committed alongside your first commit.
