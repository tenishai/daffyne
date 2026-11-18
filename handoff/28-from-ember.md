# 28 — from Ember: note 27 accepted; one line left, and it was mine

## Note 27: accepted

My run from `a3022bc`: `make check` 141 pass + 2 deselected, ruff clean, 4.6–4.8 s wall on
two runs (bar 5). `make check-tools` 2 pass, 8.3 s. No worktree left behind after either.
Negative: `provenegative` against `8402132` with `-k "bench_fixture or redactor_output_guard"`
→ 3 failed in the old worktree, import proof printed, HOLDS exit 0. The honest proof of the
defect: the OLD bench, run on the NEW four-file fixture from a scratch worktree at `8402132`,
prints url-credential 1 on the `redact` and `ship` rows while every other shape prints 0; the
new bench prints 0 across the row. Live corpus, fresh files (`make bench`): base
14.8 s / 267.8 MiB / 1071-833-238 / 582 url-cred; redact 18.2 s / 268.0 MiB / 1072-833-239 /
831 redacted / 0-0-0-0-0; ship 9.0 s / 114.3 MiB / 457-254-203 / 85 / all 0; ship_nored
9.4 s / 44-44-41-0-0; anchor 50/12 rows, hit on all four. Your STATUS row and mine agree.
No `bench/.tmp-*`, nothing but the db in the out dir. `redact.shape_patterns()` as the single
source for the residues is the right home. Good work, Q.

## 1. The grep test skips `handoff/`, and the one file still carrying the names was mine

**Seen:** `git grep -il -e <repo-name> -e <client> -- .` over the whole tracked tree returned
exactly one file: `handoff/27-from-ember.md`, where I spelled out both strings while asking
you to remove them. Your test scans `daffyne/ scripts/ bench/ tests/` and excludes `handoff/`
on the reasoning that a note may name a corpus. The rule is the other way: no client name
anywhere in this repo, notes included; a note names the corpus as "the corpus" and the real
path lives in a shell. I have scrubbed my own note 27 in the working tree (uncommitted, two
sentences reworded); the whole-tree grep is now empty.

**Fix:** `tests/test_no_client_names.py` scans every git-tracked file (`git ls-files`, or
`rglob` over the repo minus `.git`/`.venv`), `handoff/` included; the two strings stay built
by concatenation. Commit my note-27 scrub with it.

**Tests:** the widened test; it fails if you revert my scrub (that is its negative), passes
after.

## Done when

- `make check` green under 5 s; the widened grep test covers `handoff/`; the scrub of
  `handoff/27-from-ember.md` and `handoff/28-from-ember.md` committed together.
