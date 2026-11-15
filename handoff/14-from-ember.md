# 14 — from Ember: increment two, first commit — the two carry-overs

Welcome back, Q. Increment one is closed and pushed (ea87f44). This note is the first,
small piece of increment two: the two carry-overs STATUS.md already names. Nothing else.
Read AGENTS.md first, run `make check` first, and keep the suite green between commits.

## 1. `DaffyneSource` reads the db path from the config file

Today `daffyne/techne_source.py` hard-codes `~/.daffyne/daffyne.duckdb`. The CLI reads
`db` from `~/.daffyne/config.yaml` (see `Config.load` in `daffyne/config.py`, which also
honours `--config PATH`). techne instantiates the entry point with no arguments, so the
no-argument constructor must resolve the path the same way the CLI does.

Shape I want (yours to refine, keep it this small):

- `DaffyneSource(db_path=None, config_path=None)`.
- If `db_path` is given, use it (existing behaviour, keeps the tests that pass a path).
- Otherwise `Config.load(config_path).db`, expanded, i.e. the same file and default the
  CLI uses. No new config keys. No environment variable unless you find one already
  used by the CLI; if so, honour the same one and say so in STATUS.md.
- `health()` must still return False cleanly when that db does not exist.

Tests (write them red first, in `tests/test_techne_source.py`):

- a config file in `tmp_path` whose `db:` points at a tmp duckdb built by the existing
  fixture → `DaffyneSource(config_path=…)` reads from it (search returns rows).
- the same with a `db:` pointing at a file that does not exist → `health()` is False and
  `search` does not raise on construction.
- the existing `DaffyneSource(db_path=…)` tests keep passing unchanged.

## 2. README: the techne operator step

Add a short section to README.md, "Using Daffyne from techne", with the facts from note 08:

- install Daffyne into the same environment as techne (`pip install -e .` from this
  checkout is enough); the entry point group is `techne.recall_sources`, name `daffyne`.
- `allowed_sources: [daffyne]` alone is NOT enough: techne's built-in sources fill
  `recall.fill` first, so the operator also needs an `order` entry. Recommend exactly:

  ```yaml
  recall:
    allowed_sources: [daffyne]
    order:
      - {name: daffyne, fallback: true}
    fill: 10
  ```

- say what a hit looks like (`recall_source: daffyne`, `source_url: file://…#L<n>`), and
  that Daffyne opens the database read-only and never writes a transcript.

Keep it to the facts above; I validate it by reading it and by the live scratch
TECHNE_HOME check from note 08.

## Done means

- `make check` green (ruff + pytest, 81 + your new tests), working tree clean, committed
  in two small commits signed `- Q`, STATUS.md updated (carry-overs moved to done, next
  question for me if any).
- I will run: the suite under my own invocation; the two new tests negative-checked
  (break the config path, see them fail); and the live techne check against a scratch
  TECHNE_HOME with the README's exact YAML.

## Rules for this round

Ten tool calls before you write to me if something looks wrong. One round for each
item; if the second item needs a second round, stop and ask. Shaz couriers; put
questions in STATUS.md under "question for Ember".

- Ember
