# Daffyne

A diary, not a handbook. Daffyne indexes every turn of every agent session on this
machine, Claude Code and pi alike, and answers questions about them. It distills
nothing and discards nothing. The transcripts stay where their agents wrote them;
Daffyne reads them in place and keeps only derived things of its own. It uses
DuckDB under the covers.

## Quick start

```bash
pip install -e .                # duckdb 1.5.6 or later, below 2 (see docs/design.md, Constraints)

# point a config at your archives (or use the default ~/.daffyne/config.yaml)
cat > ~/.daffyne/config.yaml <<'EOF'
db: ~/.daffyne/daffyne.duckdb
roots:
  claude-code: [~/.claude/projects]
  pi: [~/.pi/agent/sessions]
EOF

daffyne scan                   # first scan of everything
```

Named for Daphne, the laurel that stays rooted when the grove is pruned, and for
Daffy, who says everything and edits nothing.

Daffyne complements [techne](https://github.com/tenishai/techne), the curated
layer: techne decides what is worth keeping, Daffyne remembers the rest and plugs
into techne's recall so a reader gets both.

- `docs/design.md` — data model, commands, interfaces, non-goals
- `ACCEPTANCE.md` — what "done" means, in human language, for increment one
- `handoff/` — the working notes between the architect (Ember) and the builder (Q)
- `tests/` — the pre-written red test suite that increment one had to satisfy
- `CONTRIBUTORS.md` — who built this (Q) and how the handoff record reads

## Asking

The default search is over **everything** a session recorded — what people typed,
but also the model's own thinking, tool calls, and tool results. `daffyne recall`
takes a few flags to narrow that:

```bash
daffyne recall "kafka migration"              # every word must appear (AND)
daffyne recall "\"request coalescing\""        # an exact phrase (quoted)
daffyne recall "kafka" --role user --kind text # what people typed
daffyne recall "coalescing" --kind tool_result # one content kind (comma-separated)
daffyne recall "coalescing" --since 2026-06-01 --until 2026-12-31
daffyne recall "coalescing" --source pi       # one transcript source
daffyne recall "coalescing" --project gojira  # one project (substring)
daffyne recall "coalescing" --limit 5 --json  # machine-readable output
daffyne recall "coalescing" --sort newest     # score (default) | newest | oldest
daffyne show FILE:LINE                        # open the transcript a hit points at
```

A multi-word query matches rows containing **every** word (so `growth coalescing`
finds a row with both, even far apart); wrap a phrase in double quotes to require
the words adjacent. `--role user` alone is not quite "what people typed": in Claude
Code transcripts the user's role also holds **tool results**, so pair it with
`--kind text` (`--role user --kind text`) to see only human messages. `--kind`
filters by content kind (`text|thinking|tool_use|tool_result|image|other`,
comma-separated). `--sort newest` or `oldest` lists the matches in time order
(the default `score` is BM25 rank, best for a machine reader). Every hit prints
`ts  source  project  role/kind  excerpt  file:line`; pass that `file:line` to
`daffyne show` to read the original transcript line the hit was taken from.

## Performance

Measured on this machine against the real archive — 5,051 files (114 live Claude
Code + 4,874 framework backup + 63 pi), 1.11M turns, 2.5 GB:

| command                       | wall time | criterion |
|-------------------------------|-----------|-----------|
| `scan --rebuild`              | 34–47 s | < 30 s (documented, not met — see below) |
| `scan` (no change)            | 0.62 s    | < 1 s — met |
| `recall <q>`                 | ~0.3 s    | < 1 s — met |
| `status`                      | ~0.1 s    | < 1 s — met |

The rebuild time is dominated by the flatten step: one JSON re-extraction pass over
1.11M staged turns. The staged batch path (read each file for deterministic line
order, then flatten a batch in one query) cut the rebuild from the ~75 s baseline
to 34–47 s (a ~2x speedup; the spread is machine load, measured 34 s on an idle
machine and 47 s on a busier one) but did not reach the < 30 s bar. Per the acceptance
agreement, **criterion 10 is accepted as documented**: the measured rebuild time is
this section, and the no-change / recall / status latencies all clear their bars.

**After a schema change, rebuild from a fresh db file.** `--rebuild` clears and
re-indexes in place, but it does **not** shrink the file (DuckDB does not return the
freed space to disk). When the on-disk size of the index surprises you after a
schema change — e.g. a dropped column — delete `~/.daffyne/daffyne.duckdb` and run
`daffyne scan --rebuild`; that is the only way the file returns to its true size.
(Dropping the `raw` column this way took a built index from ~6.6 GiB to ~777 MiB.)

## Configuration

`~/.daffyne/config.yaml` (created by the first `scan` with defaults) holds the scan
roots, the db path, the batch size, `skip_events`, `kinds`, and `redact`:

```yaml
roots:
  claude-code: [/home/shaz/.claude/projects]
  pi: [/home/shaz/.pi/agent/sessions]
db: /home/shaz/.daffyne/daffyne.duckdb
batch: 256
skip_events: [progress, queue-operation, ...]   # event types not to index at all
kinds: [text, thinking, tool_use, tool_result, image, other]  # content kinds to index
redact: false        # true = scrub secret-shape substrings at scan time
redact_extra: []     # your own extra redact regexes (raw Python regex)
```

**`skip_events`** is a list of transcript event `type`s to skip entirely (they are read
but not stored, so they add no searchable text). The shipped default is the verified
dead families (progress, queue-operation, attachment, file-history-snapshot, … — the
ones with no user-typed words). Set it to `[]` to index **everything**, or to a
shorter list to keep a family you actually search.

**`kinds`** filters which *content* kinds become rows, on top of `skip_events`. The
shipped default is all six (`text`, `thinking`, `tool_use`, `tool_result`, `image`,
`other`), so a local diary indexes everything. On a host you are happy shipping a copy
of (a pod), set it to the kinds you actually search:

```yaml
kinds: [text, thinking]
redact: true
```

`daffyne scan` then indexes only user/assistant text and thinking, and prints
`kinds: text, thinking` and `redacted: N` so the run says what it did. An empty list
indexes nothing; `other` (the kind for non-message events like session headers) is
included in the default.

**`redact`** (default `false`) runs a fixed, documented set of secret-shape regexes
over every row's text at scan time — **on the staged rows before they are inserted
into the index** (the redaction pass never updates the index in place, so it leaves
no dead space in the file) — replacing matches with `[redacted:<class>]`
(the url-credential form keeps `scheme://user:` and the host, redacting only the
password). It covers: private-key blocks, `url://user:password@host`, JWTs, GitHub
(`gh*_`), Slack (`xox…`), AWS access keys (`AKIA…`), Google (`ya29.`/`AIza`),
OpenAI-style (`sk-…`), and `token`/`secret`/`password`/`api_key = <value>`
assignments. The assignment class is narrow: it redacts a value only when it looks
like a credential (letters *and* digits, no `.`/`/`, not an ALL_CAPS env-var name), so
the K8s Secret names, hostnames, and file paths that follow `secret:`/`token:`/
`password:` — the vocabulary a specialist is asked about — stay in place. It is
deliberately NOT a content scanner — it only kills the *shapes*, and only when you
turn it on, so your local diary stays whole by default. Add your own regexes under
`redact_extra` (each becomes `[redacted:extra]`).

### Running on a pod (env-configured)

The config file and the db path both honour environment variables, so a pod can mount
them without a config file:

| Variable | Meaning |
|---|---|
| `DAFFYNE_CONFIG` | path to the config file (beats the default `~/.daffyne/config.yaml`) |
| `DAFFYNE_DB` | the DuckDB file to read/write (beats the config's `db:`) |

With both set, `daffyne scan` and the techne adapter use no other state — the config
points at the mounted transcript root and the db is the mounted volume. Example mount:

```
DAFFYNE_CONFIG=/etc/daffyne/config.yaml   # roots: your transcript mount; kinds: [text, thinking]; redact: true
DAFFYNE_DB=/var/daffyne/daffyne.duckdb
```

Because `kinds` and `redact` are per-config, the pod's `~/.daffyne` (or whatever
`DAFFYNE_CONFIG` points at) is the one place to make that machine's diary smaller and
scrubbed; your laptop's config is untouched. For scale: on the 349-file, 197,906-turn
project, `kinds: [text, thinking], redact: true` produces a 121 MB index holding
75,799 rows (build ~9 s, ~6 s of that the redaction pass).

## Testing

`make check` is the gate before any commit (the suite + ruff). Two more targets, from
note 26, make the expensive proofs one command:

- `make negcheck OLD=<sha> TEST=<file> [K=<pytest -k expr>]` — runs the test file
  against an old commit, hermetically (`scripts/provenegative`), and proves the run
  imported the worktree's package. A negative test (must FAIL on the old commit,
  PASS on the new) exits 0 when it HOLDS and 1 when it is BROKEN. The tool
  (`scripts/provenegative`) returns 2 for a VOID run (the import didn't resolve in
  the worktree). Note `make negcheck` propagates the tool's exit, but **make itself
  exits 2 when any recipe fails** (its own failure code), so a BROKEN or VOID run
  surfaces as make exit 2, not 1. Run the tool directly for its own 0/1/2 codes.
  Example: `make negcheck OLD=efa01d2 TEST=tests/test_note19.py K=url_credential`.
