# Architecture decision records

Every ADR has a unique sequential number and the same sections: Date, Status, Context, Options considered, Decision, Consequences.

| ADR | Title |
|---|---|
| [001](001-starter-platform.md) | Run the starter platform on kind with Calico |
| [002](002-finetuning-approach.md) | Evidence-backed dimension scoring with local QLoRA and CPU serving |
| [003](003-controlled-evidence-acquisition.md) | Controlled public evidence acquisition |
| [004](004-hybrid-retrieval.md) | PostgreSQL hybrid retrieval |
| [005](005-orchestration-state-machine.md) | Explicit orchestration state machine |
| [006](006-critic-and-guardrails.md) | Evidence critic and input rails |
| [007](007-agentops-tracing-and-drift.md) | Tracing, replay and ingestion drift |

Numbering history: before this change two ADRs were numbered 001 and two were numbered 003. They were renumbered in the order shown above. Old to new: 001-finetuning-approach to 002, 002-controlled-evidence-acquisition to 003, 003-hybrid-retrieval to 004, 003-orchestration-state-machine to 005, 004-critic-and-guardrails to 006, 005-agentops-tracing-and-drift to 007. 001-starter-platform keeps 001.
