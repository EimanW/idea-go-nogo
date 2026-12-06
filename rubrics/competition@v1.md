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
