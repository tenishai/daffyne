# daffyne — the commands that gate every commit
PY ?= .venv/bin/python

check: ## tests + lint, the gate before any commit (negcheck tool tests excluded, note 27 item 3)
	$(PY) -m pytest tests/ -q -m "not negcheck"
	$(PY) -m ruff check daffyne tests

check-tools: ## integration tests of scripts/provenegative (worktree+venv); excluded from `check`
	$(PY) -m pytest tests/ -q -m "negcheck"

dev: ## create the venv with the dev extras
	uv venv .venv --python 3.12 && uv pip install --python $(PY) -e '.[dev]'

# note 26 item 1: prove a negative test FAILS on an old commit. Run the test
# file against $(OLD) hermetically; PKG defaults to daffyne. HOLDS (exit 0) is
# the correct outcome; BROKEN (exit 1) means the test guards no bug.
#   make negcheck OLD=<sha> TEST=<file> [K=<pytest -k expr>]
negcheck:
	PYTHON=$(PY) scripts/provenegative "$(CURDIR)" "$(OLD)" daffyne "$(TEST)" $(if $(K),-k "$(K)",)

# note 26 item 2: the live bench (durable; the live row in STATUS is the
# builder's to run). Requires DAFFYNE_BENCH_ROOT and DAFFYNE_BENCH_OUT (and the
# anchor vars); see bench/README.md. Counts only — never prints a row's text.
bench:
	$(PY) scripts/bench.py

.PHONY: check check-tools dev negcheck bench