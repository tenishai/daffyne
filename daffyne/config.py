# Configuration: ~/.daffyne/config.yaml by default, --config PATH to override.
# When the explicit argument is None, DAFFYNE_CONFIG (a path to a config file)
# and DAFFYNE_DB (a path to the db) are honoured, in that order of precedence:
# explicit argument > environment > default path (note 19 item 3). A pod mounts
# the index + its config on a volume and points the env vars at them.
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
    # note 19 item 1: which content kinds to index. Default = all six (index
    # everything). A row whose kind is not in the list is not emitted (applied
    # after flattening, since kind is per block). Set [text, thinking] for a
    # diary that leaves the laptop. The six kinds:
    "kinds": ["text", "thinking", "tool_use", "tool_result", "image", "other"],
    # note 19 item 2: scrub secret shapes at scan. Default OFF so the local
    # diary stays whole. When true, each row's text is passed through a fixed
    # list of patterns (daffyne/redact.py) before insert.
    "redact": False,
    # extra regexes to redact (each match -> [redacted:extra]); added to the
    # fixed list. Only applied when redact: true.
    "redact_extra": [],
}


@dataclass
class Config:
    db: Path
    roots: dict[str, list[Path]] = field(default_factory=dict)
    excerpt_chars: int = 300
    log_level: str = "info"
    skip_events: list[str] = field(default_factory=lambda: ["progress", "queue-operation"])
    kinds: list[str] = field(default_factory=lambda: ["text", "thinking", "tool_use",
                                                      "tool_result", "image", "other"])
    redact: bool = False
    redact_extra: list[str] = field(default_factory=list)

    @classmethod
    def _config_path(cls, path: str | Path | None) -> Path:
        """Resolve the config file path: explicit arg > $DAFFYNE_CONFIG > default.
        (note 19 item 3)"""
        if path:
            return Path(path).expanduser()
        env = os.environ.get("DAFFYNE_CONFIG")
        if env:
            return Path(env).expanduser()
        return Path("~/.daffyne/config.yaml").expanduser()

    @classmethod
    def load(cls, path: str | Path | None = None) -> Config:
        p = cls._config_path(path)
        data: dict = {}
        if p.exists():
            data = yaml.safe_load(p.read_text()) or {}
        merged = {**DEFAULTS, **data}
        # DAFFYNE_DB overrides the db path (note 19 item 3); explicit arg is
        # covered by the config file, so env wins only over the file's value.
        db_env = os.environ.get("DAFFYNE_DB")
        db_raw = db_env if db_env else str(merged["db"])
        db = Path(os.path.expanduser(db_raw))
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
            kinds=list(merged.get("kinds") if merged.get("kinds") is not None
                       else DEFAULTS["kinds"]),
            redact=bool(merged.get("redact", False)),
            redact_extra=list(merged.get("redact_extra") or []),
        )

    @classmethod
    def ensure(cls, path: str | Path | None = None) -> Config:
        """Load, creating the default config file on first use (design: first scan)."""
        p = cls._config_path(path)
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(yaml.safe_dump(DEFAULTS, sort_keys=False))
        return cls.load(p)
