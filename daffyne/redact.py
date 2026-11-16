"""Scan-time secret redaction (note 19 item 2). A fixed list of patterns, each
match replaced by `[redacted:<class>]`. One implementation, applied to a row's
`text` (in Python, on the staged column after the bulk insert) so the SQL bulk
path and the Python per-row path stay identical. The list lives here so it can
grow; a `redact_extra` config list of additional regexes is added on top.

These patterns are deliberately conservative: they match the common secret SHAPES
(connection-string passwords, key files, JWTs, vendor tokens, k=v assignments).
They are not a complete secret scanner — a value that does not look like one of
these shapes is not caught, by design (redaction is a safety net for a diary that
leaves the laptop, not a guarantee).
"""
from __future__ import annotations

import re

# (class, compiled pattern, replacement). Replacement is fixed per class; for the
# value-only classes the pattern uses a group so the value alone is redacted and
# the surrounding text (scheme+user, the key name) stays readable.
_PATTERNS: list[tuple[str, re.Pattern, str]] = []


def _build() -> None:
    _PATTERNS.clear()
    # private-key: the whole PEM block (multi-line). Keep nothing of the body.
    _PATTERNS.append(("private-key",
                      re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.+?"
                                 r"-----END [A-Z ]*PRIVATE KEY-----",
                      re.DOTALL),
                      "[redacted:private-key]"))
    # url-credential: keep scheme + user, redact the password only.
    _PATTERNS.append(("url-credential",
                      re.compile(r"([a-z][a-z0-9+.\-]*://[^/\s:@]+):([^@\s]+)@"),
                      r"\1:***@"))
    # jwt
    _PATTERNS.append(("jwt",
                      re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+"),
                      "[redacted:jwt]"))
    # vendor tokens
    _PATTERNS.append(("github-token",
                      re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
                      "[redacted:github-token]"))
    _PATTERNS.append(("slack-token",
                      re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
                      "[redacted:slack-token]"))
    _PATTERNS.append(("aws-key",
                      re.compile(r"AKIA[A-Z0-9]{16}"),
                      "[redacted:aws-key]"))
    _PATTERNS.append(("google-token",
                      re.compile(r"(?:ya29|AIza)[A-Za-z0-9_\-.]{20,}"),
                      "[redacted:google-token]"))
    _PATTERNS.append(("openai-style",
                      re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
                      "[redacted:openai-style]"))
    # k=v assignment: redact the value only, keep the key name and the `=`.
    _PATTERNS.append(("assignment",
                      re.compile(r"((?:token|secret|password|passwd|api_key|apikey)\s*[:=]\s*[\"']?)"
                                 r"([A-Za-z0-9/+_.\-]{16,})"),
                      r"\1***"))


_build()


def redact(text: str | None, extra: list[str] | None = None) -> str | None:
    """Replace each secret-shaped match in `text` with its class marker.

    `extra` are additional regexes (each match -> `[redacted:extra]`). A None or
    empty text is returned unchanged. Returns the redacted string (or the original
    if nothing matched)."""
    if not text:
        return text
    out = text
    for _cls, pat, repl in _PATTERNS:
        if pat.search(out):
            out = pat.sub(repl, out)
    for ex in (extra or []):
        try:
            pat = re.compile(ex)
        except re.error:
            continue  # a bad user regex is ignored, not fatal
        if pat.search(out):
            out = pat.sub("[redacted:extra]", out)
    return out


def count_touched(text: str, new: str) -> bool:
    """True if redaction changed the text (for the `redacted: N` counter)."""
    return text != new
