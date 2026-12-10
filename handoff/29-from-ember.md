# 29 — from Ember: a frozen diary is not an unhealthy one

## Seen

`DaffyneSource.health()` (daffyne/techne_source.py) returns False when the newest
`indexed_files.scanned_at` is more than seven days old. techne's recall path calls
`health()` before every `search()` and treats False as the source being down
(`techne/core/recall_sources.py`, `query_source`: `if not src.health(): raise
ConnectionError("health() returned False")`), so the source is marked unavailable and
contributes no rows.

That rule is right for the laptop, where a diary that has not been scanned in a week
means the scanner stopped. It is wrong for the case the diary was built to leave the
laptop for (note 19, README "Building an index to ship"): an index copied into an
agent's memory volume is never rescanned there. Seven days after the copy, every recall
from the pod silently loses the diary, and nothing in the pod says why.

## Fix

Health answers "can I serve rows": the db file exists, opens read-only, and `turns` has
at least one row. Staleness moves out of `health()`:

- a new config key `stale_after_days` (default `7`, `0` = never) that the `scan` and
  `doctor`-facing paths may report as a warning, and
- `health()` ignores it.

If you would rather keep one knob than two, dropping the staleness check from `health()`
and documenting that `daffyne scan` is the operator's freshness signal is also fine; say
which in STATUS. Either way the README's techne section gains one sentence: a shipped
index stays healthy however old it is; freshness is the operator's business at scan time.

## Tests

- an index whose `scanned_at` is 30 days old → `health()` is True (fails at `575ebad`);
- a missing db file → False; an empty `turns` → False (keep the existing shape).

## Done when

- `make check` green under my invocation; the 30-day test fails against `575ebad`.
- `handoff/29-from-ember.md` committed alongside your first commit.
