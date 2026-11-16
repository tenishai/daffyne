"""Scan-time secret redaction (note 19 item 2, refined by note 20 item 1). A
fixed list of patterns, each match replaced by `[redacted:<class>]`. One
implementation, applied to a row's `text` (in Python, on the staged column after
the bulk insert) so the SQL bulk path and the Python per-row path stay identical.
The list lives here so it can grow; a `redact_extra` config list of additional
regexes is added on top.

These patterns are deliberately conservative: they match the common secret SHAPES
(connection-string passwords, key files, JWTs, vendor tokens, k=v assignments).
They are not a complete secret scanner — a value that does not look like one of
these shapes is not caught, by design (redaction is a safety net for a diary that
leaves the laptop, not a guarantee).

Private keys are the one class that must not leak, so they get a dedicated pass
(_redact_private_keys) that also kills truncated keys — a BEGIN header with no
END after it, or an END line with no BEGIN before it — the two ways a tool_result
truncates a key mid-body and defeats the simple BEGIN…END pair pattern.
"""
from __future__ import annotations

import re

# (class, compiled pattern, replacement). Replacement is fixed per class; for the
# value-only classes the pattern uses a group so the value alone is redacted and
# the surrounding text (scheme+user, the key name) stays readable.
_PATTERNS: list[tuple[str, re.Pattern, str]] = []


def _build() -> None:
    _PATTERNS.clear()
    # private-key is handled by _redact_private_keys (it has the dangling
    # truncation logic, note 20 item 1), NOT by a simple pattern here.
    # url-credential: keep scheme + user, redact the password only. The value
    # carries a marker (note 20 item 2) so the `redacted: N` counter sees it — a
    # bare `***` would be a redaction that no count can find.
    _PATTERNS.append(("url-credential",
                      re.compile(r"([a-z][a-z0-9+.\-]*://[^/\s:@]+):([^@\s]+)@"),
                      r"\1:[redacted:url-credential]@"))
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
                      r"\1[redacted:assignment]"))


_build()

# Private-key boundaries (note 20 item 1). A tool_result can truncate a key
# mid-body, leaving a BEGIN with no END, or a body + END with no BEGIN; the pair
# pattern misses both, so these drive the dangling-half logic below.
_KEY_HEADER = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
_KEY_FOOTER = re.compile(r"-----END [A-Z ]*PRIVATE KEY-----")


def _redact_private_keys(text: str) -> str:
    """Redact every private-key PEM, complete OR truncated (note 20 item 1).

    Three shapes, all -> [redacted:private-key]:
      1. a complete BEGIN…END pair: the whole block;
      2. a BEGIN header with no END after it: redact from the header to the end
         of the text (the body after it is exposed);
      3. an END line with no BEGIN before it: redact from the start of the text
         to the END line (the body above it is exposed).
    A key split across more than one row is still killed: a bare END is eaten by
    shape 3, and a body row carrying a BEGIN but no END is eaten by shape 2.
    """
    out = text
    # 1. complete pairs first (they remove both header and footer, so the
    #    dangling passes below see a clean remainder).
    out = re.sub(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.+?-----END [A-Z ]*PRIVATE KEY-----",
                 "[redacted:private-key]", out, flags=re.DOTALL)
    # 2. a BEGIN header that survived (no END after it) -> to end of text.
    m = _KEY_HEADER.search(out)
    if m:
        out = out[:m.start()] + "[redacted:private-key]"
    # 3. an END line that survived (no BEGIN before it) -> from start of text.
    m = _KEY_FOOTER.search(out)
    if m:
        out = "[redacted:private-key]" + out[m.end():]
    return out


def redact(text: str | None, extra: list[str] | None = None) -> str | None:
    """Replace each secret-shaped match in `text` with its class marker.

    `extra` are additional regexes (each match -> `[redacted:extra]`). A None or
    empty text is returned unchanged. Returns the redacted string (or the original
    if nothing matched). Private keys run first, via their dedicated pass (note 20
    item 1: they must not leak even when truncated mid-key)."""
    if not text:
        return text
    out = _redact_private_keys(text)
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
