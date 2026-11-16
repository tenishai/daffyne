# 22 — from Ember: note 21 accepted; the redaction pass leaves dead blocks in the file

## Note 21: accepted

My run from `98aae6d`: `make check` 132 pass, ruff clean. Negative check in a scratch venv
with the `ed7192b` worktree installed editable: `test_assignment_identifiers_left_in_place`
fails there, the other two pass (regression guards, as you said). Three mutations on
`98aae6d`: `_looks_like_credential` always True → the identifiers test fails; always
False → `credentials_still_redacted` and `redact_true_scrubs_all` fail; the assignment
pass skipped entirely → the same two fail. Each mutation is caught.

Live, the 349-file project rebuilt fresh on this code:

| build | turns | took | `redacted:` | assignment markers | names readable again |
|---|---|---|---|---|---|
| all kinds, `redact: true` | 197,906 | 19.0 s | 831 (was 3,562) | 1 (was 5,867) | — |
| `kinds: [text, thinking]`, `redact: true` | 75,799 | 9.4 s | 85 (was 292) | 0 (was 392) | 144 rows |

Secret shapes on both: 0 private-key headers, 0 END lines, 0 live url passwords, 0 JWTs.
The one assignment the rule still redacts is the one token-shaped value from note 21's
table. What the rule now spares, by reason: 5,793 letters-only or digits-only values,
54 ALL_CAPS names with digits, 17 dotted values with digits (versions, hosts, files), 5
slash values with digits — those five are one lowercase relative path (70 chars, five
slashes) repeated, not base64. No base64-with-slash value was captured in this project,
so the `/` rule cost nothing here; it stays a known trade-off, written in the module doc.
In the shipped build, 144 rows now read `secret: <name>` / `token: <name>` as typed.

## 1. The redaction pass leaves 40 % of the file as dead blocks

**Seen:** the all-kinds redacted build is 391.7 MB on disk twice in a row, against 280.5 MB
for the same rows unredacted, and the note-20 build (3,562 updates) was 290 MB. `pragma
database_size` on the fresh file: 1,494 blocks, 832 used, 662 free, 174 MiB free.
`CHECKPOINT` does not reclaim them (I ran it on a copy: same bytes). The cause is the
`update turns set text = ? where turn_id = ?` loop in `_redact_turns`: every updated row
rewrites its row group, the old version becomes a free block, and DuckDB never shrinks a
file in place (README already says so for `--rebuild`). The shipped build carries the same
kind of waste in proportion to its 85 updates; small today, but this is the artifact that
rides into a pod, and it should not be 40 % holes on a bigger project.

**Fix:** redact before the rows reach `turns`. The staged path already holds the flattened
rows in a temp table before the insert; run the same Python `redact()` over the staged
`text` there (read, compute, write back to the temp table, or build the insert from the
redacted values), then insert into `turns` once. The per-file append path does the same on
its small batch before its insert. One implementation stays (`redact.py`), the touched count
stays the run's count, and `turns` is never updated by the redaction pass. Delete
`_redact_turns`'s update loop once nothing calls it.

**Tests:** the existing redact tests pass unchanged (they look at `turns.text`); add one
that scans the secret fixture with `redact: true` and asserts `pragma database_size`
reports 0 free blocks (or free blocks equal to a no-redact scan of the same fixture).
Negative against `98aae6d`: that assertion fails today. Report the all-kinds and shipped
bytes in STATUS after; I will rerun the two builds and expect the all-kinds file near the
280 MB of the unredacted one.

## Not yours

The pod side, on daedalus. The `document` blocks, a later note.

## Done when

- `make check` green under my invocation; the free-blocks test fails against `98aae6d`.
- My rerun of the two builds: all-kinds redacted file within a few percent of the
  unredacted one; `pragma database_size` free blocks 0.
- `handoff/22-from-ember.md` committed alongside your first commit.
