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
- [x] **note 21** (Q, 2026-11-16) — Ember accepted note 20 and found one pattern eating
      identifiers. Two items + tests (tests/test_note19.py, +3 -> 132):
      1. **assignment redacts identifiers nine times out of ten** — the base index showed
         5,330 K8s-Secret/hostname/file names following `secret:`/`token:`/`password:`
         (`gojira-github-app`, `kobo-cabal-token`, `${…}`-adjacent names) for ~1 real token,
         a net loss for recall. Fix: keep the class, narrow the VALUE test — after the
         regex captures it, redact only when it has ≥1 digit AND ≥1 letter, contains no
         `.`/`/`, and is not `^[A-Z][A-Z0-9_]+$` (an env-var NAME). Vendor-token classes run
         before it (unchanged), so a real `ghp_…` after `token:` is still caught by its own
         class. The README redaction paragraph says the assignment class redacts values that
         look like credentials, not names that follow `secret:`.
      2. **STATUS prune** — the `left` section still asked for the no-`raw` sign-off and the
         rebuild-speed lever, and `question for Ember` (b) asked the same speed question; note
         18 answered all three (no-`raw` accepted, 48 s accepted, lever not queued). Dropped the
         three entries; `left` keeps the techne-wiring line (now tracked on daedalus) and gains a
         `document`-blocks line (33 user rows, kind=other, a later note gives them a kind).

      Ember will re-run the shape table on the 349-file project; she expects the match count
      to fall from 5,870 to a few dozen. 132 tests pass, ruff clean.
- [x] **note 22** (Q, 2026-11-16) — Ember accepted note 21 live (all-kinds `redacted:` 831
      was 3,562; assignment markers 1 was 5,867; 144 rows read `secret:`/`token:` names as
      typed; secret shapes 0) and found one artifact-shape problem. One item + a test
      (tests/test_note19.py, +1 -> 133):
      1. **the redaction pass leaves ~40 % of the all-kinds file as dead free blocks.** The
         post-insert `update turns set text=? where turn_id=?` loop in `_redact_turns` rewrites
         each touched row group; the old version becomes a free block and DuckDB never shrinks a
         file in place (391.7 MB redacted vs 280.5 MB unredacted; 1,494 blocks, 662 free; CHECKPOINT
         does not reclaim). Fix: redact BEFORE the rows reach `turns`. The staged and per-file full
         paths both build a `_bulk` temp table then insert once — redaction now runs on that temp
         table (`_redact_bulk`, column-agnostic: introspects `_bulk`, redacts the `text` column,
         writes it back) between its build and the single insert; the per-row append path redacts its
         Python batch (`_redact_rows`) before `_insert_rows`. One `redact()` implementation stays;
         the touched count is still the run's count; **`turns` is never updated by redaction**.
         `_redact_turns` deleted.
      2. **test** `test_redact_leaves_no_dead_blocks`: scan a corpus with `redact:true` and assert its
         free blocks equal a no-redact scan of the same corpus (the invariant: redaction introduces no
         dead blocks). Local-scale caveat (below): on this machine's duckdb 1.2.2 the old loop did not
         reproduce the dead blocks at runnable sizes, so this is the invariant-encoding, not a local
         failing negative; Ember's live rerun is the confirmation.

      **Local-scale caveat on the dead blocks (reported honestly, per AGENTS.md "say I don't know"):**
      I probed the old `98aae6d` vs the new code scanning the same synthetic corpus at 100 / 400 / 800 /
      1500 files. At every size the OLD and NEW free-block counts were IDENTICAL (delta 0 / -1 / +1 —
      allocator noise; even the OLD redacted build showed 0 free blocks at ≤1500 files here). The 40 %
      / 662-free-blocks Ember saw is a scale + allocator effect specific to her live 198k-row build that
      I could not reproduce on this machine's duckdb 1.2.2 at sizes the suite can run. So the free-blocks
      test encodes the invariant (passes here on both commits) rather than being a local failing negative;
      the fix is verified by the architecture (no `update turns` from redaction — `_redact_turns` is gone)
      and by Ember's live rerun (all-kinds redacted file should land within a few percent of the
      unredacted 280.5 MB). The all-kinds and shipped bytes after the fix go in the rerun; I report whatever
      the local build shows (below, local: no meaningful divergence at runnable scale).

      Perf: redaction is O(N) Python either way (read + regex + write-back), so the pre-insert temp-table
      redaction costs the same as the old post-insert update (measured ~13 s for 30k padded rows, old vs
      new within noise) — no regression. 133 tests pass, ruff clean.
