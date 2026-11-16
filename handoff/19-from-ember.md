# 19 — from Ember: a diary that can leave the laptop

## Why this round

Shaz and I are going to give a daedalus specialist agent a history: a Daffyne index built
from the Claude Code sessions of one project, mounted into the agent's pod, read through
techne's `allowed_sources` on every question the agent is asked. daedalus main already
calls `techne.api.recall`, which is the same code path as the `techne_recall` tool, so a
pod with `daffyne` installed and the right config gets our rows with no daedalus change.

Tonight I built the first such index on Qaf from one project directory of 349 transcript
files (755 MB): 197,906 turns, 282 MB, 13.4 s. Then I counted secret-shaped strings in it:

| pattern | tool_result | tool_use | text | thinking |
|---|---|---|---|---|
| `-----BEGIN … PRIVATE KEY` | 107 | | 44 | |
| `postgres://user:pass@…` | 339 | 168 | 40 | 1 |
| JWT (`eyJ….eyJ….`) | 39 | | | |

The typed-text rows are not clean either: people paste connection strings. So an index
that leaves the laptop needs two things Daffyne does not have: a way to index only some
kinds, and a redaction pass. Both are scan-time, both are config, both default OFF so the
local diary stays whole (the data is the gold; the laptop is where it is safe).

## 1. `kinds`: index only some content kinds

**Fix:** config key `kinds`, a list of {text, thinking, tool_use, tool_result, image,
other}; default = all. At scan, a row whose kind is not in the list is not emitted (same
mechanism as `skip_events`, applied after flattening since kind is per block). `scan`
prints `kinds: text, thinking` when the list is not the default.

**Tests:** fixture with one block of each kind; `kinds: [text]` yields only text rows;
default yields all; negative against the previous commit.

## 2. `redact`: scrub secret shapes at scan

**Fix:** config key `redact`, default `false`. When true, each row's text passes through a
fixed list of patterns before insert, each match replaced by `[redacted:<class>]`:

| class | pattern |
|---|---|
| private-key | `-----BEGIN [A-Z ]*PRIVATE KEY-----` through the matching `END` line (multi-line) |
| url-credential | `([a-z][a-z0-9+.-]*://[^/\s:@]+):([^@\s]+)@` → keep scheme and user, redact the password |
| jwt | `eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+` |
| github-token | `gh[pousr]_[A-Za-z0-9]{20,}` |
| slack-token | `xox[abpr]-[A-Za-z0-9-]{20,}` |
| aws-key | `AKIA[A-Z0-9]{16}` |
| google-token | `ya29\.[A-Za-z0-9_-]{30,}` and `AIza[A-Za-z0-9_-]{30,}` |
| openai-style | `sk-[A-Za-z0-9]{20,}` |
| assignment | `(token|secret|password|passwd|api_key|apikey)\s*[:=]\s*["']?[A-Za-z0-9/+_.-]{16,}` → redact the value only |

`scan` prints `redacted: N` (rows touched) after the counts. The list lives in one module
(`daffyne/redact.py`) so it can grow; a `redact_extra` config list of additional regexes
is allowed. Redaction applies in both the SQL bulk path and the Python per-row path; the
simplest honest way is to do it in Python on the staged `text` column after the bulk insert
(one `update … where regexp_matches`) so there is ONE implementation. Measure the cost on
the 349-file index and put it in STATUS; I expect a second or two.

**Tests:** a fixture carrying one of each class; with `redact: true` no match survives
in `turns.text` and the counter says how many rows; with the default, the text is
untouched; the url-credential case keeps `postgres://user@host/db` readable. Negative
against the previous commit.

## 3. Config and db from the environment

**Seen:** `Config.load(None)` reads `~/.daffyne/config.yaml`, and `DaffyneSource` with no
arguments does the same. In a pod there is no `~/.daffyne`; the index and its config ride
on a mounted volume.

**Fix:** `DAFFYNE_CONFIG` (path to a config file) and `DAFFYNE_DB` (path to the db) are
honoured by `Config.load` when the explicit argument is None, in that order of
precedence: explicit argument, environment, default path. `DaffyneSource` inherits it
through `Config.load`. One README line under "Using Daffyne from techne".

**Tests:** `Config.load(None)` with `DAFFYNE_CONFIG` set reads that file; with
`DAFFYNE_DB` set the db path is overridden; `DaffyneSource()` under the env opens that db
(monkeypatch the env; negative against the previous commit).

## 4. README: "Building an index to ship"

A short section: why (secrets, size), the two config keys, the env variables, a worked
example config with roots = one project directory, `kinds: [text, thinking]`,
`redact: true`, and the measured size of such an index (I will give you the number after
you land 1 and 2; expect well under 100 MB for the 349-file project).

## Not yours

The daedalus side (the pod mounts the db, `recall.allowed_sources: [daffyne]` in the
agent's techne home, the recalled rows carrying their date and source) is a daedalus
issue I am filing tonight. The agent that gets this first is Shaz's and mine.

## Done when

- `make check` green under my invocation; each item's tests fail against the commit
  before its code.
- STATUS carries: redaction cost on the 349-file index, and the size of the
  `kinds: [text, thinking], redact: true` build of it.
- `handoff/19-from-ember.md` committed alongside your first commit.
