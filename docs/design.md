# Daffyne — design, increment one

Status: PROPOSED 2026-11-11 (Ember, architect). Builder: Q. Approver: Shaz.

## The one idea

The JSONL transcripts are the system of record. Daffyne never writes to them, never
copies them, never moves them. It keeps a small DuckDB file of **derived** data that can
be rebuilt from the transcripts at any time. If `~/.daffyne` is deleted, nothing is lost.

## Sources (increment one)

| source | files | per-line shape |
|---|---|---|
| `claude-code` | `~/.claude/projects/**/*.jsonl` (recursive: subagent transcripts live in subfolders) | `{type, uuid, parentUuid, sessionId, timestamp, cwd, gitBranch, message:{role, content}}` for `type in (user, assistant, system)`; `content` is a string or a list of blocks `{type: text|thinking|tool_use|tool_result|image, ...}`. Other `type`s (attachment, api-request-blob, ai-title, …) are indexed as `kind=other` with their `type` kept, so nothing is dropped. |
| `pi` | `~/.pi/agent/sessions/**/*.jsonl` | first line `{type:"session", id, timestamp, cwd, version}`; then `{type: message|model_change|thinking_level_change, id, parentId, timestamp, message:{role, content:[blocks]}}` |

Roots are configuration, not constants (`~/.daffyne/config.yaml`, below).

## Data model (DuckDB, `~/.daffyne/daffyne.duckdb`)

```sql
create table turns (
  turn_id     bigint,            -- surrogate, stable within a scan
  source      varchar,           -- 'claude-code' | 'pi'
  file        varchar,           -- absolute path of the transcript
  line        integer,           -- 1-based line in that file (the provenance a reader follows)
  session_id  varchar,
  project     varchar,           -- claude-code: event.cwd; pi: the session header's cwd
  ts          timestamp,         -- parsed from the event timestamp (UTC)
  role        varchar,           -- user | assistant | system | null for non-message events
  kind        varchar,           -- text | thinking | tool_use | tool_result | image | other
  tool_name   varchar,           -- for tool_use (the tool) and tool_result (resolved via tool_use_id when cheap, else null)
  text        varchar,           -- the human-readable flattening (below); what search runs on
  event_type  varchar            -- the raw `type` field, kept for kind=other
);
create table indexed_files (
  file varchar primary key, source varchar, mtime double, size bigint, lines integer, scanned_at timestamp
);
```

One transcript line with a list of N content blocks becomes N rows in `turns`, same
`line`, different `kind`. A string `content` becomes one row of `kind=text`.

**Flattening (`text`)**: `text`/`thinking` → the text; `tool_use` → `"<name> " + compact
JSON of input`; `tool_result` → the result's text (string, or the text blocks joined);
`image` → `"[image]"`; `other` → the raw line's `type` plus any `title`/`prompt`/`content`
string fields found at the top level, else empty.

**Full-text index**: DuckDB `fts` extension over `turns(text)`, english stemmer,
rebuilt after every scan that changed anything (FTS indexes in DuckDB are not
incremental; rebuilding over ~100k rows is seconds). Ranking: BM25 from the extension.

**Incremental scan**: a file is re-read only when its `(mtime, size)` differs from
`indexed_files`; a grown file (same path, larger size, same leading bytes assumed)
has its rows beyond the old `lines` appended; a shrunk or rewritten file is re-indexed
whole. `--rebuild` drops everything and starts over. Appends are indexed per file
(tail-only); full (re)indexes are batched: read each file with the cheap, order-safe
single-file `read_json_auto` (line numbers assigned per file via `row_number() over ()`),
stage the `(file, ln, ev)` rows, then flatten a batch in one query.

**No `raw` column** (note 17): the `turns` table deliberately does not store the whole
line. The transcript file is the source of truth and is right there — every row already
names its `file` and `line`, and `daffyne show FILE:LINE` opens that line and prints its
JSON. Storing a copy of each line in the db was redundant weight (and a second, derived
copy that could drift from the file); the anchor plus a one-line reader is the better
deal. The trade-off: the db is no longer self-contained for a row's full bytes —
`show` needs the transcript on disk (it will be; Daffyne is local and read-only over it).

**Why not a multi-file glob read**: the obvious batch optimization —
`read_json(glob, filename=true)` with `row_number() over (partition by filename)` —
is **non-deterministic**. Measured on 300 real files, 221 came back with lines out of
order, so line numbers would be misassigned silently. The per-file read is the only
method proven to preserve within-file order; it is kept, and only the (expensive)
flatten is amortized across a batch. This is the difference between P1 (staged batch,
~34 s rebuild) and the rejected glob batch (~0 s but wrong line numbers).

