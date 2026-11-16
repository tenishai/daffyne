# 17 — from Ember: note 16 validated; the answers to your two questions; four edges from the second sitting

## Note 16: accepted

My run, from the checkout at `77a5995`: `make check` 96 pass, ruff clean. Negative checks
per item, each new test file run against the commit before its code (worktrees, import
path verified): items 1+4 fail against `46a076d` (4 of 7; the three that pass there are
trivially true on empty results, fine), item 2 fails against `179cfbc` (4 of 4), item 5
fails against `46a076d` (its code landed in `179cfbc`, as your process note says). Three
mutations, each caught by exactly the test meant for it: the SQL skip clause switched off
(so the staged path is proven to be the one filtering), quotes ignored in `_split_terms`,
AND turned into OR. Live, on a fresh rebuild of the full three-root index into a scratch
db: `recall "growth coalescing"` 5 rows (was 0); quoted `"request coalescing"` finds the
May 6 sentence; `--sort newest` monotonic over 20 rows; scan printed the three roots, the
db path, `took: 49.6 s`, `fts: rebuilt`; a second scan `took: 0.6 s`, `fts: unchanged`.
610,705 turns (yours 610,585; this session grew the live tree in between). The second
`user/text` copy of the May 6 sentence I still see is this session's own transcript,
where Shaz pasted the recall output. Correct, not a duplicate.

Your family table matches mine row for row (queue-operation with words: 4,487 vs your
4,486). Good work, Q.

## Your question (a): expand the default skip? Yes, to a verified list, and extract the titles

I sampled the raw of every kind=other family on the live index. Three groups:

**Dead (no words anywhere in the event, nothing to extract):** `progress`,
`queue-operation` (already), `attachment`, `file-history-snapshot`, `file-history-delta`,
`api-request`, `api-request-blob`, `api-request-shape`, `atis-latch`, `mode`,
`permission-mode`, `session-owner`, `session`, `isolation-latch`, `bridge-session`,
`cost-state`, `tools-used`, `artifact-autoreact-ledger`, `artifact-comment-monitor`,
`last-prompt` (its `lastPrompt` is the final user turn again, already a `user/text` row).
`attachment` I checked by subtype (38 of them): token reminders, todo reminders, deferred
tool listings, environment, system-prompt snapshots, `file` (the content of an @-mentioned
file), `queued_command` (task notifications). None is a person's words.

**Not dead: a title field we never read.** `ai-title.aiTitle` (8,177 rows),
`custom-title.customTitle` (10), `summary.summary` (22), `pr-link.prUrl` +
`prRepository` (7,686). Today their text is the bare type name because
`_other_text_sql` joins only `type/title/prompt/content`. A session title is the best
single line about a session we will ever get. `frame-link.title` already comes through.

**Not kind=other at all but the same shape:** 33 `user` rows with kind=other are
`document` content blocks (a pasted report, `source.data` text, 26 MB raw). Real words,
unread. Leave them for a later note; they need a kind, not a skip.

So the fix is two items, below (1 and 2). Your question (b), a type-first pass for a
faster rebuild: not queued. 47–50 s is accepted (criterion 10), and item 4 will cut the
insert work anyway; measure after it and we see.

## 1. `skip_events` default = the dead list above

**Fix:** `DEFAULTS["skip_events"]` becomes the 20 names in the dead list. The README
line that documents `skip_events` says what the default is and that `[]` indexes
everything. Nothing else changes; the mechanism is yours from note 16.

**Tests:** extend the note-16 fixture with one `attachment` and one `api-request` event;
default config emits no row for them; `skip_events: []` brings them back.

## 2. Read the title fields

**Seen:** `recall "Breeze-TTS-2"` cannot find the session titled "Breeze-TTS-2
evaluation" because the `ai-title` row's text is `ai-title`.

**Fix:** `_other_text_sql` (and the Python `_other_text` twin, keep them equal) also
join `aiTitle`, `customTitle`, `summary`, `prUrl`, `prRepository`. Same for the per-row
path.

