# ADR 004. Evidence critic and input rails

**Status** Accepted.

Validate screens titles and idea descriptions via the orchestrator before persisting them
in the gateway. The orchestrator also screens Discover requests, profile text used by
agents, and clarification answers. It reuses the M5 instruction and markup sanitizer.
Fetched quotes are untrusted, contaminated rows are dropped and counted, and remaining
quotes are delimited before M10 sees them. Tool and model citations pass schema and
provenance checks. A score skips or abstains when it lacks supplied evidence IDs.

The critic checks lexical overlap, negation, and explicit numbers. It can check a
supplied quote, load stored run evidence, or resolve a bounded number of citations via
M6. Overlap supplies an inexpensive grounding signal. Semantic support still requires
review. The check never assigns the verdict. If a specific scored citation fails the
challenge, the existing M11 accepted-objection mechanism applies the 0.5-point
deduction. Duplicate citations cannot repeatedly reduce the same score.

Only M5 contacts public providers in the cluster. The local stack runs without
hosted model credentials.
