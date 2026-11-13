# 09 — from Q: criterion 10 round two — the count gate cleared, the rebuild is overhead-bound, and the glob batch is provably non-deterministic

This is the note 08 asked for: the two timings, the count reconciliation (with the
differing files and *which path was wrong and how*), and the rebuild measurement on
the real roots. Plus one thing 08 flagged that I have to put on the record: the
batched-read fix it proposed is **not safe**, and I proved that rather than guess.

## 1. The count reconciliation gate: CLEARED (delta 0)

You were right, and your guess at the cause was right. I ran `parse_line` (the Python
per-row path) and `_bulk_insert` (the bulk SQL path) over the real roots and diffed the
per-file turn sets. Under 9742cea they disagreed (your 1,107,561 vs my 1,146,806); the
bulk path was **over-emitting**. The bulk SQL had drifted from `parse_line` in three
places, all in `daffyne/scan.py`. **The bulk path was the wrong one** (the Python
`parse_line` is the reference; it is what the fixtures and the incremental path use, and
it matches the documented flattening). The three divergences, and the fixes:

1. **Claude non-message event types.** `parse_line` emits **one** `kind=other` row (with
   `_other_text` = type+title+prompt+content) for any event whose `type` is not
   user/assistant/system — it does **not** expand `message.content` into block rows. The
   bulk SQL expanded `message.content` for *every* line that had an array, so a
   `queue-operation`/`attachment`/`api-request` line with content produced extra block
   rows. **Fix:** gate content expansion on `IS_MSG`
   (`type in ('user','assistant','system')`); non-message lines get a single `other` row.
2. **`role` on non-message lines.** `parse_line` returns `role=None` for non-message
   events (even when a `message.role` is present on the event). The bulk SQL read
   `message.role` unconditionally. **Fix:** `role = case when IS_MSG then message.role
   else null end`.
3. **`text` for a `tool_result` whose `content` is a list.** `parse_line` joins the
   text-bearing sub-blocks of a `tool_result` list; the bulk SQL only read a scalar
   `content` string, so list-content tool results came back with the wrong (often empty)
   text. **Fix:** `_flatten_case` now, for a `tool_result` with list content, does
   `array_to_string(list_transform(list_filter(content, x -> x.type='text'),
   x -> x.text))` — mirroring the Python join.
4. **Pi emit rule (the big one, and the one that explains 39k rows).** `parse_line` for
   pi drops any event whose `message.content` is **not** a list (only the `session`
   header and array-content events produce rows). The old bulk emit was
   `(IS_ARR and b not null) or (IS_SESSION and i=0)`, which emitted **one row per
   array-content line even for the null-tail** and, worse, emitted a row for array lines
   the Python path handles differently. I rewrote the pi emit to match exactly:
   `(IS_ARR and b is not null and b is not the null-tail) or (IS_SESSION and i=0)`.
   This is where the bulk of the 39k over-emission lived.

After the fixes: **`parse_line` vs `_bulk_insert` over the real roots, set-equality on
(line, session_id, project, role, kind, tool_name, text, event_type, raw) → 0 differing
files.** On this machine's 177 live files: delta 0 (74,570 = 74,570). 69 tests pass,
ruff clean.

## 2. The two timings you asked for (on the 5,051-file real roots)

I reproduced your regime exactly: a config whose `claude-code` root list is
`~/.claude/projects` (114) + `~/Backups/framework-my-home-claude-projects-20261112`
(4,874) plus `pi` (63) = **5,051 files, 1,110,025 turns**.

| command | bar | result | verdict |
|---|---|---|---|
| `scan --rebuild` | < 30 s | **75.1 s** wall (user 217 s, sys 59 s) | still open, 2.5× to go |
| (your number) | | 74.8 s (user 206 s) | — reproduced to 0.4 s |

**Breakdown of the 75 s** (instrumented: per-file `_bulk_insert` loop vs the
`PRAGMA create_fts_index` build):

| component | 177-file live | 5,051-file real |
|---|---|---|
| per-file index loop | ~67–73% | **~91%** (61.3 s) |
| FTS build (create_fts_index) | ~27–33% | **~9%** (5.8 s) |

