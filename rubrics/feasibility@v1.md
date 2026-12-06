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
