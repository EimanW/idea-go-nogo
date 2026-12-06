# competition@v1

Version: v1. Higher is better. Synthetic drafting rubric.

Level 5 is the official Section 5.1 anchor supplied by the user. Levels 0–4 are a monotonic scale down from it.

| Score | Meaning |
|---|---|
| 0 | dominant free identical alternatives |
| 1 | many mature identical alternatives |
| 2 | several strong substitutes |
| 3 | some substitutes with unmet needs |
| 4 | few direct alternatives for this niche |
| 5 | few or weak direct competitors, so there is room to enter |

Half steps interpolate adjacent anchors. Use only supporting evidence in the prompt. Without support, abstain with score null and evidence_ids []. Confidence 0.7 denotes a synthetic draft, not calibrated certainty. Profile capacity contextualizes feasibility; it never substitutes for evidence.

## Worked examples

| Score | Evidence and rationale |
| --- | --- |
| 0 | Three widely deployed free room calendars already offer the complete proposed workflow. An identical calendar would enter at 0. |
| 1 | Five mature commercial catalogues offer identical search and checkout, and the proposed catalogue has no switching benefit. Rate 1. |
| 2 | The incumbent workshop tools already cover inventory and stock alerts, but require separate logins. Rate 2 for strong substitutes. |
| 3 | Campus teams use spreadsheets and shared boards, and both lack one-step lab handoffs. Rate 3 for some substitutes with a gap. |
| 4 | A single small niche tool handles handoffs and general calendars cover only part of the workflow. Rate 4. |
| 5 | Three independent comparisons found only abandoned or incomplete tools for bulk accessible-room notices. Rate 5 for weak direct competition. |
