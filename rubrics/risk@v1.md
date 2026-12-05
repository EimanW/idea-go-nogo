# risk@v1

Version: v1. Higher is better. Synthetic drafting rubric.

Level 5 is the official Section 5.1 anchor supplied by the user. Levels 0–4 are a monotonic scale down from it.

| Score | Meaning |
|---|---|
| 0 | unmitigated severe legal and safety exposure |
| 1 | high sensitive-data and payment exposure |
| 2 | several unresolved privacy risks |
| 3 | moderate risks with concrete mitigations |
| 4 | low exposure with anonymous data |
| 5 | no legal, privacy, safety or platform-dependency concern |

Half steps interpolate adjacent anchors. Use only supporting evidence in the prompt. Without support, abstain with score null and evidence_ids []. Confidence 0.7 denotes a synthetic draft, not calibrated certainty. Profile capacity contextualizes feasibility; it never substitutes for evidence.
