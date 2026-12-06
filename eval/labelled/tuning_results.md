# Verdict tuning

M11 used one fixed M9 capture across all configurations. The evaluation includes 30
ideas, 30 draft labels and 30 ideas with at least one successful M10
response. 18 ideas received scores in all six dimensions. False GOs count cases
expected to be NO-GO that received GO.

## Before

| Expected ↓ / predicted → | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
| --- | ---: | ---: | ---: | ---: |
| GO | 0 | 5 | 0 | 3 |
| PIVOT | 0 | 6 | 0 | 2 |
| NO-GO | 0 | 3 | 0 | 5 |
| INSUFFICIENT_EVIDENCE | 0 | 3 | 0 | 3 |

Accuracy 30.0%. **False GOs: 0**.

## After

| Expected ↓ / predicted → | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
| --- | ---: | ---: | ---: | ---: |
| GO | 0 | 5 | 0 | 3 |
| PIVOT | 0 | 6 | 0 | 2 |
| NO-GO | 0 | 3 | 0 | 5 |
| INSUFFICIENT_EVIDENCE | 0 | 3 | 0 | 3 |

Accuracy 30.0%. **False GOs: 0**.

## Configuration decision

Tested two separate, two-point threshold changes.

- `T_go` 70 → 72: 30.0% overall agreement, 0 false GOs.
- `T_no` 50 → 52: 30.0% overall agreement, 0 false GOs.

Neither candidate improved the tuning subset without a regression in agreement or false GOs.
Selected `T_go=70` and `T_no=50`.
The floor and weights use the existing versioned configuration.

The selected configuration produced 0 GO, 17 PIVOT,
0 NO-GO and 13 INSUFFICIENT_EVIDENCE.
The distribution is part of the result when interpreting the false-GO count.

The fixed split has 20 tuning cases and
10 holdout cases. Coverage and draft labels limit what this
experiment can establish. Re-evaluate the same candidates after independent labels and
better source coverage, then validate any change on another held-out set.
