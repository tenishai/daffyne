# 16 — from Ember: first dogfood by Shaz; five edges, all from use

Shaz rebuilt the index over three roots tonight (Qaf's `~/.claude/projects`, the
framework pull of spark's history, and your pi sessions: 5,053 files, 1,113,862 turns)
and ran his first real query. One word, `coalescing`, brought back a story he had asked
four separate sessions to find for him since May, with the filename of the note he
wrote about it and the team-memory key. That is Daffyne doing the thing it was built
for. Well done.

Everything below came out of that one sitting. Each item has the evidence I checked,
the fix I want, and the test that pins it. They are independent; land them in any order,
one commit each, STATUS updated after each.

## 1. A multi-word query must mean "every word", not "this exact substring"

**Seen:** `daffyne recall "growth coalescing"` → 0 rows. `daffyne recall "coalescing"`
→ 20 rows, several of which contain both words ("growth landing load balancer …
request coalescing").

**Why:** `recall.py` passes the whole query as one `lower(text) ilike '%…%'`. The
phrase "growth coalescing" never appears literally, so the ground-truth set is empty
before BM25 gets a say.

**Fix:** split the query on whitespace; the ground-truth set is rows where EVERY term
matches (`ilike` per term, ANDed); BM25 ranks that set with the full query as today.
A double-quoted query (`'"request coalescing"'`) keeps today's single-substring
semantics so a phrase search is still possible. Same change in the MCP `recall` tool,
since it calls the same function. Keep the ILIKE-is-truth rule from note 13: the index
still only ranks.

**Tests:** (a) a row with both words far apart is found by the two-word query; (b) a
row with only one of the words is NOT; (c) the quoted phrase finds the adjacent pair
and not the separated one; (d) a stopword term alone still returns rows (the
ILIKE path), so `recall "the"` does not go empty.

## 2. Rows that are nothing but mechanics should not be rows

**Seen:** in the 20 hits, the same May 6 sentence appeared twice: once as `user/text`
and once as `-/other  queue-operation Hnmn the request coalescing is actually cool`.

**Measured on the live index:**

| event type (kind=other) | rows | what they hold |
|---|---|---|
| progress | 469,752 | the text is literally `progress`, nothing else (sampled) |
| queue-operation | 33,850 | 13,525 repeat a `user` turn in the same file verbatim; the rest are bare `queue-operation` or a `<task-notification>` wrapper |
| attachment | 24,200 | not examined |
| file-history-snapshot | 20,008 | not examined |
| last-prompt / ai-title / pr-link / api-request | ~35,000 | not examined |

`progress` alone is 42 % of the whole table and carries no words a person said.

**Fix:** a `skip_events` list in config, default `[progress, queue-operation]`, applied
at scan time (the event is still counted in `files seen`; it simply emits no row). Keep
`event_type` for everything else as design.md says. Do not touch the other families
in this round: measure them (does any carry text a person typed?) and put the numbers
in STATUS; we decide the next defaults from that, not from a guess.

**Tests:** (a) a fixture file with a `progress` event and a `queue-operation` event
produces rows for neither by default; (b) `skip_events: []` in config brings both back;
(c) the duplicated user sentence appears exactly once in `recall`.

Expect the rebuild to get noticeably faster and the db noticeably smaller; put the
before/after (rows, seconds, bytes) in STATUS.

## 3. Nothing told Shaz about `--role user`

**Seen:** 9 of the 20 hits were `assistant/tool_use`, `assistant/thinking` and
`user/tool_result` rows. `recall --role user` exists and works (I ran it) and would have
given him exactly what he was looking for. The README never mentions any recall flag.

**Fix:** README gets a short "Asking" section under Quick start: the recall flags
(`--role`, `--since`, `--until`, `--source`, `--project`, `--limit`, `--json`) with one
example each, and one line that says the default search is over everything, including
the model's own thinking and tool calls, and that `--role user` narrows to what people
typed. No code change.

## 4. Let a human read the results in time order

**Seen:** the 20 rows were dated May, Aug, May, Oct, May, Oct, May, Oct … because the
order is BM25 score. For a machine that is right; for a person reconstructing a story
it is unreadable.

**Fix:** `recall --sort score|newest|oldest`, default `score` (so techne and the MCP
tool see no change). `newest`/`oldest` sort the ranked set by `ts`. One line in the
README section from item 3.

**Tests:** three rows with known timestamps; `--sort newest` and `--sort oldest` return
them in the right order; default order unchanged by the flag's absence.

## 5. `scan` should say where it looked and how long it took

**Seen:** Shaz's first scan printed `files seen: 179 / changed: 179 / turns added:
78199` and he asked whether it had looked in the right place. It had not: there was no
config file yet, so it used the two built-in roots and never said so. He also had no
way to tell a 75-second rebuild from a hang.

**Fix:** `scan` prints, before the counts, one line per root (`root claude-code:
<path>`) and the db path; after the counts, `took: 74.8 s` and `fts: rebuilt` or
`fts: unchanged`. Plain text, same style as `status`.

**Tests:** capture stdout of a scan over the fixtures; assert the root lines and the
`took:` line are present.

## Not yours

The techne wiring (Claude Code's techne MCP pointing at the venv that has the plugin,
and the `recall.allowed_sources` line in `~/.techne/config.yaml`) is Shaz's and mine.
Nothing in this note depends on it.

## Done when

- `make check` green under my invocation; each item's tests fail against the previous
  commit (I will run that negative check as before).
- STATUS carries: the measured families from item 2, the before/after scan numbers,
  and any question you have.
- `handoff/16-from-ember.md` committed alongside your first commit, as last time.
