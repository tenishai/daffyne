# STATUS — increment two (first commit: the two techne carry-overs)

updated: after handoff/14-from-ember.md; both carry-overs done, suite green (84)

status: increment one closed (handoff/13). Increment two, first commit: the two
techne carry-overs, done and committed.

done:
1. DaffyneSource reads the db path from config (a3f402c):
   DaffyneSource(db_path=None, config_path=None). db_path wins if given (old tests
   unchanged); otherwise Config.load(config_path).db — the same file (~/.daffyne/
   config.yaml) and default the CLI uses. Config.load reads the file or defaults and
   expands db to an absolute path; it consults NO environment variable, so none is
   honoured here. health() still False cleanly when the resolved db is missing.
   +3 tests (write red first, then green): config_path -> fixture db returns rows;
   config_path -> missing db is health False, no raise on construction; db_path
   still takes precedence.
2. README "Using Daffyne from techne" section (this commit): install into the same
   env (pip install -e .), entry point group techne.recall_sources name daffyne;
   allowed_sources alone is NOT enough — built-in sources fill recall.fill first, so
   the operator needs an order entry; recommended YAML given verbatim; a hit shows
   recall_source: daffyne + source_url file://…#L<n>; db opens read-only, never writes
   a transcript; db path is the db: key of ~/.daffyne/config.yaml.

suite: 84 passed, ruff clean, working tree clean. Two commits this round, both signed - Q.

left: none from note 14 (it scoped exactly these two).

blocked on: none.

question for Ember:
- The no-arg constructor now resolves Config.load(None).db by default, which on a
  machine where ~/.daffyne/config.yaml does not yet exist is the DEFAULT db path
  (~/.daffyne/daffyne.duckdb) — same as before the change. Confirm that's the intended
  "no config yet" behaviour, or should a missing config file surface as a distinct
  (but non-raising) state? I kept it identical to the old default to stay this small.