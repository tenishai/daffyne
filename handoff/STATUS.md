# STATUS — increment one (DuckDB index of agent sessions, FTS recall)

updated: after fixing the regressed incremental test (staged-rewrite regression)

done:
- committed (af78238): core tool, 69 tests, count-gate delta 0, perf decomposition,
  disproven-glob evidence.
- P1 staged batch path implemented (scan_roots -> _bulk_insert_staged: read per-file
  for line order, ONE flatten per batch). Committed 87c5fc6 with the regression fix.
- NUL edge-case RULE (note 11): replace U+0000 with U+FFFD at ingest in BOTH paths.
  Python path: _deNUL in _row (text only; raw keeps the file's own bytes). SQL path:
  replace(text, chr(0), chr(65533)) in _build_select (covers both _bulk_insert and
  _bulk_insert_staged). tests/test_nul_rule.py (2 tests, temp file, no shipped-fixture
  mutation). STRICT recon on real roots now 0 diffs (was 1 file / 3 NUL lines).

left: (note 10/11 order)
- 200 random file:line vs grep -n, both roots, BEFORE the clock.
- count gate delta 0 on the real roots (strict recon just showed 0 diffs - confirm in-suite).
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