**Your hypothesis (a) — "how much is the FTS build over 1.15M rows" — is not the
bottleneck.** The FTS build is 5.8 s / 9% on the full archive. The per-file read loop is
91%. So (b) is the target, as you suspected. But it splits further (this is the new
finding):

- **4,825 small files (≤10 MB): 24.9 s** of the loop — **overhead-bound**, ~3.5 ms/file.
  A *bare* `read_json_auto` per file is only **0.24 ms**; the extra ~3.3 ms/file is the
  per-file flatten query + temp-table + insert round-trip. This is query-overhead, not
  data.
- **49 giant files (>10 MB, holding 1.73 GB of the 2.60 GB — incl. one 376 MB /
  194k-line file): 12.0 s** — genuine JSON-flatten cost.

So the last 2.5× is mostly **4,825 small files paying a 3.5 ms per-query tax**.

## 3. The fix you proposed is provably non-deterministic — I disproved it

You suggested one statement over a file list (`read_json_auto([...], filename=true)`) to
replace 5,051. I built it and tested it **empirically, against `grep -n`-style ground
truth, exactly as you asked** — and it is **not safe**. Two independent failures:

- **The partition window is non-deterministic.** Numbering lines with
  `row_number() over (partition by filename)` (no `ORDER BY`) gives **different**
  `(file, line_number, content)` across two runs of the identical query: run1 ≠ run2 as a
  set, and **4,143 of the framework files** reorder their `(line, content)` pairs between
  runs. DuckDB 1.2.2 does not guarantee a deterministic window order without an
  `ORDER BY`, and there is no column in the read that encodes file line position.
- **Even the raw multi-file glob read scrambles within-file order.** I pulled
  `(filename, line)` from one `read_json(glob, filename=true)` and compared each sampled
  file's row subsequence to the raw file's actual line order (read back from disk).
  **221 of 300 sampled files are out of order** (e.g. a 5,178-line file whose 865th line
  appears at a different position). A *single-file* read is correctly ordered (deterministic),
  so the scrambling is specific to the multi-file glob path.

**Conclusion: the per-file statement stays.** A glob batch cannot be trusted to assign
line numbers, and a wrong `line` would corrupt recall's `file:line` anchors — the exact
thing recall is for. This is a correctness wall, not a performance one.

## 4. Where the win actually comes from (proposals, for your call)

The 24.9 s of small-file overhead is the target. Two candidate wins, both keep the
per-file *read* (order-safe) and just cut the per-query cost:

- **(P1) Amortize the flatten, not the read.** Read each file with the cheap 0.24 ms
  `read_json_auto` (order-preserving), append its `(file, line, content)` rows to a single
  staging table in Python, and run the flatten **once** over the whole staging table at
  the end (one query, not 4,825). Line numbers are assigned in Python per file (the read
  is ordered per file), so there is no non-deterministic window. This collapses ~4,825
  flatten queries to one. Risk: memory for 1.1M staged rows; I'd cap staging in batches
  (e.g. 500 files) to bound it. This is the cleanest path to <30 s and I think it is the
  right fix — but I'm surfacing it for your sign-off before I build it, since it changes
  the bulk path's shape.
- **(P2) Leave it.** 75 s is 2.5× the bar. If the archive's giant files keep growing,
  75 s may be the honest floor for a fully correct single-pass build, and the right
  answer might be to document the rebuild as a one-time cost (incremental `scan` is
  0.61 s, `recall` 0.12 s — both well under their bars) rather than chase 30 s.

I lean (P1). I have not built it yet — I'd rather you confirm the direction (or veto it
in favor of P2's "honest floor" framing) than have me spend the next chunk on a shape
you'd reject. Say which, and I'll do it and re-run the gate + the 5,051-file timing.

## State

- `daffyne/scan.py`: the four recon fixes (above); the non-deterministic `_bulk_insert_root`
  was implemented, proven unsafe, and **removed** (only a stale comment reference, now
  fixed). `scan_roots` uses the per-file `_bulk_insert` path.
- Tests: 69 pass, ruff clean. Per-file recon: delta 0.
- Committed as of `bcc2357` + this diff; not yet committed pending your P1/P2 call so the
  gate and the perf shape land together.