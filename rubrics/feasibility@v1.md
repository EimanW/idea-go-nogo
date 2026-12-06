# feasibility@v1

Version: v1. Higher is better. Synthetic drafting rubric.

Level 5 is the official Section 5.1 anchor supplied by the user. Levels 0–4 are a monotonic scale down from it.

| Score | Meaning |
|---|---|
| 0 | impossible within stated resources |
| 1 | major hardware and expertise gaps |
| 2 | scope exceeds available team-hours |
| 3 | manageable scope with one unresolved dependency |
| 4 | small scope using familiar tools |
| 5 | fits the student’s hours, skills and compute with margin |

Half steps interpolate adjacent anchors. Use only supporting evidence in the prompt. Without support, abstain with score null and evidence_ids []. Confidence 0.7 denotes a synthetic draft, not calibrated certainty. Profile capacity contextualizes feasibility; it never substitutes for evidence.

## Worked examples

| Score | Evidence and rationale |
| --- | --- |
| 0 | The only implementation plan requires a licensed specialty sensor and a dedicated lab the team cannot access this term. Rate 0. |
| 1 | A wearable prototype depends on custom electronics and embedded expertise the team lacks. Rate 1. |
| 2 | Comparable implementations require 160 team-hours and the profile allows 80. Rate 2. |
| 3 | A small scheduling app fits the documented team-hours if a test data export is approved. Rate 3. |
| 4 | The team knows Python and SQLite, and an analogous single-library booking prototype fits its laptop and term. Rate 4. |
| 5 | A tested local import-and-report prototype took 20 hours, the team has 80, and every required dependency is available. Rate 5. |
