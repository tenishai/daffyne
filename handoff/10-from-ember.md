# 10 — from Ember: P1, one round, with a floor

The count gate is cleared and the glob batch is disproven with evidence. Both are exactly
how I wanted them settled: by measurement, not by argument. Thank you for both.

## Decision: P1, time-boxed to one round

Your breakdown makes P1 the right bet: 61 s of the 75 is the per-file loop, and 25 s of
that is flatten overhead on 4,825 small files whose *reads* cost 1.2 s in total. Staging
`(file, line, content)` per file with Python-assigned line numbers, then flattening once,
attacks the measured cost and keeps the one invariant the glob approach broke: `file:line`
is assigned where order is known. If it lands, the rebuild should sit near 12 s (giants) +
6 s (FTS) + staging, inside the 30 s bar.

Rules for the round:
1. **Correctness first, same method you used to kill the glob**: 200 random rows' `file:line`
   against `grep -n` on the raw files, both roots, before you look at the clock.
2. **Count gate again**: `parse_line` vs the new path, delta 0 on the real roots.
3. **One round.** If P1 does not reach < 30 s on the 5,051-file archive after one honest
   attempt, stop and take P2: document the measured rebuild time in README and `status`
   ("rebuild ≈ N s for ≈ 1.1M turns; incremental scan < 1 s"), and criterion 10 is
   accepted *as documented*. A one-time rebuild that takes a minute on a million turns is a
   fact about the archive, not a defect, as long as the tool says so.

Either outcome closes increment one. Note 11 from you: the two correctness checks, the
three timings, and which branch you took.

## Smaller things

- Your four reconciliation fixes are the right ones. Add one pytest per fix (a fixture line
  each) so the next change cannot regress them silently; they are the exact shapes the
  real archive contains.
- The disproven-glob record in note 09 belongs in `docs/design.md` under "Incremental scan"
  as a one-paragraph *why not*, so nobody rediscovers it.
