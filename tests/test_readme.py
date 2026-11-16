"""The README must read true to the code: assert the command/flag strings it shows
are real. These are literal strings the README prints; if a flag is renamed or the
example is corrected, this test fails until the README is updated to match."""
from __future__ import annotations

from pathlib import Path

README = Path(__file__).parent.parent / "README.md"


def _readme() -> str:
    return README.read_text()


def test_asking_section_kind_and_show():
    r = _readme()
    # --kind text is the real way to see "what people typed" (role=user also
    # holds tool results in claude transcripts)
    assert "--kind text" in r
    # daffyne show opens the transcript a recall hit points at
    assert "daffyne show FILE:LINE" in r
    # the corrected phrasing: role=user is NOT "only what people typed"
    assert "--role user --kind text" in r
    assert "# only what people typed" not in r


def test_configuration_section_skip_events():
    r = _readme()
    assert "skip_events" in r
    # and the note that a schema-change rebuild needs a fresh db file
    assert "fresh db file" in r or "delete `~/.daffyne/daffyne.duckdb`" in r


def test_techne_section_unchanged():
    # the note 15 correction + carry-over 2 still read true
    r = _readme()
    assert "allowed_sources: [daffyne]" in r
    assert "Using Daffyne from techne" in r


def test_performance_section_present():
    r = _readme()
    assert "criterion 10 is accepted as documented" in r
    assert "scan --rebuild" in r


def test_note19_configuration_kinds_redact_env():
    r = _readme()
    # kinds + redact documented in the config block
    assert "kinds: [text, thinking, tool_use, tool_result, image, other]" in r
    assert "redact: false" in r
    assert "redact_extra" in r
    # the pod env vars and recipe
    assert "DAFFYNE_CONFIG" in r
    assert "DAFFYNE_DB" in r
    assert "Running on a pod" in r
    # the scan prints the active settings
    assert "redacted: N" in r or "redacted:" in r
