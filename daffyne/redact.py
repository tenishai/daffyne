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
    # bare `***` would be a redaction that no count can find. The (?<!…) lookbehind
    # makes the scheme matchable only at the START of a run of scheme chars: without
    # it the engine tries an attempt at every position of a long lowercase/digit run
    # (a hex dump, a base64 segment, a minified blob), consumes to the run's end,
    # fails to find ://, and advances one char — quadratic in run length (note 24
    # item 1: a 1,700-char run cost 0.64 s per 500 searches; a 100 KB hex row took
    # 2.5 s; the fix brings it to O(run)). The lookbehind, unlike \b, still redacts
    # foo_postgres://… (an underscore is a word char, so \b would not fire there).
    # One accepted divergence: a digit glued to the scheme (9postgres://u:p@h) is no
    # longer matched — no URL looks like that.
    _PATTERNS.append(("url-credential",
                      re.compile(r"(?<![a-z0-9+.\-])([a-z][a-z0-9+.\-]*://[^/\s:@]+):([^@\s]+)@"),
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
    # assignment is handled by _redact_assignment (note 21 item 1: it must redact
    # only values that look like credentials, not the identifiers that follow
    # `secret:`/`token:`/`password:`) — NOT by a simple pattern here. The vendor
    # token classes above run before it, so a real `ghp_…` after `token:` is still
    # caught by its own class.


_build()

# Private-key boundaries (note 20 item 1). A tool_result can truncate a key
# mid-body, leaving a BEGIN with no END, or a body + END with no BEGIN; the pair
# pattern misses both, so these drive the dangling-half logic below.
_KEY_HEADER = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
_KEY_FOOTER = re.compile(r"-----END [A-Z ]*PRIVATE KEY-----")

# k=v assignment (note 21 item 1): capture key + value, then decide per-match.
_ASSIGN = re.compile(r"((?:token|secret|password|passwd|api_key|apikey)\s*[:=]\s*[\"']?)"
                     r"([A-Za-z0-9/+_.\-]{16,})")
_ALL_CAPS = re.compile(r"^[A-Z][A-Z0-9_]+$")


def _looks_like_credential(value: str) -> bool:
    """True when a value after `token`/`secret`/`password`/`api_key` looks like a
    credential rather than a name (note 21 item 1). The base index showed the old
    blanket rule redacted 5,330 K8s-Secret/hostname/file names for ~1 real token,
    so a value only counts as a credential when it:
      - has at least one digit AND at least one letter (names are all one);
      - contains no `.` or `/` (hostnames, paths, and dotted Secret names);
      - is not ALL_CAPS_WITH_UNDERSCORES (an env var NAME like
        GOJIRA_GITHUB_TOKEN, which the operator may legitimately want to recall).
    """
    if re.search(r"\d", value) is None or re.search(r"[A-Za-z]", value) is None:
        return False
    if "." in value or "/" in value:
        return False
    if _ALL_CAPS.match(value):
        return False
    return True


def _redact_assignment(text: str) -> str:
    """Redact k=v values that look like credentials; leave identifiers in place.
    (note 21 item 1). Runs AFTER the vendor-token patterns, so a real token is
    already gone by the time this sees it."""
    def _sub(m: re.Match) -> str:
        key, value = m.group(1), m.group(2)
        return f"{key}[redacted:assignment]" if _looks_like_credential(value) else m.group(0)
    return _ASSIGN.sub(_sub, text)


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
    # assignment last (note 21 item 1): per-value credential test, after the
    # vendor-token classes have already claimed real tokens.
    if _ASSIGN.search(out):
        out = _redact_assignment(out)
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


def re2safe(pattern: str) -> str:
    """Strip lookbehind/lookahead so a redactor pattern counts under DuckDB's RE2
    engine (which has no lookaround). The lookbehind's job (anchor at a run's
    start) is dropped; the counted residue is the pattern body, which is what
    redaction should have removed."""
    return re.sub(r"\(\?<[!=][^)]*\)", "", pattern)


def shape_patterns() -> dict[str, str]:
    r"""The five leak-signal (residue) patterns, DERIVED from the redactor so a leak
    check can't drift from it. A residue pattern must NEVER match the redactor's own
    output (note 27 item 1): the url-credential value slot is `[^@\s]+`, which matches
    the marker `[redacted:url-credential]`, so the derived residue excludes `[` from
    the value class (`[^@\s\[]+`) — a well-redacted build is then 0 on every column.
    The five: private-key header/footer + the redactor's own three shape classes
    (url-credential, jwt, github-token)."""
    by_class = {c: re2safe(p.pattern) for c, p, _ in _PATTERNS}
    shapes = {
        "priv-key-header": _KEY_HEADER.pattern,
        "priv-key-footer": _KEY_FOOTER.pattern,
        "url-credential": by_class.get("url-credential", r"[a-z][a-z0-9+.\-]*://[^/\s:@]+:[^@\s]+@"),
        "jwt": by_class.get("jwt", r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+"),
        "github-token": by_class.get("github-token", r"gh[pousr]_[A-Za-z0-9]{20,}"),
    }
    # The one substitution that keeps a residue from counting the redaction marker:
    # the url-credential VALUE class (`[^@\s]+`) matches `[redacted:url-credential]`,
    # so exclude `[` from it. The class appears once (inside the password group), so
    # replace its first occurrence.
    shapes["url-credential"] = shapes["url-credential"].replace(r"[^@\s]+", r"[^@\s\[]+", 1)
    return shapes


def shape_sample(shape: str) -> str:
    """A synthetic sample that matches one shape (for the redactor-output guard
    test, note 27 item 1) — not a real secret, so it is fine to keep in git."""
    return {
        "priv-key-header": "-----BEGIN RSA PRIVATE KEY-----",
        "priv-key-footer": "-----END RSA PRIVATE KEY-----",
        "url-credential": "postgres://user:secret@host/db",
        "jwt": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0."
                "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
        "github-token": "ghp_" + "a1B2c3D4e5F6g7H8i9J0",
    }[shape]