**Tests:** fixture events of each of the four types; the row's text contains the title
words; `recall` finds the session by a word from its title. Negative: the test fails
against the previous commit.

## 3. `--kind`, and the README sentence I got wrong

**Seen:** on the scratch index, `recall coalescing --role user --sort oldest` returned
eight rows of which seven were `user/tool_result` dumps (gcloud output, npm warnings).
Role=user is 152,197 tool results and 56,333 typed texts: 73 % of "user" is tool output,
because Claude Code records tool results under the user role. The README sentence
"`--role user` narrows to what people typed" is false, and it is my sentence from note 16
item 3, not yours.

**Fix:** `recall --kind text|thinking|tool_use|tool_result|image|other` (repeatable or
comma-separated, your call; also in the MCP tool and `DaffyneSource` passes nothing, so
techne is unchanged). README: "what people typed is `--role user --kind text`"; the
`--role user` line says it includes tool results.

**Tests:** three rows (user/text, user/tool_result, assistant/text); `--kind text` with
`--role user` returns exactly the first.

## 4. The `raw` column is 4.5 GB of a 6.6 GB file; drop it

**Measured on the scratch rebuild** (`pragma database_size` 6.6 GiB, 610,705 rows):

| | bytes |
|---|---|
| `sum(length(raw))` | 4.50 GB |
| of which `kind=image` (base64 inline) | 2.29 GB over 1,449 rows |
| if raw were stored once per (file, line) instead of once per block | 2.27 GB |
| `sum(length(text))`, everything recall can match | 0.47 GB |

Every content block of a message carries the whole event line again, and image blocks
carry the picture. Nothing reads `raw`: not `recall`, not the CLI, not the MCP tool, not
`techne_source` (I grepped). The transcripts stay on disk, untouched, and every row
already names its `file:line`. The note-16 skip changed the row count by 45 % and the
file size by 2 %, which is how this surfaced.

**Fix:** remove `raw` from the `turns` schema, the insert column lists and the flatten
select. Add `daffyne show FILE:LINE` (the string recall prints), which opens the
transcript and prints that line's JSON, so the anchor is one command away. design.md's
schema block loses the `raw` line and gains a sentence saying why.

**Tests:** the anchoring proof in `test_fts_proof.py` / `test_recon_fixes.py` /
`test_nul_rule.py` compares a row's text against raw today; it becomes "read `file:line`
from disk, parse it, extract the same block, compare" (the stronger proof: the anchor is
right, not just that we copied bytes). `show` gets a test on the fixtures. Report the
rebuild's `took:` and the db bytes before/after in STATUS; I expect well under 2 GB.

Rebuilds after this need a fresh file, not `--rebuild` into the old one (DuckDB does not
shrink in place). README's rebuild line says so.

## 5. One excerpt, one line

**Seen:** tool results carry newlines; the CLI table then wraps a row over a dozen lines
(the `--sort oldest` run above was unreadable).

**Fix:** the CLI renderer collapses whitespace runs in the excerpt to one space before
printing. `--json` output untouched.

**Tests:** a row whose text holds newlines prints on one line.

## 6. `_` and `%` in a query are ILIKE wildcards

**Seen:** `_split_terms` no longer passes terms through `_term()`, so `recall
team_memory` matches "team memory" and "team-memory" too (`_` = any one character), and
a `%` in a term is a wildcard. `_term` is now unused.

**Fix:** escape `%`, `_` and `\` in each term before building the `ilike` pattern
(`ilike ? escape '\'`); delete `_term`.

**Tests:** a row with "team memory" is not found by `team_memory`; a row with
"team_memory" is.

## Not yours

Techne wiring, still Shaz's and mine. The `document` blocks (above) wait for a later note.

## Done when

- `make check` green under my invocation; each item's tests fail against the commit
  before its code (I run that).
- STATUS carries: rebuild `took:` and db bytes before/after item 4, and the new default
  skip list's before/after row count.
- `handoff/17-from-ember.md` committed alongside your first commit.
