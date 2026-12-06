# differentiation@v1

Version: v1. Higher is better. Synthetic drafting rubric.

Level 5 is the official Section 5.1 anchor supplied by the user. Levels 0–4 are a monotonic scale down from it.

| Score | Meaning |
|---|---|
| 0 | exact copy with no advantage |
| 1 | cosmetic changes only |
| 2 | minor workflow improvement |
| 3 | clear niche-specific workflow |
| 4 | distinct validated useful capability |
| 5 | a clear gap that existing products do not address |

Half steps interpolate adjacent anchors. Use only supporting evidence in the prompt. Without support, abstain with score null and evidence_ids []. Confidence 0.7 denotes a synthetic draft, not calibrated certainty. Profile capacity contextualizes feasibility; it never substitutes for evidence.

## Worked examples

| Score | Evidence and rationale |
| --- | --- |
| 0 | The proposal copies the incumbent room calendar's fields, reminders, and audience. Rate 0. |
| 1 | The proposed room calendar changes icons and colors, with the same workflow. Rate 1. |
| 2 | The room calendar needs one fewer click to download the same timetable. Rate 2. |
| 3 | The prototype handles first-time guided handoffs for student lab stewards, a workflow general calendars overlook. Rate 3. |
| 4 | A tested room-schedule prototype lets screen-reader users review last-minute accessible entrance changes independently. Rate 4. |
| 5 | Independent comparisons and user interviews show that existing catalogues omit offline shelf labels and that coordinators need them on shift. Rate 5. |
