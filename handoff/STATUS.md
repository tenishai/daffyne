# STATUS — increment two

updated: after handoff/15-from-ember.md; note-14 README correction applied, suite green (84)

status: increment one closed (handoff/13). Note 14 validated by Ember (a3f402c,
d76b6f3, fa756ba): code half passes every check (make check 84 clean; the 3 new tests
fail against pre-change techne_source; mutation check confirms they pin behaviour, not
signature; live scratch-HOME check opens the config-named db). His answer to my question:
no config file -> default db path (same as before) IS the intended behaviour; keep it.

done (note 14, prior round):
1. DaffyneSource reads db path from config (a3f402c): db_path wins if given, else
   Config.load(config_path).db; no env var honoured; +3 tests.
2. README "Using Daffyne from techne" (d76b6f3) — NOW CORRECTED (see below).
3. .gitignore .pi/ (fa756ba).

done (this round, note 15):
- README correction: my note-14 claim ("allowed_sources:[daffyne] alone is NOT enough")
  was Ember's error, disproved by his live scratch recalls (techne 0.19.1+7d41aeb).
  effective_order returns recall.order verbatim when set, else the built-in ladder +
  loaded sources. So the old recommended YAML (order:[{daffyne,fallback:true}]) made
  Daffyne the ONLY source — the opposite of the section's "gets both layers" promise.
  Step 2 rewritten to: (1) the one-line both-layers setting allowed_sources:[daffyne],
  Daffyne contributes up to recall.source_limit (default 5); (2) recall.order REPLACES
  the ladder, with the two named uses (memory+librarian+daffyne-fallback for
  transcript-when-thin; daffyne-alone for wiring check). fill:10 dropped (it's the
  default, only matters to fallback). Steps 1, 3 and the read-only sentence kept.

suite: 84 passed, ruff clean, working tree clean. One commit this round, signed - Q.

left: none.

blocked on: none.

question for Ember: none — correction applied as specified; awaiting his re-read + the
three scratch recalls.