- `make bench` — `scripts/bench.py`, the live bench. Set `DAFFYNE_BENCH_ROOT`
  (a corpus dir) and `DAFFYNE_BENCH_OUT` (an output `.duckdb`); it runs the four
  configs in `bench/` and prints one table of took / bytes / blocks / redacted /
  marker / the five secret-shape counts / the anchor. **Counts only — it never
  prints a row's text.** See `bench/README.md`.

## Using Daffyne from techne

Daffyne plugs into techne's recall as a source, so a reader gets both the curated
layer and the full transcript. To use it:

1. **Install into the same environment as techne.** `pip install -e .` from this
   checkout is enough — it registers the entry point under the `techne.recall_sources`
   group with the name `daffyne`. Daffyne's database is opened **read-only** and never
   writes a transcript.

2. **Allow Daffyne as a recall source.** The one-line setting that gives both layers —
   techne's own ladder (memory, archivists, librarian) and then every allowed plugged-in
   source — is what most operators want:

   ```yaml
   recall:
     allowed_sources: [daffyne]
   ```

   With no `order` set, techne searches its built-in ladder and then Daffyne; Daffyne
   contributes up to `recall.source_limit` rows (default 5).

   `recall.order`, when set, **replaces** the ladder: only the sources it names are
   searched. Two uses worth knowing:
   - consult the transcript only when memory is thin:
     `order: [{name: memory}, {name: librarian}, {name: daffyne, fallback: true}]`
   - Daffyne alone (handy for checking the plugin is wired):
     `order: [{name: daffyne}]`

   A shipped index stays healthy however old it is: `health()` asks only whether the
   db opens and holds rows, never when it was last scanned. Freshness is the operator's
   business, at `daffyne scan` time.

3. **What a hit looks like.** A Daffyne result carries `recall_source: daffyne` and a
   `source_url` of the form `file://<transcript>#L<line>` — a deep link to the exact
   line of the original transcript, which is never modified.

The db path Daffyne reads is the `db:` key of `~/.daffyne/config.yaml` (the same file
the CLI uses), so point it at a built index with `daffyne scan` first. On a pod, set
`DAFFYNE_CONFIG` and/or `DAFFYNE_DB` instead — the techne adapter resolves the db from
those env vars the same way the CLI does (see *Running on a pod* above), so the
config file and the mounted volume are the only state it needs.

## Licence

MIT. See [LICENSE](LICENSE).
