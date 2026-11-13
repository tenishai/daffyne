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