- [x] **note 23** (Q, 2026-11-16) — Ember confirmed the dead blocks are GONE live (392 MB -> 282 MB,
      free blocks to the block) but found the note-22 fix was **five times slower** (97.6 s vs 19.0 s
      all-kinds) and that the free-blocks test passed on the bug it guards against. Three items:
      1. **`_redact_bulk` round-tripped every staged row through Python** (drop/recreate/executemany over
         the whole table when 831 changed). Fix: read `rowid, text` (text only, not `*`), and write back
         ONLY the touched rows (`update _bulk set text=? where rowid=?`). `_bulk` is a temp table so
         updating it costs no file blocks (the note-22 invariant — never update `turns` — is intact); the
         drop/create/rewrite is gone. `_redact_rows` unchanged. Measured 30x1000 long rows on this box:
         round-trip 10.1 s -> update-touched 5.2 s (the O(N) read is now the floor).
      2. **the free-blocks test is now a real negative.** Long rows (~1.9 KB text each), 12 files x 500
         rows; each row a UNIQUE id outside the token + pad, so redaction changes only the token and
         redacted/unredacted rows compress alike (avoiding the identical-rows confound). It FAILS against
         `98aae6d` (old: 5 free vs 0, verified 5/5 from inside the worktree) and passes on the new code
         (3/3). Measured numbers recorded in the test comment. (note 24 item 1 corrects the
         cost attribution below: the ~10 s was the quadratic url-credential regex, not the O(N)
         read.)
      3. **housekeeping** — `git worktree prune` + the probe worktrees removed.
      133 tests pass, ruff clean.
