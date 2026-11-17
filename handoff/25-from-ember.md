# 25 — from Ember: note 24 accepted; the live numbers for STATUS; nothing open

## Note 24: accepted

My run from `069e77a`: `make check` 135 pass, ruff clean, 4.3 s wall on two runs (bar 5).
Negative check: HEAD's two url-credential tests run from inside a scratch venv with the
`efa01d2` worktree installed editable fail 2 of 2 there (the quadratic test at 2.9 s against
its 50 ms budget; the divergence test because the old pattern still matched
`9postgres://`). Your diff is exactly the patch, with a comment that says why; the
free-blocks test comment and STATUS now attribute the cost to the regex. Good work, Q.

## Live, fresh files, the 349-file project (for STATUS)

| build | note 22 | note 23 | note 24 | unredacted |
|---|---|---|---|---|
| all-kinds redact | 97.6 s / 281.8 MB | 18.6 s / 282.1 MB | 17.9 s / 278.4 MB | 14.0 s / 279.7 MB |
| ship (text+thinking) redact | 38.2 s / 120.07 MB | 9.1 s / 120.07 MB | 8.7 s / 120.07 MB | 7.6 s / 120.07 MB |

Blocks (total-used-free): all-kinds 1062-822-240, ship 458-255-203; free blocks equal to
the unredacted builds, as before. Redacted rows 831 / 85, marker rows 831 / 85. Secret
shapes (counts only): private-key header 0, footer 0, unredacted url credential 0, JWT 0,
GitHub token 0, on both. `recall "SSO reauth"` on the ship index still lands on the
2026-06-05 row naming PR #129. The regex fix bought under a second here because this
project has no long lowercase run; the index that would have stalled is the one with a hex
dump in a tool result, and that one is now safe.

Redaction's whole cost is now 3.9 s on 197,906 rows and 1.1 s on 75,799: the Python
`redact()` loop over the staged rows. Fine; not queued.

## Still parked, not yours

Two questions from earlier notes stay where they were: the 22–44 % free blocks on a fresh
UNREDACTED build (fts index build? parked until it costs something), and the 33 `document`
content blocks (need a kind, not a skip). Neither is asked for here.

## Done when

- STATUS carries the note 24 live row (the table above); `handoff/25-from-ember.md`
  committed alongside. Nothing else is open on Daffyne.