## Commands (`daffyne`)

| command | does |
|---|---|
| `daffyne scan [--rebuild]` | index new/changed transcripts under the configured roots; prints files seen / changed / turns added |
| `daffyne recall QUERY [--since DATE] [--until DATE] [--source S] [--role R] [--project SUBSTR] [--kind K] [--limit N] [--json] [--sort score|newest|oldest]` | search over `text`; one line per hit: `ts  source  project  role/kind  excerpt  file:line` (the excerpt is whitespace-collapsed so a hit stays on one line). `--kind` filters by content kind (comma-separated); `--sort` orders by BM25 score (default), newest, or oldest. `--json` emits the rows. |
| `daffyne show FILE:LINE` | open the transcript a recall row points at and print that line's JSON — the anchor, one command away (the `turns` table no longer carries a `raw` column; see below). Exit 2 if the file or line is missing. |
| `daffyne sql "SELECT …"` | run a read-only query against the db; anything that is not a single SELECT/WITH is refused before it runs |
| `daffyne status` | roots, db path, files indexed, turns, last scan, FTS freshness |

Exit codes: 0 ok, 1 error, 2 refused (bad SQL, missing db).

## Interfaces

**MCP server** (`daffyne mcp`, stdio): tools `daffyne_recall(query, since?, until?, source?, limit?)`
and `daffyne_sql(select)`, same semantics as the CLI. Registered in Claude Code with
`claude mcp add` and in pi through pi-mcp-adapter. Read-only by construction: the
server opens the db `read_only=True`.

**techne recall source** (entry point group `techne.recall_sources`, name `daffyne`):

```python
class DaffyneSource:            # implements techne.core.recall_sources.RecallSource
    name = "daffyne"
    escalation = False          # experience, not reference material
    def search(self, topic: str, limit: int) -> list[dict]:
        # rows: {"content": excerpt, "source_url": f"file://{file}#L{line}", "ts": ..., "source": ..., "project": ...}
    def health(self) -> bool:   # db exists, opens read-only, last scan < 7 days
```

The operator allows it with `recall.allowed_sources: [daffyne]` and places it with
`recall.order` (recommended `fallback: true` behind techne's own memory, so the diary
speaks when the handbook is thin). Nothing in techne changes.

## Configuration (`~/.daffyne/config.yaml`, created by the first `scan` with defaults)

```yaml
db: ~/.daffyne/daffyne.duckdb
roots:
  claude-code: [~/.claude/projects]
  pi: [~/.pi/agent/sessions]
excerpt_chars: 300
log_level: info          # debug logs every file decision in scan
```

## Non-goals for increment one

Embeddings or any model in the loop; any write to a transcript; dedup or distillation;
a techne sink; a daemon (a hook can call `daffyne scan`; that is a one-line follow-up);
multi-machine merge (spark's transcripts come later as a third root).

## Constraints

**DuckDB version:** `duckdb>=1.5.6,<2` in `pyproject.toml`. duckdb 2.0.0's fts
extension is mid-migration (landed 2026-11-12) and cannot create an index; 1.5.6's fts
works. The first pin was 1.2.2, which has no Python 3.14 wheel. The fts extension is
stored per duckdb version, so a machine moving to a new duckdb needs `INSTALL fts` run
once by hand, or recall falls back to `ILIKE`. Revisit when a 2.x fts release creates an index in a fresh venv with
no network.

**FTS loading:** Daffyne only ever `LOAD fts`; it never `INSTALL`s at runtime (a
network fetch at first run would break offline use). If `LOAD` fails, recall falls
back to `ILIKE` and `status` reports `fts: off (reason)`. See handoff/04-from-ember.md.

Python 3.12, `uv`, runtime deps **duckdb + pyyaml** only; `mcp` as an optional extra for
the server; techne as an optional extra for the plugin (import inside the class, so
Daffyne installs without techne). pytest beside the code, ruff, `make check`. Tests use
synthetic transcripts in `tests/fixtures/`, never real ones. MIT, like its siblings.
No employer names anywhere in the repo. Commits signed off (`git commit -s`).

## Performance bar

The real archive here is ~174 files / ~65k events. `scan --rebuild` under 30 s,
incremental `scan` with nothing changed under 1 s, `recall` under 1 s. Measured with
`time`, recorded in the handoff.
