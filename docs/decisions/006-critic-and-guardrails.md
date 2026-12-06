# ADR 006. Evidence critic and input rails

**Date** 2026-12-06

**Status** Accepted.

## Context

Fetched public text is untrusted and can carry injected instructions. Scores must cite evidence that was actually supplied, and unsupported claims should lower a score without letting any model decide the verdict. Only M5 may contact public providers in the cluster, and the local stack runs without hosted model credentials.

## Options considered

- **Semantic or model-based support checking.** Not used. Overlap is an inexpensive grounding signal and semantic support still requires review.
- **Silently clamping or repairing citations.** Not used. Citations must pass schema and provenance checks, and a score skips or abstains when it lacks supplied evidence IDs.

## Decision

Validate screens titles and idea descriptions via the orchestrator before persisting them in the gateway. The orchestrator also screens Discover requests, profile text used by agents, and clarification answers. It reuses the M5 instruction and markup sanitizer. Fetched quotes are untrusted, contaminated rows are dropped and counted, and remaining quotes are delimited before M10 sees them.

The critic checks lexical overlap, negation, and explicit numbers. It can check a supplied quote, load stored run evidence, or resolve a bounded number of citations via M6. The check never assigns the verdict. If a specific scored citation fails the challenge, the existing M11 accepted-objection mechanism applies the 0.5-point deduction. Duplicate citations cannot repeatedly reduce the same score.

## Consequences

Lexical overlap is strict and rejects paraphrase: in the 6 December Discover topic check the critic supported only 1 of 25 checked claims. Semantic support still requires review. Because the critic only feeds M11's existing objection mechanism, it cannot change the verdict rules.
