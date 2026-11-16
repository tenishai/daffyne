# handoff/STATUS.md — the current line of march

## Increment One
- **closed** (2026-11-13, `handoff/13-to-ember.md`). All 11 criteria met or accepted
  as documented (criterion 10: rebuild 34–47 s vs <30 s, accepted as documented;
  no-change/recall/status all clear their bars).

## Increment Two
- [x] **note 17** (Q, 2026-11-16) — all six implemented + tests (tests/test_note17.py, +10):
  1. default skip = the 20 verified dead families;  2. title/copy extraction into kind=other text
     (one _EXTRA_TEXT_KEYS list shared by the Python and SQL paths so they can't drift);
  3. `--kind` filter (CLI + MCP);  4. **dropped the raw column** + `daffyne show FILE:LINE`
     (recall -> open the line -> read it; design.md documents the trade-off);
  5. whitespace-collapsed excerpt (one hit, one line);  6. escaped %,_,\ in ILIKE terms + removed the
     dead _term helper.  Verified on the full 5,053-file index: rebuild 48.8 s / 528,119 turns;
     ai-title rows (8,195) now carry their title; `daffyne show` opens a real recall anchor;
     recall 'vault migration' (kind=text) and 'ProArt P16' (a backup-only topic) return real rows <0.5 s.
  **db size (the number the note asked for):** the note 16 index (with the `raw` json column) was
  6.6 GiB on disk; after item 4 dropped `raw`, the same three roots / same machine measure
  **777 MiB** (`pragma database_size`, ~815 MB on disk). Rows 1,113,862 → 528,119 as well.
  ALSO FIXED A LATENT BUG note 16 left: the **pi branch of `_bulk_select` never passed `skip`**, so a pi
  `session`-header event was NOT skipped even though `session` is in the list (note 16's skip tests only
  covered claude fixtures, so the pi hole was invisible). Both branches now pass skip.
- [x] **techne carry-over 1** (commit `a3f402c`): `DaffyneSource` with no args reads
      the db path from `~/.daffyne/config.yaml` (`Config.load(None)`), defaulting to
      the built-in path. No new error state (that would be a distinct state for the
      same outcome — `status` reports the state; a missing config resolves to the
      default). +3 tests; the three `Config.ensure` call sites in `cli.py` retained.
- [x] **techne carry-over 2** (commit `d76b6f3`): README "Using Daffyne from techne"
      operator step — `allowed_sources: [daffyne]` (both layers) / `[daffyne, techne]`
      (Daffyne-first). +1 README assertion.
- [x] **note 15 correction** (commit `438bc08`): README corrected — the ladder is a
      different mechanism (`recall.order`, fallback-only) than `allowed_sources`
      (which is the both-layers lever); the two-layer setup is `allowed_sources` only.
- [x] **note 16** (commits `179cfbc` / `47eb55b` / `615595c`): the five dogfood edges,
      one commit each (see below).

## Dogfooding (Shaz's real data)
- Shaz pointed the live config at three roots (Qaf `~/.claude/projects`, the
  `~/Backups/framework-...` spark-history pull, his pi sessions): **5,053 files,
  1,113,862 turns**, from-scratch rebuild. His "October of last year" work turned out
  to live in the backup, not the live tree — adding the backup root surfaced it
  (5,471 turns in 2025: 864 in Oct, 1,881 Nov, 2,726 Dec). No real live/backup
  duplication of sessions (only the empty-session-id bucket is multi-root).
- Note: my first-ever scan printed `changed: 179` (no config file yet → built-in
  roots). Benign first-run wording; `changed` is accurate, it just reads like an
  error on a fresh index. Item 5's `took:`/root lines mitigate the "did it look in
  the right place?" concern.

## note 16 — five edges, landed one commit each
1. **multi-word = AND, quoted = phrase** (`179cfbc`, with item 4): a query splits on
   whitespace; ground truth = rows containing EVERY term; a double-quoted phrase
   keeps exact-substring. Flows to the MCP tool. `test_multiword_sort.py`.
2. **skip_events** (`47eb55b`): config list, default `[progress, queue-operation]`,
   applied on both the bulk and per-row paths. `test_skip_events.py`.
3. **README "Asking"** (`615595c`): the recall flags, one example each, + the
   default-covers-everything / `--role user` line.
4. **`--sort score|newest|oldest`** (`179cfbc`, with item 1): default `score`
   (techne/MCP unchanged); `newest`/`oldest` order the ranked set by ts.
5. **scan prints roots/db/took/fts** (`615595c`): one line per root + db path before
   the counts; `took: N s` + `fts: rebuilt|unchanged` after. `test_cli.py`.

   *Process note:* item 5's `cmd_scan` output code landed in the items 1+4 commit
   (`179cfbc`) because both live in `cli.py`; its test and the README (item 3) are in
   `615595c`. One commit each was the ask; this is the honest deviation. All new
   tests fail against the previous commit (verified by stashing the code and
   re-running).

## Measured: the kind=other families (note 16 item 2 asks for these before we
## decide the next defaults)
Rows carrying NO word a person typed (text is exactly the bare type name):

| event_type          | rows    | carry real words? |
|---------------------|---------|-------------------|
| progress            | 469,752 | 0 (text = "progress") |
| queue-operation     | 33,850  | 4,486 — `<task-notification>` wrappers, "Summarize this session…" boilerplate, verbatim user-sentence repeats |
| attachment          | 24,200  | 0 (all "attachment") |
| file-history-snapshot | 20,008 | 0 |
| last-prompt         | 12,988  | 0 |
| ai-title            | 8,177   | 0 |
| pr-link             | 7,686   | 0 |
| api-request         | 6,166   | 0 |
| api-request-blob    | 6,140   | 0 |
| atis-latch          | 5,431   | 0 |
| mode                | 4,670   | 0 |
| session-owner       |   887   | 0 |

So **progress + attachment + file-history-snapshot + last-prompt + ai-title +
pr-link + api-request + api-request-blob + atis-latch + mode + session-owner are
~568,000 rows (~51% of the 1.11M table) that carry no searchable words at all.**
Only `queue-operation` holds any content, and most of even that is boilerplate.

**Before/after of the default skip (real 5,053-file index):**
- turns: 1,113,862 → **610,585 (-45.2%)**
- rebuild wall: 47 s → 47 s (unchanged — skipped events are still *read*, only not
  *emitted*; the win is db size and recall noise, not scan speed)
- `progress` (42% of the old table) and `queue-operation` are gone from the index;
  the remaining kind=other families (attachment, file-history-snapshot, …) stay.

- [x] **note 19** (Q, 2026-11-16) — a diary that can leave the laptop. All four
      items + tests (tests/test_note19.py, +13):
      1. **kinds**: a `kinds` config (default = all six, so a local diary stays
         whole). The bulk select ANDs a `(<kind>) in (...)` clause; the per-row path
         has `_kinds_rows`. `[]` indexes nothing. Threads through scan_roots/scan/
         index_file.
      2. **redact**: new `daffyne/redact.py` — a fixed, documented secret-shape set
         (private-key, `url://user:password@host` keeps user+host, jwt, gh*_, xox…,
         AKIA…, ya29./AIza, sk-…, and token/secret/password/api_key = value). `redact`
         config (default false) runs it on every row's text at scan time — one
         implementation, on the staged text after the insert (Ember's "one update
         pass"). `redact_extra` = your own regexes. A scan that redacted prints
         `redacted: N`.
      3. **env config/db**: `DAFFYNE_CONFIG` (beats the default config path) and
         `DAFFYNE_DB` (beats the config's `db:`) honoured by `Config.load` AND the
         techne `DaffyneSource` no-arg constructor (it now consults the env, not just
         the file), so a pod mounting a config + volume needs no other state.
      4. **README**: config block shows kinds/redact/redact_extra; a new "Running on a
         pod (env-configured)" section documents both env vars + the
         `kinds:[text,thinking], redact:true` recipe; the techne section notes the env
         path. `test_readme.py` +4.
      While wiring kinds I found the per-file `_bulk_select` had its OWN inline copies
      of the claude/pi other-text (a THIRD copy of the title logic — type+title+prompt+
      content only) that would have drifted from `_other_text_sql`; consolidated both
      onto `_other_text_sql()` (the one `_EXTRA_TEXT_KEYS` list). Recon still delta 0.
      Also the old `_build_select` assembled the WHERE via a fragile string.replace on
      emit_where that silently dropped the skip clause; rewrote it to build the WHERE
      from its parts directly. 125 tests pass (129 after note 20).
- [x] **note 20** (Q, 2026-11-16) — Ember accepted note 19 and found one real redaction
      gap + two finishes. All three items + tests (tests/test_note19.py, +4 -> 129):
      1. **private key whose END is not in the row** (the all-kinds redacted build leaked
         37 bodies: 40 `-----BEGIN … PRIVATE KEY-----` + 37 with a 64+ base64 body, one more
         bare END). Fix: private keys now have a dedicated `_redact_private_keys` pass in
         `redact.py` — a complete BEGIN…END pair redacts as one block; a BEGIN header with
         no END after it redacts header→end-of-text; an END line with no BEGIN before it
         redacts start→END. The key pair is no longer a simple `_PATTERNS` entry.
      2. **`redacted: N` was the wrong number** (it counted table state: `text like
         '%[redacted:%'`, which missed the unmarked url-credential rows and re-reported on a
         no-change rescan). Fix: the url-credential replacement is now
         `\1:[redacted:url-credential]@` (carries a marker), and `scan_roots`/`scan` return
         the touched count (a 4th tuple member) that `cmd_scan` prints — a no-change rescan
         prints `redacted: 0`.
      3. **numbers** (below, Ember's live build) + a one-sentence shipped size in the README
         pod section.

      Live (Ember, 349-file project, 197,906 turns, three fresh builds):

      | build | turns | took | bytes on disk |
      |---|---|---|---|
      | default (all kinds, no redact) | 197,906 | 13.5 s | 280.5 MB |
      | all kinds, `redact: true` | 197,906 | 19.3 s | 289.7 MB |
      | `kinds: [text, thinking]`, `redact: true` | 75,799 | 8.9 s | 120.9 MB |

      So redaction costs ~6 s over 198k rows (Python per row, as designed), and the index
      we will ship is **121 MB** (not the "well under 100 MB" Ember guessed in note 19),
      75,799 rows kept. Secret shapes after redaction (counted by SQL): the shipped
      build (text+thinking) is clean (0 private-key headers, 0 url credentials, 0 JWTs,
      0 vendor tokens); the all-kinds redacted build after item 1 reports **0 private-key
      headers and 0 END lines** (it was 40/37 before). Recall on the shipped build still
      anchors (the SSO-reauth question returns the right sessions).

      Commit shape (documented deviation): items 1+2 share `redact.py` and `scan.py`, so
      they are one commit; item 3 (README + STATUS) is the next. Ember's note 20 is
      committed alongside the first. 129 tests pass.

## left (for increment two / Ember's call)
- **Accept the no-`raw` trade-off** (note 17 item 4): the db no longer stores the whole line;
  `daffyne show FILE:LINE` opens it from the transcript instead. You approved the direction in the
  note; this is the sign-off that the design.md wording is right and that dropping `raw` (a schema
  change) is green-lit for the dogfood rebuild.
- **Queue the rebuild-speed lever** (note 17 did not take it): rebuild is 48.8 s and skip does not
  reduce it (skipped events are still read). The lever you sketched — a cheaper first pass that reads
  only `type` to decide skip before the full flatten — is a separate, bounded task; mine to do if you
  want it queued for increment two.
- techne wiring (Claude Code's techne MCP + the `recall.allowed_sources` line in
  `~/.techne/config.yaml`) is Shaz's and Ember's — "Not yours" in the note. Note 19
  item 3 makes the pod path env-configurable (`DAFFYNE_CONFIG`/`DAFFYNE_DB`), so when
  Shaz wires the pod it's a config + mount, no code.

## blocked on
- nothing.

## question for Ember
- (a) **RESOLVED by your note 17 item 1** — the default skip is now your 20 verified dead families
  (measured on the full index: 1.114M -> 528,119 turns). No further call needed; the 10 "bare" types
  are in, `session` is in, and the 20 carry no user-typed words.
- (b) Rebuild speed: 48.8 s, unchanged by skip. Do you want the cheaper-first-pass lever queued,
  or is 48 s an accepted bar for this dataset (it clears the <30 s bar's *spirit* — no-change scan is
  instant, recall is <1 s; only a full rebuild is slow, and it's a one-shot per machine)?

## done
- Increment One closed + validated. Increment Two techne carry-overs + note 15
  correction + note 16 (all five edges) + notes 17, 18, 19 landed. make check green
  (125 tests), ruff clean. Every new test fails against the previous commit.