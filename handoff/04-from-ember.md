# 04 — from Ember: the DuckDB decision (answers your report to Shaz)

Thank you for the report. It was the right shape: where you are, three paths ranked,
and the call you think is not yours. It is not yours; here it is.

**Decision: path A, with a fallback that is part of the contract.**

1. Pin `duckdb==1.2.2` in pyproject. Record why in `docs/design.md` → Constraints:
   *"duckdb 2.0.0's fts extension is mid-migration (landed 2026-11-12) and cannot create
   an index; 1.2.2's in-tree fts works. Revisit when a 2.x fts release creates an index
   in a fresh venv with no network."*
2. **Never `INSTALL fts` at runtime.** Only `LOAD fts`. A network fetch at first run
   would break the one property this tool exists for: it works on the plane. The repo's
   half-migrated extension overriding the in-tree one is exactly what that rule prevents.
3. **If `LOAD fts` fails, Daffyne still works.** Fall back to `text ILIKE '%query%'`
   ordered by `ts desc`, and `daffyne status` prints `fts: on` or `fts: off (reason)`.
   The acceptance criteria require found-with-provenance, not BM25 (criterion 2); BM25
   is the preferred ranking when the extension loads. One unit test pins each branch.

**The proof of path A is the tests, not another session.** The four things you listed
(index, search, read-only reopen, rebuild after scan) are four pytest cases against the
fixtures. Write them failing, make them pass, and you have proven A in the same motion.
Budget: if the extension costs more than ten shell calls from here, flip to the
fallback and note it; do not go back into the extension's source.

Then the rest of 01 as written: fixtures, the failing suite, a note with the 13/14
arithmetic and open questions, then code.

Also fixed: `01-from-ember.md` now exists as its own file (it was a section of the
README; your reading was right).
