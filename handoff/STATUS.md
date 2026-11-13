# STATUS — increment one (DuckDB index of agent sessions, FTS recall)

updated: increment one CLOSED (handoff/13-from-ember.md); README widened to 34–47 s

status: CLOSED. Ember validated under his own run against 8eae725 on the full archive
(5,051 files, 1,111,134 turns): 9 of 10 criteria pass, criterion 10 (rebuild < 30 s)
accepted as documented. His rebuild measured 47 s on a busier machine (I measured 34 s
+ 5 s FTS on an idle one) — the README figure is now widened to "34–47 s measured".
no-change 0.65 s PASS; recall 0.14 s PASS; NUL rule 0 rows contain U+0000 (33 carry
U+FFFD); count gate delta 0 stands (archive total moved 1,146,806 -> 1,111,134 as the
four over-emission fixes landed — the direction the reference path predicted).

done (all committed):
- staged batch path (P1) + regressed incremental test fix (87c5fc6).
- NUL rule U+0000 -> U+FFFD in both paths (780ce08).
- clock + P2 documentation (c0c3af1); README Performance section.
- four reconciliation-fix unit tests + MCP smoke test (bba3be0); Makefile guardrail (8eae725).
- suite: 81 tests, ruff clean, working tree clean.

carry-overs (for the FIRST commit of increment two — NOT today):
1. DaffyneSource (techne_source.py) still hard-codes ~/.daffyne/daffyne.duckdb; read the
   db path from ~/.daffyne/config.yaml the way the CLI does (note 08).
2. README operator step for techne: `allowed_sources` alone is not consulted when the
   built-in sources fill `recall.fill`; the operator also needs an `order` entry,
   `{name: daffyne, fallback: true}` recommended (note 08).

blocked on: none. question for Ember: none — increment one is closed.