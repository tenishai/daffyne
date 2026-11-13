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
