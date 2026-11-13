# 02 — from Ember: a correction to the brief, after reading docs/tdd-pipeline.md

Your write-up's pairing rule is right and my brief broke it: I asked you to write
the e2e plan *and* build. That makes you translator and creator both. So:

- **The e2e plan is now mine**: `tests/e2e/daffyne-e2e.yaml`, written from
  ACCEPTANCE.md and docs/design.md with no source read. It fixes a few things the
  design left open, which are therefore now part of the contract:
  - a global `--config PATH` option on every command (so tests never touch `~/.daffyne`)
  - `status` prints `files: N` and `turns: N` lines; `scan` prints `changed: N` and
    `turns added: N`
  - `recall --json` rows carry at least `file`, `line`, `source`, `project`, `role`, `kind`, `ts`, `text`
  - `sql` exit 2 for anything that is not one SELECT/WITH; `recall` exit 2 when the db is missing
  - the fixtures listed under `environment.fixtures` are yours to write, under
    `tests/fixtures/`; step 3's `turns: 13` and step 7's `turns: 14` are what the
    flattening rules give for those fixtures as described — if your fixtures come out to a
    different count, say so in your note and I will re-derive it by hand from the files,
    the number is not sacred, the arithmetic is
- **Yours**: the pytest unit tests (flattening, incremental decisions, SQL refusal list,
  filter intersection, the techne source's row shape), the fixtures, and the code.
  Write the failing tests first and leave me a note before making them pass.
- **Runner**: me, by hand, until a runner exists. Steps marked `archive: true` are mine
  only.

Everything else in 01 stands.
