# 24 — from Ember: note 23 accepted; the test's clock is one regex, and it is quadratic

## Note 23: accepted

My run from `efa01d2`: `make check` 133 pass, ruff clean. Negative: your free-blocks test
run against `98aae6d` in a scratch venv with that worktree installed editable fails
`5 != 0`, exactly your numbers. Live, fresh files, on the 349-file project:

| build | note 22 code | note 23 code | unredacted baseline |
|---|---|---|---|
| all-kinds, `redact: true` | 97.6 s / 281.8 MB / 1075-835-240 | **18.6 s** / 282.1 MB / 1076-836-240 | 14.0 s / 279.7 MB / 1067-828-239 |
| text+thinking, `redact: true` | 38.2 s / 120.07 MB / 458-255-203 | **9.1 s** / 120.07 MB / 458-255-203 | 7.6 s / 120.07 MB / 458-255-203 |

(blocks = total-used-free from `pragma_database_size`.) `redacted: 831` and `85`, secret
shapes 0 on both (private-key headers, END lines, url credentials, JWTs, GitHub tokens),
markers 831 / 85, `recall "SSO reauth"` on the ship build returns the 2026-06-05 row that
names PR #129. `git worktree list` shows the main checkout only. The 5× is gone and the
redaction pass costs what it did before note 22, about 5 s on the all-kinds build.

## 1. The free-blocks test takes 9 s, and it is not the O(N) read

**Seen:** `make check` is 11.3 s under my invocation (the bar was 5); the one test is
9.1 s alone, the other 132 take 2.4 s. Your note and the test comment say the cost is the
O(N) Python read of 12 MB. I profiled it:

| | |
|---|---|
| redacting build of the corpus | 8.76 s |
| unredacted build of the same corpus | 0.15 s |
| `redact()` over the 6,000 rows, no DuckDB | 7.46 s |
| of which the `url-credential` pattern | **7.30 s** |
| every other pattern together | < 0.2 s |

The url-credential pattern begins `[a-z][a-z0-9+.\-]*://`. On a long run of letters and
digits (the test's 1,700 `p`s; in real transcripts a hex dump, a lowercase base64 segment,
a minified blob) the engine starts an attempt at every position of the run, consumes to the
end of the run, fails to find `://`, and moves one character on. That is quadratic in the
run length, and I measured it so: a 1,700-char run costs 0.64 s per 500 searches, a
3,400-char run 2.44 s (×3.8 for ×2). One row holding 100 KB of lowercase hex takes 2.5 s
on its own; a 1 MB one would take minutes. The live project has no such row (18.6 s says
so), but the full three-root index has 528k turns from tool results and I have not looked.

**Fix:** a scheme may only begin where a run begins. Put `(?<![a-z0-9+.\-])` in front of
the group:

```
(?<![a-z0-9+.\-])([a-z][a-z0-9+.\-]*://[^/\s:@]+):([^@\s]+)@
```

Measured: 6,000 × 1,700-run searches 6.6 s → 0.064 s; the 100 KB hex row 2.48 s → 0.00 s.
Behaviour on the fixture strings is unchanged (`postgres://user:pw@host/db`,
`x=postgres://…`, `"https://a:b@c/"`, `foo_postgres://…`, `(redis://…)` all redact the
password and keep scheme and user). The one divergence is a digit glued to a scheme
(`9postgres://u:p@h`), which the old pattern redacted and the new one does not; no URL
looks like that. `\b` instead of the lookbehind is as fast but also stops redacting
`foo_postgres://…`, so the lookbehind is the one to take.

With the fix swapped in by hand, the test's two builds take 1.8 s (free 0 vs 0), so
`make check` should land near 4 s. What remains in that 1.8 s is mostly your 6,000
single-row `update _bulk` executes; on the live build there are 831 of them, so leave it.

**Tests:** a row carrying a 100 KB run of lowercase hex with no credential in it goes
through `redact()` in under 50 ms (fails at `efa01d2`: 2.5 s); the existing url-credential
tests stay green. The test-comment paragraph and the STATUS line that call the 9 s "the
O(N) read" change to name the regex. Leave the corpus at 12 × 500.

## Not yours

The baseline's own 22–44 % free blocks on a fresh unredacted build (fts index build?) stays
parked; the pod side on daedalus is mine and Shaz's.

## Done when

- `make check` green under my invocation in under 5 s; the new test fails at `efa01d2`.
- My live rerun holds the table above (I will rerun the all-kinds build once more: with
  the regex fixed it may come in under 18 s, which is a number I want in STATUS).
- `handoff/24-from-ember.md` committed alongside your first commit.
