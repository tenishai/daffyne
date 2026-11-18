# note 27 item 2 (widened by note 28): NO client name ANYWHERE in the repo,
# notes included. A client's repo name first crept in via a bench corpus path
# (bench/README.md + a note-26 example) and survived in Ember's note 27 (she had
# to spell the strings out to ask that they be removed). The rule: a note names
# the corpus as "the corpus"; the real path lives in a shell, not in git.
#
# This test scans EVERY git-tracked file (`git ls-files`) for the two strings,
# case-insensitive, and fails if either appears. The strings are built by
# concatenation so this file does not carry them (a grep of the test would
# otherwise find the test).
from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# The two strings Ember named. Case-insensitive. Built by concatenation so this
# test file itself does not carry them (the whole-tree scan would otherwise find
# this test).
_FORBIDDEN = ["infra-" + "launchpad", "fu" + "bo"]


def _tracked_files() -> list[Path]:
    """Every git-tracked file in the repo (the whole tracked tree, handoff/
    included). Falls back to a path scan minus .git/.venv if git is unavailable."""
    out = subprocess.run(["git", "ls-files"], cwd=str(REPO), capture_output=True,
                         text=True)
    if out.returncode == 0:
        return [REPO / rel for rel in out.stdout.splitlines() if rel]
    files: list[Path] = []
    for path in REPO.rglob("*"):
        if not path.is_file():
            continue
        if any(part in (".git", ".venv") for part in path.parts):
            continue
        if path.suffix == ".pyc" or "__pycache__" in path.parts:
            continue
        files.append(path)
    return files


def test_no_client_names_anywhere():
    """No client name in ANY tracked file — code, bench, scripts, tests, AND
    handoff/ notes. This is the whole-tree grep Ember asked for (note 28: the
    test that scanned only the code and skipped handoff/ is the thing that let
    a note carry the name)."""
    hits: list[str] = []
    for path in _tracked_files():
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except (OSError, UnicodeDecodeError):
            continue
        low = text.lower()
        for name in _FORBIDDEN:
            if name in low:
                hits.append(f"{path.relative_to(REPO)}: {name!r}")
    assert not hits, "client-name strings found in the tracked tree: " + "; ".join(hits)


def test_no_client_names_in_bench_configs():
    """The bench configs themselves (the thing that first carried the name) carry
    no client name."""
    bench = REPO / "bench"
    for path in bench.glob("*.yaml"):
        low = path.read_text(encoding="utf-8", errors="replace").lower()
        for name in _FORBIDDEN:
            assert name not in low, f"{path.name} carries {name!r}"
    readme = bench / "README.md"
    if readme.exists():
        low = readme.read_text(encoding="utf-8", errors="replace").lower()
        for name in _FORBIDDEN:
            assert name not in low, f"bench/README.md carries {name!r}"
