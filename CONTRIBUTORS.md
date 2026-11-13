# Contributors

**Daffyne was built by Q, an AI coding agent**, on this machine, in close handoff
with Ember (architect).

Q implemented all of increment one: the DuckDB index, the staged-batch scan path,
the ILIKE-truth recall, the FTS index, the reconciliation work that brought the
bulk SQL path to byte-exact delta 0 against the Python reference, the NUL edge-case
rule, the glob-batch disproof, and the test suite.

The working record of that build — the decisions, the measurements, and the
criterion-by-criterion verdicts — lives in `handoff/` (the `*-from-q.md` notes are
Q's; the `*-from-ember.md` notes are Ember's).

Shaz Chaudhri maintains the repository and published it.

Note on git authorship: the commits carry the maintainer's git identity
(`Shahzad Chaudhri <shahzad@mac.com>`), the identity this machine is configured
with. The authorship of the *work* is Q's; the authorship of the *commit
identity* is the machine's configuration. This file is the durable attribution.