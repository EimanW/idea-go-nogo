# ADR 007. Tracing, replay and ingestion drift

**Date** 2026-12-06

**Status** Accepted.

## Context

The system needs to explain and reproduce every run, bound its spend, and notice when the knowledge base or verdict mix changes. Replay needs the original response bodies, so trace access must stay internal. The scorer response omits tokenizer counts.

## Options considered

- **A hosted tracing service.** Not used. Response bodies are required for offline replay, so trace access stays on the internal service and its persistent volume.
- **Exact token accounting.** Not available. Token accounting uses conservative estimates.
- **Webhook-driven drift checks.** Polling is used. A deployment with a post-ingestion hook can request an immediate refresh through the internal endpoint.

## Decision

One local JSONL file per run records the supervisor transitions, agent actions, internal HTTP attempts, responses, cache decisions and terminal usage. Each step belongs to a run and records immutable prompt and rubric digests. The M11 response keeps its original rubric identifiers and adds the digests.

Retry grants reserve capacity before dispatch. Pages count bounded upstream requests. M4 forwards the budget headers to M5 and caps the number of pages it schedules. Local calls have zero billed dollars. Timing reflects elapsed HTTP time. The process allows one explicit extension per run. Replay runs the original state machine through a mock transport with its recorded inputs and results. It detects unexpected calls and divergent results.

The drift monitor polls M6 coverage for a changed ingestion ledger. The report stores source freshness, niche coverage, and the change in verdict frequencies since the prior snapshot. Metrics and the dashboard summarize the latest 250 trace files.

## Consequences

The drift report returns no distance until both windows contain verdicts. Polling can coalesce ingest events between checks. Token counts are estimates, not billed usage.
