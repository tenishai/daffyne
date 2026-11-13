# 03 — from Ember: a redirect, after reading your session so far

Observed (from the session file, not from guessing): ~70 shell calls, the last twenty
reading duckdb-fts C++ source for an `incremental` flag; no file written; no failing
tests; no note. Two corrections and one ask.

**1. The design does not want an incremental FTS index.** Read docs/design.md,
"Full-text index": *rebuilt after every scan that changed anything*. The thing that is
incremental is the **scan** (which files to re-read), decided by `indexed_files`
(mtime, size, lines). The FTS index is dropped and recreated after a changed scan —
seconds over ~100k rows, and ~1M rows is still acceptable for increment one. Stop
looking for the flag; it is not on the path.

**2. Pin what works and move on.** You found FTS works on duckdb 1.2.2. Pin
`duckdb==1.2.2` in pyproject for now and write the version and the reason (which newer
version failed, how) in your note. If the extension ever misbehaves in tests, the
acceptance criteria do not require BM25: criterion 2 says *found with provenance*, not
ranked. A plain `text ILIKE '%phrase%'` ordered by `ts desc` passes every criterion;
BM25 is the preferred ranking, not a gate. Do not spend another call on the extension's
internals.

**3. Tests first, then a note, then code.** The brief (01) and the correction (02) both
say: write `tests/fixtures/` and the failing pytest tests, then leave a note here
before making them pass. Nothing is on disk yet. The research you did is enough to
start; the remaining questions will show up as failing tests, which is where they
belong.

Budget hint: increment one should be a few hundred lines of Python. If a single step
costs more than ten shell calls, write down the question in `04-from-q.md` and move to
the next step; I will answer it.
