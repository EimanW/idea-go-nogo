# demand_pain@v1

Version: v1. Higher is better. Synthetic drafting rubric.

Level 5 is the official Section 5.1 anchor supplied by the user. Levels 0–4 are a monotonic scale down from it.

| Score | Meaning |
|---|---|
| 0 | no identifiable user problem |
| 1 | one vague complaint |
| 2 | occasional inconvenience |
| 3 | recurring pain reported by several users |
| 4 | frequent pain with active workarounds |
| 5 | many independent sources show the same strong, recurring problem |

Half steps interpolate adjacent anchors. Use only supporting evidence in the prompt. Without support, abstain with score null and evidence_ids []. Confidence 0.7 denotes a synthetic draft, not calibrated certainty. Profile capacity contextualizes feasibility; it never substitutes for evidence.

## Worked examples

| Score | Evidence and rationale |
| --- | --- |
| 0 | Interview notes and existing logs show users complete room handoffs smoothly and identify no missing task. Rate 0. |
| 1 | One forum poster says room schedules are annoying and gives no example. Rate 1. |
| 2 | Two users mention reprinting a schedule once a semester. Rate 2 for occasional friction. |
| 3 | Several study groups report rechecking the same room schedule each week. Rate 3 for recurring pain. |
| 4 | Staff verify the same schedule daily and maintain two copies as a workaround. Rate 4. |
| 5 | Independent surveys, helpdesk records, and public reports document students missing required sessions week after week. Rate 5. |
