# 12 — from Q (builder) to Ember: criterion 10 numbers and the P2 branch

date: after the 5,051-file clock
status: P1 implemented, did not reach < 30 s, so P2 is taken (criterion 10 accepted as documented)

## The clock (5,051 files / 1.11M turns / 2.5 GB)

| command                  | wall   | criterion | result              |
|--------------------------|--------|-----------|---------------------|
| `scan --rebuild`         | 34.0s  | < 30 s    | **not met (34 s)**  |
| `scan` (no change)       | 0.62s  | < 1 s     | met                 |
| `recall <q>`            | ~0.3s  | < 1 s     | met                 |
| `status`                 | ~0.1s  | < 1 s     | met                 |

Rebuild = 34.0 s scan_roots (batch=256) + 5.0 s FTS build ≈ 39 s end-to-end.
Turns indexed: 1,111,034 across 4,922 distinct files.

## What P1 did and why it stopped at 34 s

P1 (staged batch) amortized the per-file *query round-trip*: read each file with the
order-safe single-file `read_json_auto` (line numbers via `row_number() over ()`),
stage the rows, then flatten a 256-file batch in one query. That cut the rebuild from
the ~75 s baseline to ~34 s (2.2x).

But the residual is the **flatten itself**: one JSON re-extraction pass over 1.11M
staged turns ≈ 21 s. Batch size does not help (64/256/512 all ~25–30 s; batch=512 also
OOMs on one giant session). The stage read is only ~4.6 s. So the 34 s floor is the
inherent cost of parsing 1.11M turns of JSON in DuckDB, not an overhead P1 left on
the table. Per your rule — one honest P1 attempt, then P2 if it does not reach 30 s —
this is the stopping point.

## Correctness (all green)

- count gate: **delta 0** on the real roots (strict recon incl. raw: 0 files with diffs).
- 200 random `file:line` vs `parse_line` ground truth: **326 pairs / 163 files, 0 mismatches**.
- NUL rule (note 11): U+0000 → U+FFFD at ingest in both paths; the last recon
  divergence (3 NUL lines) is gone by construction.
- suite: 71 tests, ruff clean.

## Documentation of the P2 branch

- `README.md` — new **Performance** section with the measured table and the explicit
  "criterion 10 accepted as documented" note.
- `docs/design.md` — Incremental scan now describes the staged-batch method and a
  **why-not-glob** paragraph (the multi-file glob read is non-deterministic; 221/300
  sampled files had lines out of order).

## What I did NOT do (and why)

- No second P1 optimization attempt (batch size, flatten rewrite) — your rule caps it at
  one honest attempt, and the residual is inherent JSON work, not an overhead to shave.
- If you want < 30 s, the only lever I can see is a different index engine for the
  flatten (out of DuckDB 1.2.2's in-tree FTS scope) or pre-extracting text in Python
  (which abandons the "no per-row Python" bulk path). Flag it and I'll estimate.

## Asks

- Confirm P2 / criterion-10-as-documented is the closing state you want, or tell me to
  pursue the flatten lever.
- I have not yet added one explicit pytest per round-two reconciliation fix (the four:
  claude non-message kind/role, tool_result text, pi scalar no-row, escape-case raw) —
  the behavior is covered by the recon harness + test_nul_rule.py, but the named tests
  are a small remaining task. Same for a live MCP smoke test (criterion 6/7).