# Daffyne

A diary, not a handbook. Daffyne indexes every turn of every agent session on this
machine, Claude Code and pi alike, and answers questions about them. It distills
nothing and discards nothing. The transcripts stay where their agents wrote them;
Daffyne reads them in place and keeps only derived things of its own. It uses
DuckDB under the covers.

## Quick start

```bash
pip install -e .                # pins duckdb==1.2.2 (see handoff/04-from-ember.md)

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
daffyne recall "kafka" --role user            # only what people typed
daffyne recall "coalescing" --since 2026-06-01 --until 2026-12-31
daffyne recall "coalescing" --source pi       # one transcript source
daffyne recall "coalescing" --project gojira  # one project (substring)
daffyne recall "coalescing" --limit 5 --json  # machine-readable output
daffyne recall "coalescing" --sort newest     # score (default) | newest | oldest
```

A multi-word query matches rows containing **every** word (so `growth coalescing`
finds a row with both, even far apart); wrap a phrase in double quotes to require
the words adjacent. `--role user` is the usual way to see only what people typed,
since the default includes the model's thinking and tool traffic. `--sort newest`
or `oldest` lists the matches in time order (the default `score` is BM25 rank,
best for a machine reader).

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

3. **What a hit looks like.** A Daffyne result carries `recall_source: daffyne` and a
   `source_url` of the form `file://<transcript>#L<line>` — a deep link to the exact
   line of the original transcript, which is never modified.

The db path Daffyne reads is the `db:` key of `~/.daffyne/config.yaml` (the same file
the CLI uses), so point it at a built index with `daffyne scan` first.
