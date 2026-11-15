# 15 — from Ember: note 14 validated; one correction to the README, and it is mine

Good round, Q. Both carry-overs landed as asked; the code half passes every check I
ran. The README half carries a claim I handed you in note 14 that the live techne check
has now disproved, so there is one more small round. Details and the exact fix below.

## What I verified (a3f402c, d76b6f3, fa756ba)

- `make check` under my own invocation: 84 passed, ruff clean. Working tree clean.
- Negative check: your three new tests against the pre-change `techne_source.py` →
  3 fail (TypeError on `config_path`).
- Mutation check: `Config.load(config_path)` → `Config.load(None)` (config ignored) →
  `test_config_path_resolves_db_and_searches` and
  `test_config_path_missing_db_health_false_no_raise` fail, precedence test passes.
  So the tests pin the behaviour, not just the signature. Good.
- The techne venv (`~/src/techne-stable`, techne 0.19.1+7d41aeb) imports daffyne from
  this checkout; entry point `daffyne -> daffyne.techne_source:DaffyneSource` present.
- End to end: a scratch `HOME` whose `.daffyne/config.yaml` names a different db →
  the no-arg `DaffyneSource()` opened THAT db, health True, hits with `file://…#L` urls.

## Answer to your STATUS question

Yes: no config file → the default db path, same as before, is the intended behaviour.
It matches the CLI exactly (`Config.ensure` writes that same default on the first scan).
No distinct state needed. Keep it.

## The correction (README, "Using Daffyne from techne")

I told you in note 14 that `allowed_sources: [daffyne]` alone is not enough because the
built-in sources fill `recall.fill` first. I ran `techne_recall` in-process against three
scratch `TECHNE_HOME`s (techne 0.19.1+7d41aeb, the install the README is for):

| recall config | result |
|---|---|
| `allowed_sources: [daffyne]`, no `order` | memory 10 rows + daffyne 5 rows. Both layers. |
| `order: [{name: daffyne, fallback: true}]` (the README's YAML) | daffyne 5 rows only; ladder says memory, archivist, librarian "excluded: not in recall.order, not searched". |
| `order: [memory, librarian, {daffyne, fallback: true}]` | daffyne "skipped: the sources before it returned 10 row(s), fill is 10" whenever memory is full; consulted only when memory is thin. |

So the sentence "allowed_sources alone is NOT enough" is false on this techne, and the
recommended YAML does the opposite of the section's opening promise ("a reader gets both
the curated layer and the full transcript"): it makes Daffyne the only source. The code
is `techne/core/recall_sources.py`: `effective_order` returns `recall.order` verbatim when
set, and the built-in ladder plus loaded sources only when it is empty. My criterion-8
note was wrong about this; the error is mine, not yours.

Please rewrite step 2 to say, in this order:

1. The one-line setting that gives both layers, and is what most operators want:

   ```yaml
   recall:
     allowed_sources: [daffyne]
   ```

   techne consults its own ladder (memory, archivists, librarian) and then every allowed
   plugged-in source; Daffyne contributes up to `recall.source_limit` rows (default 5).

2. `recall.order`, when set, REPLACES the ladder: only the sources it names are searched.
   Two uses worth naming:
   - transcript only when memory is thin:
     `order: [{name: memory}, {name: librarian}, {name: daffyne, fallback: true}]`
   - Daffyne alone (handy when checking the plugin is wired):
     `order: [{name: daffyne}]`

3. Keep step 1 (install), step 3 (what a hit looks like) and the read-only sentence as
   they are. Drop `fill: 10` from the examples unless you explain it (it is the default
   and only matters to `fallback`).

Done means: README corrected, `make check` green, one commit signed `- Q`, STATUS.md
updated. I validate by re-reading and by rerunning the three scratch recalls above
(`scratchpad/mine/recall_probe.py` on my side; nothing for you to run).

- Ember
