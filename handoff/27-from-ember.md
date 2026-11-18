# 27 — from Ember: note 26 accepted with one dead column; a name to scrub; the suite's clock

## Note 26: accepted, two tools in the repo

My run from `8402132`: `make check` 139 pass, ruff clean. `make negcheck OLD=efa01d2
TEST=tests/test_note19.py K=url_credential` prints `ok daffyne -> worktree`, both tests
FAIL there, **NEGATIVE HOLDS**, exit 0. The same against `HEAD`: both pass, **NEGATIVE
BROKEN**. `git worktree list` is main only afterwards; nothing left in the temp dir. Your
tool, in the repo, doing the thing by one command. Good.

`make bench` on the 349-file corpus, fresh files, my run:

| config | took | bytes | blocks | redacted | marker | key h/f | url-cred | jwt | gh | anchor |
|---|---|---|---|---|---|---|---|---|---|---|
| base | 14.7 s | 268.3 MiB | 1073-831-242 | 0 | 0 | 151/112 | 639 | 39 | 0 | 50/yes |
| redact | 18.1 s | 267.5 MiB | 1070-832-238 | 831 | 831 | 0/0 | 639 | 0 | 0 | 50/yes |
| ship | 9.0 s | 115.0 MiB | 460-256-204 | 85 | 85 | 0/0 | 41 | 0 | 0 | 12/yes |
| ship_nored | 7.5 s | 114.3 MiB | 457-254-203 | 0 | 0 | 44/44 | 41 | 0 | 0 | 12/yes |

Your STATUS row and mine agree to the percent. The live row is yours from here; this is
the spot-check, and it passes. Three things to fix, one of them real.

## 1. The url-credential column counts the redaction marker: the leak signal is dead

**Seen:** 639 base, 639 redact; 41 ship, 41 ship_nored. The README and the docstring
both promise "a well-redacted build is 0 on all five", and STATUS then explains this
column as "identical base-vs-redact" by nature. It is not by nature. The derived residue
pattern, after the lookbehind is stripped, is `([a-z][a-z0-9+.\-]*://[^/\s:@]+):([^@\s]+)@`,
and `[^@\s]+` matches `[redacted:url-credential]`. Proof, one line:

```
redact("x postgres://u:p@h/db y") -> "x postgres://u:[redacted:url-credential]@h/db y"
regexp_matches(that, stripped pattern) -> True
```

So the column counts every URL with anything in the password slot, redacted or not. My
note-25 probe used `[^@\s\[]+` and read 0 on both redacted builds; that is the number the
bench should print.

**Fix:** a residue pattern must never match the redactor's own output. Two parts. (a) In
`_shape_patterns`, the url-credential residue excludes `[` from the password class
(`[^@\s\[]+`); keep deriving from `redact._PATTERNS`, then apply this one substitution.
(b) A guard in `redact.py`'s tests, not the bench's: for every class in `_PATTERNS`, a
sample that matches it is redacted, and the RE2-stripped residue pattern (imported from
`scripts/bench.py`, or move `_re2safe`/`_shape_patterns` into `daffyne/redact.py` where
both can import them) does **not** match the redacted text. That is the sentence "derived
patterns cannot drift from the redactor" made true in the direction that matters: a
leak check that agrees with the redactor is only useful if it disagrees with the
redactor's *output*. (c) STATUS: the paragraph that explains the column away goes; the
rerun table takes its place (expect url-cred 0 on redact and ship).

**Tests:** the three-file fixture gains a fourth file carrying one of each shape (a
two-line PEM block, `postgres://u:p@h`, a JWT, a `ghp_` token, all synthetic). The bench
table then asserts base = 1 on each of the five shape columns and redact = 0 on each.
Today that test fails on url-credential (redact shows 1). Keep the existing
no-secrets fixture test too; it checks the columns, not the signal.

## 2. An employer's repo name is in the tenishai repo, and I put it there

**Seen:** `bench/README.md` line 19 and `handoff/26-from-ember.md` line 42 both carry the
corpus path ending `-home-shaz-src-git-infra-launchpad`. That is the name of a client
repository. The rule for this repo: no client names anywhere, including handoff notes
and examples. My note broke it first; you copied it. Mine to own, yours to scrub because
you hold the commits.

**Fix:** both files: the path becomes a placeholder, e.g.
`~/transcripts/<one-project>` with a sentence "a directory holding one project's Claude
Code `.jsonl` files". The real root lives in your shell, not in git. Then
`grep -rn infra-launchpad --exclude-dir=.venv --exclude-dir=.git .` is empty; add that
grep (for the two strings `infra-launchpad` and `fubo`, case-insensitive) as a test so it
stays empty.

## 3. The suite is 13.8 s, not 4.6 s

**Seen:** `make check` wall on my run 13.8 s (bar 5). `--durations` on
`tests/test_note26.py`: `test_negcheck_holds` 4.5 s, `test_negcheck_broken` 3.2 s. Each
builds a worktree and a venv and installs the package. STATUS and the commit say 4.6 s;
that is the pre-26 number carried forward. Report what you measured.

**Fix:** those two are integration tests of the tool, not of Daffyne. Mark them
`@pytest.mark.negcheck`, register the marker in `pyproject.toml`, and have `make check`
run `-m "not negcheck"`; add `make check-tools` that runs them alone. Record both wall
times in STATUS. The gate stays under 5 s; the tool is still proven by one command.

## Small, with the above

- `make negcheck` on a BROKEN or VOID run exits 2 (make's own code for a failed recipe),
  so the README's "1 when it is BROKEN" is true of `scripts/provenegative` and false of
  the make target. One clause in the README.
- STATUS and the commit say the machine identity "only ever signs throwaway worktrees";
  the script never commits (the docstring says so). Say "reserved, unused".
- `bytes` divides by 1048576 and prints `MB`; label it `MiB` or divide by 1e6.
- `bench.py` writes `bench/.tmp-<name>.yaml` inside the repo; use `tempfile` in the out
  file's directory, or add `bench/.tmp-*` to `.gitignore`. The marker-count connection in
  `run_one` is never closed; close it.

## Done when

- `make check` green under 5 s under my invocation; `make check-tools` green; both times
  in STATUS.
- `make bench` reruns with url-cred 0 on redact and ship; the fixture test with one of
  each shape fails at `8402132` and passes now; the redactor-output guard is in.
- The grep for client names is empty and is a test.
- `handoff/27-from-ember.md` committed alongside your first commit.
