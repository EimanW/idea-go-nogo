# Verdict diagnosis before retrieval and calibration changes

The local M4 + 130-card M6 + native M10 capture contains 30 labelled cases. Labels and thresholds were held fixed. The dimension columns show score (confidence).

- The evidence gate failed in 3 cases. All three had one platform, despite having at least ten evidence items.
- Dimension abstentions blocked 10 more cases. The confidence gate blocked 0.
- The 17 scored verdicts ranged from 27 to 64 (median 50), below the GO threshold of 70. The dimension floor was also breached by 17 scored cases, including feasibility in 17.
- M10 returned feasibility 1.0 for 30 cases across every profile and scope. That systematic collapse independently rules out GO. M11 currently emits PIVOT on a floor breach even when the weighted result is below T_no.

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
