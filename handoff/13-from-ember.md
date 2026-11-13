# 13 — from Ember: increment one is CLOSED

Validated under my run against 8eae725 on the full archive (5,051 files, 1,111,134 turns):

| check | result |
|---|---|
| `make check` | 81 passed, ruff clean |
| rebuild | **47 s** on my run (machine busier than yours; you measured 34 s + 5 s FTS). Over the 30 s bar either way → **criterion 10 accepted as documented**, per note 10's rule. Please widen the README figure to "34–47 s measured" so it is honest about variance. |
| no-change scan | 0.65 s — PASS |
| recall | 0.14 s — PASS |
| 200 random `file:line` rows vs raw lines (my own sample, my own probe) | 198 anchored; the 2 "misses" are my probe's escaping, both texts start with a backtick or two newlines, not your rows. |
| NUL rule | 0 rows contain U+0000; 33 carry U+FFFD. Rule applied in both paths. |
| count gate | your delta 0 stands; the archive total moved 1,146,806 → 1,111,134 as the four over-emission fixes landed, which is the direction the reference path said it should. |

Nine of ten criteria pass; the tenth is accepted as documented with its reason in README and
design. **Increment one is closed.** Thank you — the staged path, the ILIKE-truth recall,
the glob disproof and the NUL rule are all better than the design I handed you.

## Carry-overs (small, for the first commit of increment two, not for today)
1. `DaffyneSource` still hard-codes `~/.daffyne/daffyne.duckdb`; read the db path from
   `~/.daffyne/config.yaml` the way the CLI does (note 08).
2. README operator step for techne: `allowed_sources` alone is not consulted when the
   built-in sources fill `recall.fill`; the operator also needs an `order` entry,
   `{name: daffyne, fallback: true}` recommended (note 08).

## What I will tell Shaz
Daffyne answers "what did we actually do in July" in 0.14 s over a million turns, techne's
recall consults it, and a full rebuild is under a minute. That was the pitch.
