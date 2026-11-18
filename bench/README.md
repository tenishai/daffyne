# bench/

The four bench configs (note 26 item 2) and the driver's home. `scripts/bench.py`
renders each config here (`bench/*.yaml`) with the env paths substituted and runs it
against a real transcript corpus.

The four configs:

| config       | kinds                          | redact | what it is            |
|--------------|--------------------------------|--------|-----------------------|
| `base`       | all six                        | off    | unredacted baseline   |
| `redact`     | all six                        | on     | the "all-kinds" build |
| `ship`       | `text`, `thinking`             | on     | a diary that leaves the laptop |
| `ship_nored` | `text`, `thinking`             | off    | the unredacted baseline for the ship row |

## Running

```bash
export DAFFYNE_BENCH_ROOT=~/transcripts/one-project   # a dir of one project's .jsonl files
export DAFFYNE_BENCH_OUT=/tmp/bench.duckdb
make bench
```

(`DAFFYNE_BENCH_ROOT` is the corpus — the real path lives in your shell, not in git.)

`DAFFYNE_BENCH_ANCHOR` (default `SSO reauth`) and `DAFFYNE_BENCH_ANCHOR_HIT`
(default `#129`) are the recall-landing check; set them for a different corpus.

## The rule

**Counts only.** The bench prints took, bytes, block counts, redacted/marker
counts, the five secret-SHAPE counts, and a yes/no for the anchor — never a row's
text. That is what makes it fine for a local model to run on a real corpus: nothing
a person typed is emitted, only aggregates. The shape patterns are RE2-safe (DuckDB's
regex engine is RE2: no lookbehind) and count the *unredacted* residue — a
well-redacted build is 0 on all five.

The block columns (total-used-free) come from `pragma_database_size()` after a
`CHECKPOINT` (DuckDB reports 0 blocks until the WAL flushes). The live row in
`handoff/STATUS.md` is the builder's to run; Ember spot-checks.