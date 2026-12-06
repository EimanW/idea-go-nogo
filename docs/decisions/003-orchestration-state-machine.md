# ADR 003. Explicit orchestration state machine

**Status** Accepted for the real-mode branch.

Validate moves from running to awaiting an audience answer, may wait for one bounded
budget extension, then acquires evidence and evaluates it. Discover reads a bounded KB
inventory, generates cited proposals in up to two debate rounds, and uses the same
validators and M11 API. A terminal result is completed, declined, or error. Model calls
can abstain independently. A missing KB does not prevent M4 acquisition.

The gateway owns authenticated profiles and idea versions. The orchestrator receives the
profile snapshot, exposes state and SSE, and keeps the original M11 request for challenges
and what-if scenarios. One orchestrator process owns active tasks. Completed runs and
their verdicts can be recovered from durable traces. An in-flight run interrupted by a
process restart is reported as interrupted.

Evidence is cached by the resolved idea text, including the audience answer. The score
cache also includes the profile version and content, registry digests, evidence and
computed features. Updating the profile reruns scoring and can reuse evidence. The
deterministic verdict call runs again with the new run and idea version. TTL expiry
retrieves fresh evidence. Transient failures and abstentions do not enter the score cache.
