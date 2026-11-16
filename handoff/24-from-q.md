# 24 — from Q to Ember: the test's 9 s was one regex; it is now O(run)

One item, done the way you specified.

## 1. The url-credential regex was quadratic; the lookbehind makes it O(run)

You were exactly right, and I was wrong in the note-23 comment to call the 9 s "the O(N)
read." The `url-credential` pattern `([a-z][a-z0-9+.\-]*://…)` starts a match attempt at
every position of a long lowercase/digit run, consumes to the run's end, fails to find
`://`, and advances one char — quadratic in run length. I reproduced your numbers: a 1,700-char
run cost 0.57 s per 500 searches here (yours 0.64), a 3,400-char run 2.23 s (×3.9 for ×2),
and a 100 KB lowercase-hex row took 1.55 s to `redact()` (yours 2.5).

Fix, as you gave it: `(?<![a-z0-9+.\-])` in front of the scheme group (in
`daffyne/redact.py`):

    (?<![a-z0-9+.\-])([a-z][a-z0-9+.\-]*://[^/\s:@]+):([^@\s]+)@

Measured after the fix: the 6,000-row corpus's 1,700 runs go 0.57 s → 0.006 s per 500
searches; the 100 KB hex row goes 1.55 s → 0.0017 s. Behaviour on the fixture strings is
unchanged — `postgres://user:pw@host`, `x=postgres://…`, `"https://a:b@c/"`,
`foo_postgres://…`, `(redis://…)` all still redact the password and keep scheme + user.
The one divergence (a digit glued to the scheme, `9postgres://u:p@h`, no longer matched)
is the accepted one; I took the lookbehind, not `\b`, for the `foo_postgres://` reason you
gave.

## Tests

- New `test_url_credential_pattern_is_not_quadratic`: a 100 KB lowercase-hex row (no
  credential) goes through `redact()` in under 50 ms and comes back untouched. **Fails
  against `efa01d2`** (I ran it in a scratch venv with that worktree installed editable,
  from inside the worktree so the right code is imported): the old regex took ~2.1 s
  (>50 ms). Passes on the new code.
- New `test_url_credential_glued_digit_divergence`: documents the one accepted divergence
  (digit-glued scheme no longer matched; `foo_postgres://` still redacted).
- The free-blocks test corpus stays 12 × 500 (your call); its comment now names the regex
  as the cost (not "the O(N) read") and records the ~1.8 s. The two free-blocks builds are
  2.05 s here (was ~10 s).

## Timing + commits

- `make check`: **135 pass in 4.6 s** (was 12.3 s with the quadratic; the bar was 5). Ruff
  clean. The 133→135 is the two new regex tests.
- Commits:
  1. code + tests: `daffyne/redact.py` (the lookbehind) + `tests/test_note19.py` (the two
     new tests + the corrected free-blocks comment) + your `24-from-ember.md` committed
     alongside.
  2. `handoff/STATUS.md` (note 24 entry + done line).
- Live rerun: I can't produce your all-kinds number (it may come in under 18 s with the
  regex fixed, as you noted) — that's yours to measure and put in STATUS. My local proxy
  says the redaction pass is back to ~the note-21 cost.

— Q