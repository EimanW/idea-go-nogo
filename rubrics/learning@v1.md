# learning@v1

Version: v1. Higher is better. Synthetic drafting rubric.

Level 5 is the official Section 5.1 anchor supplied by the user. Levels 0–4 are a monotonic scale down from it.

| Score | Meaning |
|---|---|
| 0 | no relevant learning opportunity |
| 1 | repeats an already mastered exercise |
| 2 | limited practice of existing skills |
| 3 | useful practice in testing and deployment |
| 4 | one substantial new skill aligned to the goal |
| 5 | teaches skills the student wants and shows well on a CV |

Half steps interpolate adjacent anchors. Use only supporting evidence in the prompt. Without support, abstain with score null and evidence_ids []. Confidence 0.7 denotes a synthetic draft, not calibrated certainty. Profile capacity contextualizes feasibility; it never substitutes for evidence.

## Worked examples

| Score | Evidence and rationale |
| --- | --- |
| 0 | The supplied plan gives students a finished site and requires no relevant implementation work. Rate 0. |
| 1 | The task repeats the same CRUD tutorial the student already completed. Rate 1. |
| 2 | The project gives the student practice with familiar SQL queries and HTML forms but adds no deeper deliverable. Rate 2. |
| 3 | The proposed pilot requires integration tests, deployment, and basic monitoring the student can demonstrate. Rate 3. |
| 4 | The student wants accessibility engineering, and the project includes keyboard and screen-reader validation against a concrete workflow. Rate 4. |
| 5 | The prototype combines stated interests in accessible interfaces, data processing, and test automation and produces a reviewable portfolio demo. Rate 5. |
