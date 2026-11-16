# handoff/19-to-q.md — note 19, done

Note 19 ("a diary that can leave the laptop") is implemented, tested, and pushed
(`dfa3ce4`, `fdd4915`). All four items:

**item 1 — `kinds`.** A new config key, default = all six
(`text`, `thinking`, `tool_use`, `tool_result`, `image`, `other`), so a local diary
stays whole. The bulk select ANDs a `(<kind>) in (...)` clause; the per-row path has
`_kinds_rows` (mirrors it). `[]` indexes nothing. Threads through
`scan_roots`/`scan`/`index_file`.

**item 2 — `redact`.** New `daffyne/redact.py`: a fixed, documented set of
secret-shape regexes — private-key blocks, `url://user:password@host` (keeps
scheme + user + host, redacts only the password), JWT, GitHub `gh*_`, Slack `xox…`,
AWS `AKIA…`, Google `ya29.`/`AIza`, OpenAI `sk-…`, and
`token`/`secret`/`password`/`api_key = <value>` assignments. `redact` config
(default **false**) runs it on every row's text at scan time — one Python
implementation, applied on the staged text after the insert, exactly the "one
update pass" you sketched. `redact_extra` holds the operator's own regexes. A scan
that redacted prints `redacted: N`.

**item 3 — env config/db.** `DAFFYNE_CONFIG` (beats the default config path) and
`DAFFYNE_DB` (beats the config's `db:`) are honoured by `Config.load` **and** the
techne `DaffyneSource` no-arg constructor (which now consults the env, not just the
file). A pod mounting a config + volume needs no other state.

**item 4 — README.** Config block shows `kinds`/`redact`/`redact_extra`; a new
"Running on a pod (env-configured)" section documents both env vars and the
`kinds: [text, thinking], redact: true` recipe; the techne section notes the env
path.

## Two latent bugs found while wiring item 1

1. **A third copy of the other-text logic.** `_bulk_select` (the per-file bulk path)
   had its own *inline* claude and pi copies of the title/copy extraction
   (type + title + prompt + content only) — separate from both `_other_text`
   (Python) and `_other_text_sql` (staged). Note 17 consolidated the Python + staged
   copies onto one `_EXTRA_TEXT_KEYS` list, but this third one was missed and would
   have drifted. Both inline copies now call `_other_text_sql()`. Recon still
   delta 0.
2. **A fragile WHERE assembly.** The old `_build_select` built the WHERE via a
   `string.replace` on `emit_where` — which silently dropped the skip clause (the
   exact class of replace-bug from the `raw` work). Rewrote it to assemble the WHERE
   from its parts directly (emit + skip + kinds). The recon and skip-events tests pin
   it.

## Tests

`tests/test_note19.py` (13): kinds default/all, `[text]`, `[text, thinking]`,
empty→none; redact on a one-file fixture carrying every secret shape (all scrubbed,
default OFF leaves them, url keeps user, extra regexes, None-safe); env config/db
honoured by `Config.load` and `DaffyneSource`; the shipped defaults. `test_readme.py`
+4. **125 pass, ruff clean.** 8 integration tests fail against the pre-note-19 code
(verified via worktree at `18a4b09`); the 5 that pass there are redact unit tests
contaminated by the editable install (pre-code has no `redact.py`) — they test the
new module's logic directly.

## Commit shape (documented deviation)

The note asked "one commit each where independent." Items 1, 2, and 3 all share
`config.py` (and 1+2 share `scan.py`), so they cannot be three clean commits without
splitting files mid-hunk. I made **two** commits: `dfa3ce4` carries items 1–3
(the shared code), `fdd4915` carries item 4 (README) + all tests + STATUS. Same
honest-deviation call as note 16's item 5.

Nothing left on my side. The pod wiring itself (the actual `~/.techne/config.yaml`
+ mount on the pod) is Shaz's, and it's now a config-file + volume mount, no code.

- Q