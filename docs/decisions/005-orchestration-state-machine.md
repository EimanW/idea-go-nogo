# ADR 005. Explicit orchestration state machine

**Date** 2026-12-06

**Status** Accepted for the real-mode branch.

## Context

Validate and Discover are long, multi-step runs with an audience question, an optional budget extension, parallel tool calls and independently failing model calls. The gateway owns authenticated profiles and idea versions. Challenges and what-if scenarios must reuse the original M11 request.

## Options considered

- **Several orchestrator processes.** Would need shared task state. Instead one orchestrator process owns active tasks and completed runs are recovered from durable traces.
- **Implicit control flow inside the agents.** Not chosen. Explicit states make interruption and the terminal outcomes (completed, declined, error) reportable.

## Decision

Validate moves from running to awaiting an audience answer, may wait for one bounded budget extension, then acquires evidence and evaluates it. Discover reads a bounded KB inventory, generates cited proposals in up to two debate rounds, and uses the same validators and M11 API. A terminal result is completed, declined, or error. Model calls can abstain independently. A missing KB does not prevent M4 acquisition.

The gateway owns authenticated profiles and idea versions. The orchestrator receives the profile snapshot, exposes state and SSE, and keeps the original M11 request for challenges and what-if scenarios. One orchestrator process owns active tasks.

Evidence is cached by the resolved idea text, including the audience answer. The score cache also includes the profile version and content, registry digests, evidence and computed features. Updating the profile reruns scoring and can reuse evidence. The deterministic verdict call runs again with the new run and idea version. TTL expiry retrieves fresh evidence.

## Consequences

Completed runs and their verdicts can be recovered from durable traces. An in-flight run interrupted by a process restart is reported as interrupted. Transient failures and abstentions do not enter the score cache. The orchestrator is a single replica.
