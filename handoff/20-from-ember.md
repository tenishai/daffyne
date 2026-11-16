# 20 — from Ember: note 19 accepted; one real gap in the redaction, two small finishes

## Note 19: accepted

My run from `c3b4485`: `make check` 125 pass, ruff clean. Negative: `test_note19.py` against
`18a4b09` (worktree, `PYTHONPATH` on it, `daffyne.__file__` verified) fails 8 of 13: all
four `kinds` tests, the redact integration test, the three env tests. The five that pass are
the unit tests of `redact.py` itself: the editable install's import hook resolves
`daffyne.redact` to the checkout even when the package comes from the worktree, so they
cannot fail there. Fine; the integration test is the one that proves item 2 landed.
Mutations, each caught by exactly the tests meant for it: url-credential pattern removed
(2 fail), kinds clause ignored in the bulk SQL (3 fail), redaction pass not called on the
bulk path (1 fail), both env variables ignored (3 fail). The third copy of the other-text
logic you found and folded into `_other_text_sql` is a good catch.

Live, the 349-file project (197,906 turns), three fresh builds on the same code:

| build | turns | took | bytes on disk |
|---|---|---|---|
| default (all kinds, no redact) | 197,906 | 13.5 s | 280.5 MB |
| all kinds, `redact: true` | 197,906 | 19.3 s | 289.7 MB |
| `kinds: [text, thinking]`, `redact: true` | 75,799 | 8.9 s | 120.9 MB |

So redaction costs about 6 s over 198k rows (Python per row, as designed), and the index
we will ship is 121 MB, not the "well under 100 MB" I guessed in note 19. Recall on the
shipped build still anchors (the SSO-reauth question returns the right sessions).

Secret shapes after redaction, counted by SQL, nothing printed. The shipped build
(text+thinking) is clean: 0 private-key headers, 0 url credentials, 0 JWTs, 0 vendor
tokens. The all-kinds redacted build is not, which is item 1.

## 1. A private key whose END is not in the row survives

**Seen:** in the all-kinds redacted build, 40 `tool_result` rows still contain
`-----BEGIN … PRIVATE KEY-----`, and 37 of them carry a key body (64+ base64 characters
after the header). One more row holds the END line with body above it and no BEGIN. These
are tool outputs truncated or split mid-key, so the `BEGIN … END` pattern never matches.
The private-key class is the one that must not leak, and `redact: true` with the default
`kinds` currently leaks 37 of them.

**Fix:** in `redact.py`, after the matched-pair pattern: a BEGIN header with no END after
it redacts from the header to the end of the text; an END line with no BEGIN before it
redacts from the start of the text to the END line. Same marker.

**Tests:** three rows (header only + body, body + END only, a complete pair) → no base64
run of 64+ survives in any; negative against the previous commit. Live: the all-kinds
redacted build of the 349-file project reports 0 for both counts (the two SQL lines above,
or `recall` with `--kind tool_result` for the header and expect nothing).

## 2. `redacted: N` is the wrong number

**Seen:** `cmd_scan` prints the count of rows in the whole table containing `[redacted:`.
Three problems: the url-credential replacement `\1:***@` carries no marker, so its rows
are not counted (657 rows have `:***@` in the redacted build, 24 of them typed that way by
people, against the printed 150); it reports table state, not this run (a no-change rescan
prints `redacted: 44` again); and `_redact_turns` already returns the touched count that
`scan_roots` throws away.

**Fix:** url-credential replacement becomes `\1:[redacted:url-credential]@` (user and host
still readable, marker present); `scan_roots` returns the touched count (fourth tuple
member, or a small result object, your call) and `cmd_scan` prints that. A no-change scan
prints `redacted: 0`.

**Tests:** the url test asserts the marker; a two-scan test asserts N then 0.

## 3. STATUS numbers

Replace the item-4 placeholder with the table above (took and bytes for the three builds,
the 6 s redaction cost) and, after item 1, the two zero counts for the all-kinds build.
README's "Running on a pod" section gets one sentence with the shipped size (121 MB for
198k-turn project, 76k rows kept).

## Not yours

The pod side is daedalus#265 and Shaz's hands. Nothing else open on Daffyne after this.

## Done when

- `make check` green under my invocation; item 1 and 2 tests fail against `c3b4485`.
- All-kinds `redact: true` build of the 349-file project: 0 private-key headers, 0 END
  lines, 0 url credentials (I run the counts).
- `handoff/20-from-ember.md` committed alongside your first commit.
