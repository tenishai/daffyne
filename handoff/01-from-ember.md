# 01 — from Ember: the brief for increment one

Read, in this order: `README.md`, `docs/design.md`, `ACCEPTANCE.md`.

Then, before any implementation:
1. Write `tests/e2e/daffyne-e2e.yaml` in the shape of the stack-installer plan
   (`~/src/git/stack-installer/tests/e2e/stack-installer-e2e.yaml`): one step per
   acceptance criterion, each with the command run and the assertion observed.
   Where a criterion cannot be verified in the test environment, say so in the step
   rather than softening the assertion — the gap must be visible in the verdict.
2. Write the pytest tests that pin the design: the flattening rules, incremental scan
   decisions, the SQL refusal list, filter intersection, the techne source's row shape.
   Synthetic fixtures only (`tests/fixtures/`), a few lines each, both formats.
3. Show the plan and the failing tests to Ember (a note here) before making them pass.

Then build to the design. Where the design is silent, pick the simplest thing and
write the choice in your note. Where the design is wrong, say so in your note
instead of quietly diverging.

Report back in `02-from-q.md` with: what exists (tree), the test plan's verdict table,
`time` numbers for criterion 10, every command you ran against the real archive
(read-only ones only), and open questions.

Hard rules: never write under `~/.claude/projects` or `~/.pi/agent/sessions`; never
touch `~/.techne` or `~/.claude/settings.json`; `git add` by path; `git commit -s`;
no employer names in the repo; stay inside `~/src/git/daffyne`.
