# Daffyne increment one — acceptance

Written in human language first, as the methodology asks. The builder (Q) translates
these into a test plan and tests before writing code; the architect (Ember) validates
the result against this file, not against the code. Each criterion names what a
person can observe. "The archive" means the real transcripts on Qaf; tests use the
synthetic fixtures, validation uses the archive.

1. **Scan builds the index from both kinds of transcript.** Given a folder with
   Claude Code transcripts (including one in a subfolder) and pi transcripts, `daffyne
   scan` finishes, and `daffyne status` reports a file count and a turn count that match
   what the files contain. A transcript line with three content blocks counts as three
   turns at the same line number.

2. **An exact phrase is found with its provenance.** A phrase that occurs once in the
   fixtures is returned by `daffyne recall` as one hit whose `file:line` points at the
   line that holds it. On the archive, a known phrase from this week returns within one
   second.

3. **Filters narrow, never widen.** `--since` drops older turns, `--source pi` returns
   only pi turns, `--role assistant` only assistant turns, `--project gojira` only turns
   whose project path contains "gojira". Combining filters intersects them.

4. **Scan is incremental and honest about it.** Re-running `scan` with nothing changed
   re-reads no file and says so (0 changed). Appending one line to one transcript and
   re-running indexes only that file and adds only its new turns. `--rebuild` starts
   from nothing and arrives at the same counts.

5. **SQL is read-only.** `daffyne sql` runs a SELECT and prints rows. It refuses
   INSERT/UPDATE/DELETE/CREATE/DROP/ATTACH/COPY/PRAGMA and multi-statement input
   with exit code 2 and a one-line reason, without touching the database.

6. **Transcripts are never modified.** The checksums of every file under the roots
   are identical before and after `scan --rebuild`, `recall`, `sql` and `mcp`.

7. **The MCP server answers.** With the server registered, a `daffyne_recall` call from a
   Claude Code session and from a pi session returns the same hits as the CLI for the
   same query.

8. **techne recall consults the diary.** With the plugin installed, allowed in
   `recall.allowed_sources` and placed in `recall.order`, `techne_recall` on a topic
   that exists only in the transcripts returns a row whose `recall_source` is `daffyne`
   and whose `source_url` opens to the right line. With the plugin not allowed, techne
   behaves exactly as before.

9. **It is honest when it has nothing.** `recall` with no db says to run `scan` (exit 2);
   `recall` with no hits prints nothing and exits 0; `status` on an empty root says 0
   files, 0 turns.

10. **Performance on the archive.** `scan --rebuild` under 30 s, a no-change `scan`
    under 1 s, `recall` under 1 s, measured with `time` and written into the handoff.

## What validation looks like

Ember runs the builder's test plan as the runner (deterministic: pass/fail per step,
no interpretation), then checks criteria 2, 6, 7, 8 and 10 against the archive by
hand, and reads the diff once for one thing only: any code path that could write to
a transcript or open the db read-write from `recall`, `sql` or `mcp`.
