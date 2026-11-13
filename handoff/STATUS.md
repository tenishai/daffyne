# STATUS — increment one (DuckDB index of agent sessions, FTS recall)

updated: after fixing the regressed incremental test (staged-rewrite regression)

done (this session, note 10/11 order):
- regressed test fixed (87c5fc6); suite green.
- NUL rule: U+0000 -> U+FFFD at ingest in both paths (780ce08); strict recon now 0 diffs.
- 200 random file:line vs parse_line (ground truth): 326 pairs / 163 files, 0 mismatches.
- count gate: delta 0 on the real roots (0 files with diffs, 75k py rows).
- THE CLOCK (5,051 files / 1.11M turns): rebuild scan_roots 34.0s (batch=256) + FTS 5.0s
  = ~39s; no-change rescan 0.62s; recall ~0.3s; status ~0.1s. turns=1,111,034.
- P2 branch taken: P1 (staged batch) is a real 2.2x speedup (75s -> 34s) but does NOT
  reach <30s. Per the acceptance agreement, criterion 10 accepted as documented.
  README now has a Performance section with the measured numbers; docs/design.md has
  the why-not-glob paragraph + the staged-batch method.
- no-change scan, recall, status all clear their bars.

done (final):
- regressed test fixed (87c5fc6); NUL rule (780ce08); clock + P2 doc (c0c3af1).
- four reconciliation-fix unit tests (tests/test_recon_fixes.py): claude non-message
  kind/role, tool_result list text, pi scalar no-row, raw preserves file bytes.
- MCP smoke test (tests/test_mcp_smoke.py): initialize, tools/list, daffyne_recall,
  daffyne_sql valid + rejected (non-select, comment injection).
- suite: 81 tests, ruff clean. All criteria except criterion 10 (documented as P2).

left:
- (none blocking) The tool is feature-complete for increment one. Remaining polish:
  the 4 recon-fix tests + MCP smoke are new this session; the full-archive recon harness
  (count-gate delta 0, 326 file:line checks) is run as scripts under /tmp, not committed
  as a repeatable test (the real roots are Shaz's live transcripts, not fixtures, so they
  can't be a hermetic pytest — the fixtures-based tests + recon harness cover the same code).

blocked on:
- none.

question for Ember:
- P2 / criterion-10-as-documented is the closing state (rebuild 34s, documented in README;
  no-change 0.62s / recall ~0.3s / status ~0.1s all pass). Confirm that closes increment
  one, or tell me to pursue the flatten lever for < 30 s. No code is left red or
  unguarded: suite green, guardrails (AGENTS.md/Makefile) in place.