# daffyne — the two commands that gate every commit
PY ?= .venv/bin/python

check: ## tests + lint, the gate before any commit
	$(PY) -m pytest tests/ -q
	$(PY) -m ruff check daffyne tests

dev: ## create the venv with the dev extras
	uv venv .venv --python 3.12 && uv pip install --python $(PY) -e '.[dev]'

.PHONY: check dev
