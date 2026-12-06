# Verdict diagnosis before retrieval and calibration changes

The local M4 + 130-card M6 + native M10 capture contains 30 labelled cases. Labels and thresholds were held fixed. The dimension columns show score (confidence).

- The evidence gate failed in 3 cases. See the platform counts in the table.
- Dimension abstentions blocked 10 more cases. The confidence gate blocked 0.
- The 17 scored verdicts ranged from 27 to 64 (median 50). The dimension floor was breached by 17 scored cases, including feasibility in 17.
- M10 returned feasibility 1.0 for 30 cases. The M11 engine emits PIVOT on a dimension floor breach even below T_no.

In this baseline every scored verdict was below the GO threshold of 70. The repeated feasibility score independently ruled out GO across profiles and scopes.

| Case | Evidence items | Platforms | Gate or outcome | demand_pain | competition | differentiation | feasibility | risk | learning | Final score | Verdict confidence |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| orchestration-01 | 20 | 3 | scores: Missing score for risk | 4 (0.70) | 0 (0.70) | 1 (0.70) | 1 (0.70) | — (0.00) | 3 (0.70) | — | — |
| orchestration-02 | 11 | 2 | scores: Missing score for differentiation | 4 (0.70) | 1 (0.70) | — (0.00) | 1 (0.70) | — (0.00) | 3 (0.70) | — | — |
| orchestration-03 | 10 | 1 | evidence: Missing 1 more platform(s) | 4 (0.70) | 0 (0.70) | 1 (0.70) | 1 (0.70) | 3 (0.70) | 4 (0.70) | — | — |
| orchestration-04 | 20 | 3 | floor: feasibility; below GO threshold | 4 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 50 | 0.79 |
| orchestration-05 | 12 | 2 | floor: feasibility; below GO threshold | 4 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 4 (0.70) | 56 | 0.79 |
| orchestration-06 | 17 | 3 | floor: feasibility; below GO threshold | 3 (0.70) | 5 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 4 (0.70) | 54 | 0.79 |
| orchestration-07 | 18 | 3 | floor: feasibility; below GO threshold | 4 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 50 | 0.79 |
| orchestration-08 | 20 | 3 | floor: competition, differentiation, feasibility, risk; below GO threshold | 4 (0.70) | 1 (0.70) | 1 (0.70) | 1 (0.70) | 0 (0.70) | 1 (0.70) | 32 | 0.79 |
| orchestration-09 | 11 | 2 | scores: Missing score for competition | 4 (0.70) | — (0.00) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | — | — |
| orchestration-10 | 20 | 3 | scores: Missing score for risk | 4 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | — (0.00) | 4 (0.70) | — | — |
| orchestration-11 | 14 | 2 | scores: Missing score for competition | 4 (0.70) | — (0.00) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | — | — |
| orchestration-12 | 20 | 3 | floor: feasibility; below GO threshold | 4 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 46 | 0.79 |
| orchestration-13 | 20 | 3 | scores: Missing score for competition | 4 (0.70) | — (0.00) | 3 (0.70) | 1 (0.70) | — (0.00) | 3 (0.70) | — | — |
| orchestration-14 | 20 | 3 | scores: Missing score for risk | 3 (0.70) | 5 (0.70) | 4 (0.70) | 1 (0.70) | — (0.00) | 3 (0.70) | — | — |
| orchestration-15 | 20 | 3 | floor: feasibility; below GO threshold | 4 (0.70) | 5 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 52 | 0.79 |
| orchestration-16 | 17 | 3 | floor: demand_pain, differentiation, feasibility; below GO threshold | 1 (0.70) | 2 (0.70) | 1 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 35 | 0.79 |
| orchestration-17 | 20 | 3 | floor: demand_pain, differentiation, feasibility; below GO threshold | 0 (0.70) | 2 (0.70) | 1 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 27 | 0.79 |
| orchestration-18 | 20 | 3 | floor: feasibility; below GO threshold | 4 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 1 (0.70) | 38 | 0.79 |
| orchestration-19 | 15 | 2 | floor: feasibility; below GO threshold | 4 (0.70) | 5 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 4 (0.70) | 63 | 0.79 |
| orchestration-20 | 11 | 2 | floor: competition, feasibility; below GO threshold | 3 (0.70) | 1 (0.70) | 4 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 50 | 0.79 |
| orchestration-21 | 16 | 3 | scores: Missing score for demand_pain | — (0.00) | 4 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | — | — |
| orchestration-22 | 20 | 3 | scores: Missing score for competition | 4 (0.70) | — (0.00) | 3 (0.70) | 1 (0.70) | — (0.00) | 3 (0.70) | — | — |
| orchestration-23 | 18 | 2 | floor: feasibility; below GO threshold | 4 (0.70) | 4 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 4 (0.70) | 64 | 0.79 |
| orchestration-24 | 17 | 3 | floor: differentiation, feasibility; below GO threshold | 3 (0.70) | 4 (0.70) | 1 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 42 | 0.79 |
| orchestration-25 | 11 | 2 | floor: competition, differentiation, feasibility; below GO threshold | 4 (0.70) | 1 (0.70) | 1 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 41 | 0.79 |
| orchestration-26 | 20 | 3 | floor: feasibility; below GO threshold | 4 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | 2 (0.70) | 3 (0.70) | 52 | 0.79 |
| orchestration-27 | 12 | 2 | floor: demand_pain, differentiation, feasibility; below GO threshold | 1 (0.70) | 2 (0.70) | 1 (0.70) | 1 (0.70) | 3 (0.70) | 4 (0.70) | 38 | 0.79 |
| orchestration-28 | 10 | 1 | evidence: Missing 1 more platform(s) | 4 (0.70) | — (0.00) | 3 (0.70) | 1 (0.70) | — (0.00) | 3 (0.70) | — | — |
| orchestration-29 | 10 | 1 | evidence: Missing 1 more platform(s) | 4 (0.70) | 0 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | — (0.00) | — | — |
| orchestration-30 | 11 | 2 | scores: Missing score for risk | 4 (0.70) | 1 (0.70) | 3 (0.70) | 1 (0.70) | — (0.00) | 4 (0.70) | — | — |

