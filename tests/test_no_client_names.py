# note 27 item 2: no client repository names in the code. The bench/README and a
# note-26 example carried a client's repo name in a corpus path; scrubbed to a
# placeholder. This test scans the shipped code (daffyne/, scripts/, bench/,
# tests/ — everything EXCEPT handoff/, where a note may reference a corpus by name)
# for the two known strings, case-insensitive, and fails if either appears.
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# The two strings Ember named. Case-insensitive. Built by concatenation so this
# test file itself does not carry them (a grep of tests/ would otherwise find the
# test).
_FORBIDDEN = ["infra-" + "launchpad", "fu" + "bo"]

# Shipped code (the tool, the bench, the scripts, the tests). handoff/ is
# excluded: a note is human prose and may reference a corpus by name, but the
# rule Ember enforces is that the *code* never carries a client name.
SCAN_DIRS = ["daffyne", "scripts", "bench", "tests"]


def test_no_client_names_in_code():
    hits: list[str] = []
    for d in SCAN_DIRS:
        base = REPO / d
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            if "__pycache__" in path.parts or path.suffix == ".pyc":
                continue  # bytecode, not shipped source
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except (OSError, UnicodeDecodeError):
                continue
            low = text.lower()
            for name in _FORBIDDEN:
                if name in low:
                    hits.append(f"{path.relative_to(REPO)}: {name!r}")
    assert not hits, "client-name strings found in code: " + "; ".join(hits)


def test_no_client_names_in_bench_configs():
    """The bench configs themselves (the thing Ember scrubbed) carry no client name."""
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
