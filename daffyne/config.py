"""Configuration: ~/.daffyne/config.yaml by default, --config PATH to override."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

DEFAULTS = {
    "db": "~/.daffyne/daffyne.duckdb",
    "roots": {
        "claude-code": ["~/.claude/projects"],
        "pi": ["~/.pi/agent/sessions"],
    },
    "excerpt_chars": 300,
    "log_level": "info",
    # event types that emit no row at scan time (they carry no words a person
    # typed). The file is still counted in `files seen`; only the row is skipped.
    # Note 16 item 2; note 17 item 1 expands the default to the verified-dead list
    # (Ember sampled the raw of every kind=other family). Set [] to index
    # everything. Title-bearing events (ai-title, custom-title, summary, pr-link)
    # are NOT skipped — note 17 item 2 reads their title fields.
    "skip_events": [
        "progress", "queue-operation", "attachment", "file-history-snapshot",
        "file-history-delta", "api-request", "api-request-blob",
        "api-request-shape", "atis-latch", "mode", "permission-mode",
        "session-owner", "session", "isolation-latch", "bridge-session",
        "cost-state", "tools-used", "artifact-autoreact-ledger",
        "artifact-comment-monitor", "last-prompt",
    ],
}


@dataclass
class Config:
    db: Path
    roots: dict[str, list[Path]] = field(default_factory=dict)
    excerpt_chars: int = 300
    log_level: str = "info"
    skip_events: list[str] = field(default_factory=lambda: ["progress", "queue-operation"])

    @classmethod
    def load(cls, path: str | Path | None = None) -> Config:
        p = Path(path).expanduser() if path else Path("~/.daffyne/config.yaml").expanduser()
        data: dict = {}
        if p.exists():
            data = yaml.safe_load(p.read_text()) or {}
        merged = {**DEFAULTS, **data}
        db = Path(os.path.expanduser(str(merged["db"])))
        roots = {
            src: [Path(os.path.expanduser(r)) for r in (rs or [])]
            for src, rs in (merged.get("roots") or {}).items()
        }
        return cls(
            db=db,
            roots=roots,
            excerpt_chars=int(merged.get("excerpt_chars", 300)),
            log_level=str(merged.get("log_level", "info")),
            skip_events=list(merged.get("skip_events")
                             if merged.get("skip_events") is not None
                             else DEFAULTS["skip_events"]),
        )

    @classmethod
    def ensure(cls, path: str | Path | None = None) -> Config:
        """Load, creating the default config file on first use (design: first scan)."""
        p = Path(path).expanduser() if path else Path("~/.daffyne/config.yaml").expanduser()
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(yaml.safe_dump(DEFAULTS, sort_keys=False))
        return cls.load(p)
