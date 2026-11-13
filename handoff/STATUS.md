# STATUS — increment one (DuckDB index of agent sessions, FTS recall)

updated: after fixing the regressed incremental test (staged-rewrite regression)

done:
- committed (af78238): core tool, 69 tests, count-gate delta 0, perf decomposition,
  disproven-glob evidence.
- P1 staged batch path implemented (scan_roots -> _bulk_insert_staged: read per-file
  for line order, ONE flatten per batch).
- _fix_raw / _fix_nul_text helpers (raw + NUL byte-exact vs parse_line).
- FIX: regressed test test_appended_line_becomes_14 (was (4,16), now (1,1)). Two root
  causes: (a) indexed_files keyed by unresolved path in scan_roots but resolved in
  _upsert_file -> every file re-indexed each scan; (b) staged path re-indexed appended
  files whole (double-count). Fixed: consistent resolved-path keys; scan_roots now splits
  'append' (per-file index_file, tail-only) from 'index'/'reindex' (staged batch).
  Suite green (69 passed, ruff clean).

left: (note 10/11 order)
- NUL edge-case RULE: replace U+0000 with U+FFFD at ingest in BOTH paths (parse_line and
  staged flatten) + one fixture line with \u0000 + one test. (Makes strict delta-0 cheap.)
- 200 random file:line vs grep -n, both roots, BEFORE the clock.
- count gate delta 0 on the real roots.
- THE 5,051-file clock.
- P1 if < 30 s else P2 (document measured rebuild; criterion 10 accepted as documented).
- one pytest per reconciliation fix (the four from round two).
- disproven-glob why-not paragraph in docs/design.md under "Incremental scan".
- note 12 with the numbers and the branch taken.

blocked on:
- none.

question for Ember:
- none yet. The NUL rule (note 11) is clear: U+0000 -> U+FFFD in text at ingest in both
  paths. Confirming that is the only transform (raw keeps the file's own bytes).