# Verdict tuning

**FINAL HUMAN-LABELLED EVALUATION.**

Used 30 fixed, live M9 captures (0 draft labels, 30 final labels). LABEL SOURCE: FINAL HUMAN. All 30 cases use final_verdict or two agreeing independent reviewer verdicts. Promotion permitted. 14 cases had six dimension scores. False GOs count labelled NO-GO cases predicted GO. The uncalibrated full-corpus control restores each captured raw M10 score and holds the new evidence fixed.

## Previous live pipeline

_Recomputed against the current finalized human-labelled cohort._

| Expected ↓ / predicted → | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
| --- | ---: | ---: | ---: | ---: |
| GO | 0 | 5 | 0 | 3 |
| PIVOT | 0 | 6 | 0 | 2 |
| NO-GO | 0 | 3 | 0 | 5 |
| INSUFFICIENT_EVIDENCE | 0 | 3 | 0 | 3 |

Accuracy 30.0%. **False GOs: 0**.

## Full-corpus uncalibrated control

| Expected ↓ / predicted → | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
| --- | ---: | ---: | ---: | ---: |
| GO | 1 | 2 | 0 | 5 |
| PIVOT | 0 | 4 | 0 | 4 |
| NO-GO | 0 | 5 | 0 | 3 |
| INSUFFICIENT_EVIDENCE | 0 | 2 | 0 | 4 |

Accuracy 30.0%. **False GOs: 0**.

## Before tuning, updated pipeline

| Expected ↓ / predicted → | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
| --- | ---: | ---: | ---: | ---: |
| GO | 1 | 2 | 0 | 5 |
| PIVOT | 0 | 4 | 0 | 4 |
| NO-GO | 0 | 5 | 0 | 3 |
| INSUFFICIENT_EVIDENCE | 0 | 2 | 0 | 4 |

Accuracy 30.0%. **False GOs: 0**.

## After tuning

| Expected ↓ / predicted → | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
| --- | ---: | ---: | ---: | ---: |
| GO | 1 | 1 | 1 | 5 |
| PIVOT | 0 | 4 | 0 | 4 |
| NO-GO | 0 | 1 | 4 | 3 |
| INSUFFICIENT_EVIDENCE | 0 | 1 | 1 | 4 |

Accuracy 43.3%. **False GOs: 0**.

## Configuration decision

Compared 33 configurations on the same captures. The grid moves either threshold by five, the floor by half a point, and optionally transfers five weight points per profile from competition to feasibility or from feasibility to risk. Trials can change up to two knobs. Selection uses the fixed tuning split, prioritizes fewer false GOs without lowering agreement, and breaks ties by fewer changes and smaller moves. The fixed holdout confirms the single tuned choice with the same two checks.

The selected trial improved the tuning split and passed both holdout checks.

Selected GO threshold 70, NO-GO threshold 50, floor 1, and weight move none. Holdout accuracy 70.0%, holdout false GOs 0.

This is a small sample split from cases previously inspected during diagnosis, so even a holdout check is not a blind generalization estimate; a separate untouched corpus is required to estimate out-of-sample generalization.
