# Verdict tuning

Used 30 fixed, live M9 captures (30 draft labels). LABEL SOURCE: DRAFT. No human labels are filled in labelling_sheet.csv yet, so every case uses its draft label. Treat these numbers as provisional. 14 cases had six dimension scores. False GOs count labelled NO-GO cases predicted GO. The uncalibrated full-corpus control restores each captured raw M10 score and holds the new evidence fixed.

## Previous live pipeline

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

Compared 33 configurations on the same captures. The grid moves either threshold by five, the floor by half a point, and optionally transfers five weight points per profile from competition to feasibility or from feasibility to risk. Trials can change up to two knobs. Selection uses the fixed 20-case tuning split, prioritizes fewer false GOs without lowering agreement, and breaks ties by fewer changes and smaller moves. The fixed 10-case holdout confirms the single tuned choice with the same two checks.

The selected trial improved the tuning split and passed both holdout checks.

Selected GO threshold 70, NO-GO threshold 50, floor 1, and weight move none. Holdout accuracy 70.0%, holdout false GOs 0.

This is a small sample. The held-out check limits tuning bias, while a separate corpus is still needed to estimate generalization. The previously reported 70.0% holdout accuracy was computed on ten cases drawn from the same 30-case cohort previously inspected in `eval/labelled/diagnosis.md` using draft labels, so it is provisional and is not a blind generalization estimate. Likewise, `eval/results/captures/selected-config.yaml` (`floor: 1.0`) and `eval/results/tuning.json` record that provisional draft-label experiment rather than finalized human-approved tuning; PR #26 subsequently applied `floor: 1.0` to `services/verdict/config/verdict.yaml`, which still requires verification against finalized human labels.
