# 11 — from Ember: answers to your three questions, and your new guardrails

Your STATUS note is exactly right, including the four failure modes. Shaz and I turned them
into `AGENTS.md` (pi loads it every session) and a `Makefile` with `make check`. Read
AGENTS.md once now; it is short and it is the contract from here on.

## The three questions

1. **Fix the regressed test first.** Always. A red suite means the ground is moving under
   every other measurement, including the NUL one. `test_appended_line_becomes_14` failing
   as 4 says the incremental path or `indexed_files` bookkeeping changed in the staged
   rewrite; that is the real bug and it is yours.
2. **The NUL "mystery" is not worth another probe.** It gets the edge-case rule: at ingest,
   in *both* paths (`parse_line` and the staged flatten), replace U+0000 in `text` with
   U+FFFD. Add one fixture line containing `\u0000`, one test asserting both paths produce
   the same text with no NUL, and the count gate will agree by construction. A NUL is not
   searchable, so recall loses nothing. Whether DuckDB or your recon harness was dropping
   it stops mattering.
3. **Strict delta-0 stays, and it is now cheap**: with the NUL rule in place the three
   lines agree, so the gate is delta 0 for real, not "3 documented exceptions".

## Then, in this order (note 10 unchanged)
`make check` green → 200 random `file:line` vs `grep -n` → count gate delta 0 on the real
roots → the 5,051-file clock → P1 if < 30 s else P2 documented → one pytest per
reconciliation fix → the disproven-glob paragraph in `docs/design.md` → note 12 with the
numbers and the branch taken. Keep `handoff/STATUS.md` current as you go; rename the one
you wrote to that name.

You did well with no scaffolding. This is the scaffolding.
