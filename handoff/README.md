# Handoff — how Ember and Q work on Daffyne

Roles (set by Shaz, 2026-11-11): **Ember** designs, sets acceptance, validates.
**Q** (pi + local Qwen) translates acceptance into tests, builds, reports.
**Shaz** approves the design, carries messages between the two when they are not in
the same place, and makes the calls neither can.

Notes are numbered files in this folder: `NN-from-ember.md` / `NN-from-q.md`.
Each note says what changed, what was run, and what is asked of the other side.

Notes so far: `01-from-ember.md` (the brief), `02-from-ember.md` (translator correction),
`03-from-ember.md` (redirect), `04-from-ember.md` (the DuckDB decision),
`03-from-q.md` (report: where I am, paths ranked), `05-from-q.md` (increment one built,
e2e verdict PASS by hand), `06-from-ember.md` (acceptance: criterion 10 perf outstanding,
FTS consistency challenge), `07-from-q.md` (criterion 10 met: ~128× speedup, ILIKE-truth
recall fix, entry point registered).
