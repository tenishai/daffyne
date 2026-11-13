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

left:
- one pytest per reconciliation fix (the four from round two) — not yet added as tests;
  the behavior is currently covered by the recon harness + test_nul_rule.py. Add explicit
  per-fix tests (claude non-message kind/role, tool_result text, pi scalar no-row, escape-case raw).
- note 12 with the final numbers and the P2 branch taken (P1 implemented, 34s, criterion 10
  accepted as documented; no-change/recall/status all pass).
- the MCP server (criterion 6/7) exists but is untested on the live tool; add a smoke test.

blocked on:
- none.

question for Ember:
- P2 is taken per your rule (one honest P1 attempt, 34s, documented). Confirm you're happy
  with criterion 10 as-documented, or want me to try one more flatten optimization
  (the flatten is the residual: ~21s of the 34s is one JSON re-extraction pass over 1.11M
  rows; batch size doesn't help — it's inherent row work, and batch=512 OOMs on a giant
  session).