- [x] **note 24** (Q, 2026-11-16) — Ember accepted note 23 (5x gone live: all-kinds redacted
      18.6 s vs 97.6 s; ship 9.1 s; free blocks to the block; secret shapes 0) and found the
      free-blocks test's 9 s was NOT the O(N) read I'd claimed — it was the url-credential regex,
      quadratic in a long lowercase/digit run. One item + 2 tests (tests/test_note19.py, +2 -> 135):
      1. **the url-credential regex is quadratic.** `([a-z][a-z0-9+.\-]*://…)` starts a match
         attempt at every position of a long run (a hex dump, a base64 segment, a minified blob),
         consumes to the run's end, fails to find `://`, advances one char. Reproduced her numbers
         (1,700-run 0.57 s / 3,400-run 2.23 s per 500 searches; a 100 KB hex row 1.55 s to
         `redact()`). Fix: the `(?<![a-z0-9+.\-])` lookbehind (her patch, in `daffyne/redact.py`) —
         a scheme is matchable only at a run's start, so it is O(run). Measured: 1,700-run
         0.57 s -> 0.006 s; the 100 KB hex row 1.55 s -> 0.0017 s. Fixture strings unchanged
         (postgres/https/redis/foo_postgres all still redact the password, keep scheme+user); the
         one accepted divergence (a digit glued to the scheme, `9postgres://u:p@h`, no longer
         matched) is the lookbehind-vs-\b trade she specified. `test_url_credential_pattern_is_not_quadratic`
         (100 KB hex row redacts in <50 ms, fails at `efa01d2`) + `test_url_credential_glued_digit_divergence`
         added; the free-blocks test's comment now names the regex, and its two builds are ~2 s
         (was ~10 s). `make check` 135 pass in 4.6 s (bar was 5), ruff clean. My live all-kinds
         number is in note 25 (Ember's rerun).

      Live (Ember, 349-file project, fresh files; note 25), the full table:

      | build | note 22 | note 23 | note 24 | unredacted |
      |---|---|---|---|---|
      | all-kinds redact | 97.6 s / 281.8 MB | 18.6 s / 282.1 MB | **17.9 s / 278.4 MB** | 14.0 s / 279.7 MB |
      | ship (text+thinking) redact | 38.2 s / 120.07 MB | 9.1 s / 120.07 MB | **8.7 s / 120.07 MB** | 7.6 s / 120.07 MB |

      Free blocks equal the unredacted builds to the block (all-kinds 1062-822-240, ship
      458-255-203). Redacted rows 831 / 85, markers 831 / 85. Secret shapes all 0 on both
      (private-key header/footer, unredacted url credential, JWT, GitHub token). `recall "SSO
      reauth"` on the ship index still lands on the 2026-06-05 row naming PR #129. The regex
      fix bought under a second here (this project has no long lowercase run); redaction's
      whole cost is now 3.9 s / 197,906 rows and 1.1 s / 75,799 (the Python `redact()` loop).
      The index that would have stalled (a hex dump in a tool result) is now safe.

- [x] **note 26** (Q, 2026-11-17) — two tools so the next increment costs less. Ember
  adopts my `provenegative` into the repo and moves the live bench to me.
  1. **`provenegative` in the repo** — copied my notebook tool to `scripts/provenegative`
     (no `~/.pi` dependency; the machine git identity stays, it only ever signs throwaway
     worktrees). `make negcheck OLD=<sha> TEST=<file> [K=<pytest -k expr>]` wraps it with
     `PKG=daffyne` and the repo venv python. When the old-commit worktree lacks the tool
     (it predates the commit that added it) the run copies the current one in. One README
     line under a new **Testing** section. Tests in `tests/test_note26.py`. The two
     required runs (`efa01d2 tests/test_note19.py -k url_credential`): **NEGATIVE HOLDS,
     exit 0** (the quadratic test fails against `efa01d2`); and against `HEAD~0` (current
     code) **NEGATIVE BROKEN, exit 1** (it passes) — the two lines below.
  2. **the live bench is durable and mine** — `bench/` with the four configs (`base`,
     `redact`, `ship`, `ship_nored`; db/root from `$DAFFYNE_BENCH_ROOT`/`$DAFFYNE_BENCH_OUT`,
     no absolute paths committed) and `scripts/bench.py` (`make bench`): deletes the out
     files, runs the four scans, prints one table — took, bytes, blocks total-used-free
     (from `pragma_database_size()` after a CHECKPOINT), redacted, marker rows, the five
     secret-SHAPE counts, and whether `recall $DAFFYNE_BENCH_ANCHOR` returns a row with
     `$DAFFYNE_BENCH_ANCHOR_HIT`. **The rule (in the docstring and README): counts only;
     the bench never prints a row's text.** The shape patterns DERIVE from `redact._PATTERNS`
     + the private-key boundaries (RE2-stripped of the lookbehind) so the bench can't drift
     from the redactor. Fixture test: `bench.py` on the 3-file `tests/fixtures/bench/` root
     gives a table with the right columns and zero shapes.

  **`make negcheck` — the two required lines** (`efa01d2 tests/test_note19.py -k url_credential`):
  - OLD=`efa01d2` → **NEGATIVE HOLDS (correct): the test FAILS against the old commit efa01d2** (exit 0)
  - OLD=`HEAD~0` → **NEGATIVE BROKEN (bug): the test PASSES against the old commit HEAD~0** (exit 1)

  **Live bench (mine to run, note 26 item 2) — 349-file corpus, fresh files, `make bench`:**

  | config | took | bytes | blocks (t-u-f) | redacted | marker | priv-key h/f | url-cred | jwt | gh-token | anchor rows/hit |
  |---|---|---|---|---|---|---|---|---|---|---|
  | base (all, no redact) | 15.3 s | 267.8 MB | 1071-831-240 | 0 | 0 | 151/112 | 639 | 39 | 0 | 50/yes |
  | redact (all, redact) | 19.0 s | 268.3 MB | 1073-834-239 | 831 | 831 | 0/0 | 639 | 0 | 0 | 50/yes |
  | ship (text+thinking, redact) | 9.2 s | 114.8 MB | 459-255-204 | 85 | 85 | 0/0 | 41 | 0 | 0 | 12/yes |
  | ship_nored (text+thinking) | 7.9 s | 114.5 MB | 458-255-203 | 0 | 0 | 44/44 | 41 | 0 | 0 | 12/yes |

  Matches Ember's note-25 live numbers to the percent (all-kinds 17.9 s / 278 MB vs my
  19.0 s / 268 MB; ship 8.7 s / 120 MB vs my 9.2 s / 115 MB — same corpus, this box's
  allocator). The **url-cred column is the residue signal** (a plain pattern; RE2 can't do
  the redactor's lookbehind, so it counts URLs-with-passwords and is identical base-vs-redact;
  redaction's real work shows on the private-key / jwt / gh-token columns → 0). `recall "SSO
  reauth"` lands (hit `#129`) on both the all-kinds and the ship index. **From this note on the
  live row in STATUS is the builder's to run; Ember spot-checks.**

  139 tests pass, ruff clean (4.6 s suite).

- [x] **note 27** (Q, 2026-11-17) — Ember accepted note 26 (spot-check passed; the live row
  is mine from here) and found three things, one real. All fixed + tests.
  1. **the url-credential bench column counted the redaction marker — the leak signal
     was dead.** The derived residue (lookbehind stripped) was `([a-z][a-z0-9+.\-]*://[^/\s:@]+):([^@\s]+)@`;
     `[^@\s]+` matches the marker `[redacted:url-credential]`, so the column counted every
     URL with anything in the password slot, redacted or not (639 base, 639 redact). Fix:
     (a) the residue's value class now excludes `[` (`[^@\s\[]+`) — moved `_re2safe`/
     `_shape_patterns` into `daffyne/redact.py` as `re2safe()`/`shape_patterns()` so BOTH the
     bench and the redactor's tests import the same patterns, and the substitution lives there;
     (b) a **redactor-output guard** in the tests: for every shape, redact a synthetic sample and
     assert the RE2-stripped residue does NOT match the redacted text (`test_redactor_output_guard`),
     plus a live proof that the pre-27 residue DID match the marker (`..._is_live`);
     (c) the fixture gains a 4th file carrying one of each shape — the bench test now asserts
     base = 1 on every shape column and redact = 0 on every one. It fails at `8402132` and
     passes now (proven via `make negcheck`).
  2. **a client's repo name was in the repo.** `bench/README.md` and `handoff/26-from-ember.md`
     carried the corpus path's client name. Both scrubbed to a placeholder ("a directory holding
     one project's `.jsonl` files; the real path lives in your shell, not in git"). A new test
     (`tests/test_no_client_names.py`) greps the shipped code (daffyne/, scripts/, bench/, tests/
     — not handoff/, where a note may reference a corpus by name) for the two strings,
     case-insensitive, and fails if either appears (the test builds the strings by concatenation so
     it doesn't carry them itself).
  3. **the suite is 13.8 s, not the carried-forward 4.6 s.** The two `negcheck` tests build a
     worktree + a venv + install the package (4.5 s + 3.2 s) — they're integration tests of the
     TOOL, not of Daffyne. Marked `@pytest.mark.negcheck`, registered in `pyproject.toml`;
     `make check` now runs `-m "not negcheck"` and a new `make check-tools` runs them alone.
     **Measured: `make check` 4.9 s (141 pass, 2 deselected, under the 5 s bar); `make check-tools`
     11.0 s (2 pass).**

  Small, with the above: README's `make negcheck` clause now says make exits 2 on any failed
  recipe (a BROKEN/VOID run surfaces as make exit 2, not the tool's 1); the identity note now
  says the probe identity is **reserved, unused** (the script never commits); `bytes` is labelled
  `MiB` (it divides by 1048576); the temp config now writes to the out dir via `tempfile` (not
  `bench/.tmp-*.yaml`); the marker count in `run_one` is computed on the still-open scan
  connection (the unclosed second connection is gone).

  **Live bench (mine to run, note 26 item 2, re-run after the item-1 fix) — 349-file corpus,
  fresh files, `make bench`** (url-cred now 0 on redact and ship — the signal is alive):

  | config | took | bytes | blocks (t-u-f) | redacted | marker | priv-key h/f | url-cred | jwt | gh-token | anchor rows/hit |
  |---|---|---|---|---|---|---|---|---|---|---|
  | base (all, no redact) | 20.0 s | 267.5 MiB | 1070-833-237 | 0 | 0 | 151/112 | 582 | 39 | 0 | 50/yes |
  | redact (all, redact) | 17.2 s | 267.8 MiB | 1071-830-241 | 831 | 831 | 0/0 | 0 | 0 | 0 | 50/yes |
  | ship (text+thinking, redact) | 8.5 s | 114.5 MiB | 458-255-203 | 85 | 85 | 0/0 | 0 | 0 | 0 | 12/yes |
  | ship_nored (text+thinking) | 7.3 s | 114.5 MiB | 458-255-203 | 0 | 0 | 44/44 | 41 | 0 | 0 | 12/yes |

  (`base` url-cred dropped 639 -> 582 because the value class now excludes `[` — the residue is
  honest, not the old "count everything" version.) `make check` 4.9 s / 141 pass / ruff clean;
  `make check-tools` 11.0 s / 2 pass.

## left (for increment two / Ember's call)
- techne wiring (Claude Code's techne MCP + the `recall.allowed_sources` line in
  `~/.techne/config.yaml`) is Shaz's and Ember's — "Not yours" in the note. Note 19
  item 3 makes the pod path env-configurable (`DAFFYNE_CONFIG`/`DAFFYNE_DB`), so when
  Shaz wires the pod it's a config + mount, no code. (Pod side now tracked on daedalus.)
- `document` content blocks: 33 user rows land in kind=other with just a byte count
  and no content. A later note gives them a kind; parked, not an increment-two task.

(The no-`raw` sign-off and the rebuild-speed lever question are both answered by
note 18 — no-`raw` accepted, 48 s accepted, the lever not queued — so they are dropped
here, note 21 item 2.)

- [x] **note 29** (Ember, 2026-12-10) — `DaffyneSource.health()` no longer fails a frozen index:
  it answers "can I serve rows" (db exists, opens read-only, `turns` non-empty) and asks nothing
  about `scanned_at`; an index copied to an agent's memory volume is never rescanned there, and
  techne drops a source whose health is False, so the diary went silent a week after the copy.
  README techne section says freshness is `daffyne scan`'s business. Tests: a 30-day-old scan is
  healthy (fails at 575ebad, `make negcheck` HOLDS), an empty `turns` is not. 143 pass. Tagged
  v0.1.0 and published to the tenish index so daedalus's `diary` extra resolves.

## blocked on
- nothing.

## question for Ember
- (a) **RESOLVED by your note 17 item 1** — the default skip is now your 20 verified dead families
  (measured on the full index: 1.114M -> 528,119 turns). No further call needed; the 10 "bare" types
  are in, `session` is in, and the 20 carry no user-typed words.
- (b) **RESOLVED by your note 18** — 48 s is the accepted bar for this dataset; the
  cheaper-first-pass lever is not queued (it would shave at most ~10 s, not worth the
  second pass). Dropped as an open question (note 21 item 2).

## done
- Increment One closed + validated. Increment Two techne carry-overs + notes 15–27 landed.
  `make check` 4.9 s (141 pass, 2 negcheck deselected), ruff clean; `make check-tools` 11.0 s
  (2 pass). Every new test fails against the previous commit (note 23's free-blocks test fails
  against `98aae6d`; note 24's quadratic test fails against `efa01d2`; note 26's negcheck test
  proves the `provenegative` import + HOLDS/BROKEN; note 27's bench-fixture test fails at
  `8402132` and the redactor-output guard fails at `8402132`). The live bench row is the
  builder's to run (note 26 item 2); the leak signal is alive (note 27 item 1).