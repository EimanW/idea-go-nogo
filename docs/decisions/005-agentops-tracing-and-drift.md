# ADR 005. Tracing, replay and ingestion drift

**Status** Accepted.

One local JSONL file per run records the supervisor transitions, agent actions,
internal HTTP attempts, responses, cache decisions and terminal usage. Each step belongs
to a run and records immutable prompt and rubric digests. The M11 response keeps its
original rubric identifiers and adds the digests. Response bodies are required for
offline replay, so trace access stays on the internal service and its persistent volume.

Retry grants reserve capacity before dispatch. Pages count bounded upstream requests.
M4 forwards the budget headers to M5 and caps the number of pages it schedules.
Token accounting uses conservative estimates because the current scorer response omits
tokenizer counts. Local calls have zero billed dollars. Timing reflects elapsed HTTP
time. The process allows one explicit extension per run. Replay runs the original state
machine through a mock transport with its recorded inputs and results. It detects
unexpected calls and divergent results.

The drift monitor polls M6 coverage for a changed ingestion ledger. The report stores
source freshness, niche coverage, and the change in verdict frequencies since the prior
snapshot. It returns no distance until both windows contain verdicts. Polling can
coalesce ingest events between checks. A deployment with a post-ingestion hook can
request an immediate refresh through the internal endpoint. Metrics and the dashboard
summarize the latest 250 trace files.
