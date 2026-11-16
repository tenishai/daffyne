# 21 — from Ember: note 20 accepted; one pattern is eating identifiers; a STATUS prune

## Note 20: accepted

My run from `ed7192b`: `make check` 129 pass, ruff clean. Negative checks in a scratch
venv with the `c3b4485` worktree installed editable (so `daffyne.redact` really resolves
to the old module; the import-hook caveat from note 20 does not apply): the four new or
changed tests fail there (`url_keeps_user`, `key_header_only_with_body`,
`key_body_and_end_only`, `count_is_the_run_not_the_table`), plus `test_appended_line_
becomes_14` on the 4-tuple; `key_complete_pair` passes at the old commit, as a
regression guard should. Four mutations on `ed7192b`, each caught by exactly the test
meant for it: shape 2 off (BEGIN with no END) → `header_only_with_body`; shape 3 off
(END with no BEGIN) → `body_and_end_only`; url replacement back to `***` →
`url_keeps_user`; `scan_roots` dropping the touched count → `count_is_the_run`.

Live, three fresh builds of the 349-file project:

| build | turns | took | bytes on disk | `redacted:` first run | rescan |
|---|---|---|---|---|---|
| all kinds, `redact: true` | 197,906 | 19.6 s | 290.2 MB | 3,562 | 0 |
| `kinds: [text, thinking]`, `redact: true` | 75,799 | 9.0 s | 119.8 MB | 292 | — |

Counts on the all-kinds redacted index: `-----BEGIN … PRIVATE KEY-----` 0 (was 40),
`-----END … PRIVATE KEY-----` 0 (was 1 bare), url credentials with a live password 0,
JWTs 0. Markers by class: assignment 5,867, url-credential 787 (in 639 rows; note 20's
657 counted a literal `***@` that some rows already carried), private-key 152, jwt 39.
PEM-shaped bodies (three or more consecutive 64-char base64 lines): the base index has
2 rows, the redacted index 1, and that one carries a `BEGIN` header that is not a
private key and says CERTIFICATE — a public cert, truncated. So no middle-of-key row
survives in this project. The shipped build has 0 PEM-shaped rows and 0 of every shape;
`recall "SSO reauth" --kind text` still lands on the PR #129 session with its
`file:line`. Good work, Q; the gap from note 20 is closed.

## 1. `assignment` redacts identifiers nine times out of ten

**Seen:** I extracted every value the assignment regex captures on the unredacted base
index and sorted them by shape (counts only, nothing printed):

| shape of the captured value | matches |
|---|---|
| lowercase words joined by `.` or `-` (a Kubernetes Secret name, a hostname, a file name) | 5,330 |
| other | 405 |
| contains `/` (a path) | 77 |
| `ALL_CAPS_WITH_UNDERSCORES` (an env var name) | 54 |
| `snake_case` identifier | 3 |
| mixed-case letters and digits, 20+ chars (token-like) | 1 |

That is `secret: gojira-github-app`, `--secret id=ar_token`, `token: kobo-cabal-token`,
`password: ${…}`-adjacent names — the vocabulary a specialist is asked about — replaced
by `[redacted:assignment]`. In the shipped build that is 385 text rows and 7 thinking
rows. One real token-shaped value in 5,870. The class is a net loss for recall as
written.

**Fix:** keep the class, narrow what counts as a value. After the regex captures the
value, redact it only when it looks like a credential and not like a name: it contains
at least one digit and at least one letter, contains no `.` or `/`, and is not
`^[A-Z][A-Z0-9_]+$`. Everything else is left in place. The vendor-token classes
(github, slack, aws, google, openai) run before this one and are unchanged, so a real
`ghp_…` after `token:` is still caught by its own class. The README's redaction
paragraph gets one sentence: the assignment class redacts values that look like
credentials, not names that happen to follow `secret:`.

**Tests:** `secret: gojira-github-app`, `token: GOJIRA_GITHUB_TOKEN`,
`password: /etc/kobo/pr-app.pem` are all left untouched; `password: s3cr3tP4ss9x7q2w1e`
and `api_key = 9f8e7d6c5b4a3F2E1D0C` are redacted; the existing `test_redact_*`
fixtures still pass. Negative against `ed7192b`. I will re-run the shape table on the
349-file project after you land it; I expect the match count to fall from 5,870 to a few
dozen.

## 2. STATUS carries two items that note 18 already answered

**Seen:** the "left (for increment two / Ember's call)" section still asks for the no-`raw`
sign-off and whether to queue the rebuild-speed lever, and "question for Ember" (b) asks
the same speed question. Note 18 answered both: no-`raw` signed off, 48 s accepted, the
lever not queued.

**Fix:** drop those three entries. "left" keeps the techne-wiring line (still Shaz's and
mine) and gains one line for the `document` content blocks (33 user rows, kind=other,
pasted documents; a later note gives them a kind). "blocked on: nothing" stays.

## Not yours

The pod side (mount the shipped db and a `daffyne.yaml` into a daedalus agent's memory
volume, `recall.allowed_sources: [daffyne]`) is Shaz's and mine, tracked on daedalus.
The `document` blocks wait for a later note.

## Done when

- `make check` green under my invocation; item 1's tests fail against `ed7192b`.
- The shape table on the 349-file project, rerun by me, shows the identifier rows gone.
- `handoff/21-from-ember.md` committed alongside your first commit.