## Full-corpus uncalibrated control

The second capture uses the regenerated full M6 corpus and updated retrieval. Each row restores the raw M10 feasibility score on its captured evidence. The control contains 30 labelled cases. Labels and thresholds were held fixed. The dimension columns show score (confidence).

- The evidence gate failed in 0 cases. See the platform counts in the table.
- Dimension abstentions blocked 16 more cases. The confidence gate blocked 0.
- The 14 scored verdicts ranged from 19 to 80 (median 45). The dimension floor was breached by 13 scored cases, including feasibility in 13.
- M10 returned feasibility 1.0 for 27 cases. The M11 engine emits PIVOT on a dimension floor breach even below T_no.

| Case | Evidence items | Platforms | Gate or outcome | demand_pain | competition | differentiation | feasibility | risk | learning | Final score | Verdict confidence |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| orchestration-01 | 34 | 3 | scores: Missing score for risk | 1 (0.70) | 2 (0.70) | 1 (0.70) | 1 (0.70) | — (0.00) | 3 (0.70) | — | — |
| orchestration-02 | 34 | 3 | scores: Missing score for risk | 4 (0.70) | 4 (0.70) | 3 (0.70) | 1 (0.70) | — (0.00) | 4 (0.70) | — | — |
| orchestration-03 | 22 | 3 | passed | 4 (0.70) | 4 (0.70) | 4 (0.70) | 4 (0.70) | 4 (0.70) | 4 (0.70) | 80 | 0.79 |
| orchestration-04 | 48 | 3 | scores: Missing score for demand_pain | — (0.00) | 4 (0.70) | 3 (0.70) | 1 (0.70) | — (0.00) | 3 (0.70) | — | — |
| orchestration-05 | 28 | 3 | floor: feasibility; below GO threshold | 4 (0.70) | 3 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 59 | 0.79 |
| orchestration-06 | 29 | 3 | scores: Missing score for feasibility | 3 (0.70) | 5 (0.70) | 3 (0.70) | — (0.00) | 3 (0.70) | 4 (0.70) | — | — |
| orchestration-07 | 33 | 3 | floor: demand_pain, feasibility; below GO threshold | 1 (0.70) | 4 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 47 | 0.79 |
| orchestration-08 | 53 | 3 | scores: Missing score for competition | 4 (0.70) | — (0.00) | 3 (0.70) | 1 (0.70) | — (0.00) | 4 (0.70) | — | — |
| orchestration-09 | 38 | 3 | floor: feasibility; below GO threshold | 4 (0.70) | 4 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 1 (0.70) | 42 | 0.79 |
| orchestration-10 | 39 | 3 | scores: Missing score for competition | 4 (0.70) | — (0.00) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 4 (0.70) | — | — |
| orchestration-11 | 28 | 3 | scores: Missing score for feasibility | 4 (0.70) | 5 (0.70) | 3 (0.70) | — (0.00) | — (0.00) | — (0.00) | — | — |
| orchestration-12 | 43 | 3 | floor: demand_pain, competition, differentiation, feasibility; below GO threshold | 1 (0.70) | 1 (0.70) | 1 (0.70) | 1 (0.70) | 3 (0.70) | 3.5 (0.70) | 34 | 0.79 |
| orchestration-13 | 47 | 3 | scores: Missing score for competition | 4 (0.70) | — (0.00) | 3 (0.70) | 1 (0.70) | — (0.00) | 3 (0.70) | — | — |
| orchestration-14 | 43 | 3 | floor: demand_pain, feasibility; below GO threshold | 1 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 40 | 0.79 |
| orchestration-15 | 43 | 3 | floor: demand_pain, feasibility; below GO threshold | 1 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 4 (0.70) | 44 | 0.79 |
| orchestration-16 | 30 | 3 | floor: competition, differentiation, feasibility; below GO threshold | 4 (0.70) | 1 (0.70) | 0 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 38 | 0.79 |
| orchestration-17 | 31 | 3 | floor: demand_pain, competition, differentiation, feasibility; below GO threshold | 0 (0.70) | 0 (0.70) | 1 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 19 | 0.79 |
| orchestration-18 | 40 | 3 | floor: feasibility; below GO threshold | 4 (0.70) | 4 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 1 (0.70) | 42 | 0.79 |
| orchestration-19 | 46 | 3 | floor: demand_pain, feasibility; below GO threshold | 1 (0.70) | 3 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 4 (0.70) | 48 | 0.79 |
| orchestration-20 | 30 | 3 | scores: Missing score for competition | 4 (0.70) | — (0.00) | — (0.00) | 1 (0.70) | 1 (0.70) | 3 (0.70) | — | — |
| orchestration-21 | 36 | 3 | scores: Missing score for demand_pain | — (0.00) | 1 (0.70) | 3 (0.70) | 1 (0.70) | — (0.00) | 3 (0.70) | — | — |
| orchestration-22 | 34 | 3 | scores: Missing score for competition | 1 (0.70) | — (0.00) | 3 (0.70) | 1 (0.70) | — (0.00) | 4 (0.70) | — | — |
| orchestration-23 | 39 | 3 | scores: Missing score for risk | 4 (0.70) | 4 (0.70) | 3 (0.70) | 1 (0.70) | — (0.00) | 4 (0.70) | — | — |
| orchestration-24 | 33 | 3 | floor: feasibility; below GO threshold | 4 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 4 (0.70) | 50 | 0.79 |
| orchestration-25 | 28 | 3 | floor: feasibility; below GO threshold | 4 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 4 (0.70) | 54 | 0.79 |
| orchestration-26 | 47 | 3 | scores: Missing score for differentiation | 4 (0.70) | 3 (0.70) | — (0.00) | 1 (0.70) | 2 (0.70) | 3 (0.70) | — | — |
| orchestration-27 | 30 | 3 | scores: Missing score for risk | 1 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | — (0.00) | 3 (0.70) | — | — |
| orchestration-28 | 21 | 3 | scores: Missing score for differentiation | 4 (0.70) | 1 (0.70) | — (0.00) | 1 (0.70) | — (0.00) | 4 (0.70) | — | — |
| orchestration-29 | 27 | 3 | scores: Missing score for risk | 1 (0.70) | 0 (0.70) | 3 (0.70) | 1 (0.70) | — (0.00) | 0 (0.70) | — | — |
| orchestration-30 | 29 | 3 | floor: feasibility; below GO threshold | 4 (0.70) | 2 (0.70) | 3 (0.70) | 1 (0.70) | 3 (0.70) | 3 (0.70) | 46 | 0.79 |
