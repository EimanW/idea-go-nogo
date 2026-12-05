# M10 evidence-backed scoring evaluation

**Labels are synthetic, hand_checked=false. Human review is pending.**

360 rows / 60 ideas; 43 train, 5 validation, 12 test ideas (72 test rows). Base and tuned use identical per-dimension prompts and greedy generation.

| Set | Run | Penalized MAE | Valid-only MAE (n) | Within 1 | Valid JSON | Schema valid | Real cited ids | Latency s/score | USD/score | Verdict agreement |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| In-distribution | base_1b | 5.000 | n/a (0) | 0.0% | 30.6% | 0.0% | n/a | 2.119 | 0.00000000 | 0.0% |
| OOD | base_1b | 5.000 | n/a (0) | 0.0% | 26.7% | 0.0% | n/a | 2.345 | 0.00000000 | 0.0% |
| In-distribution | tuned_1b | 0.200 | 0.130 (69) | 95.7% | 100.0% | 98.6% | 98.8% | 0.859 | 0.00000000 | 80.0% |
| OOD | tuned_1b | 1.443 | 1.443 (53) | 49.1% | 100.0% | 100.0% | 100.0% | 0.766 | 0.00000000 | 50.0% |
| In-distribution | tuned_1b_v2 | 1.807 | 1.807 (70) | 44.3% | 100.0% | 100.0% | 100.0% | 0.857 | 0.00000000 | 50.0% |
| OOD | tuned_1b_v2 | 2.274 | 2.274 (53) | 20.8% | 100.0% | 100.0% | 100.0% | 0.708 | 0.00000000 | 25.0% |
| In-distribution | hosted | pending: no key | — | — | — | — | — | — | — | — |

V1 checkpoint 200 had validation loss 0.011. The first loss ≤0.005 was at iteration 250.

Best local adapter by OOD penalized MAE: `jobs/finetune/adapters/llama1b_v1_selected`.

The selected adapter's penalized MAE is 0.200 in-distribution and 1.443 OOD. Its valid-only MAE is 0.130 in-distribution and 1.443 OOD. OOD has 60 rows across ten unseen domains with paraphrased and conflicting evidence and unsupported dimensions.

V1 penalized MAE changes from 0.200 in-distribution to 1.443 OOD. V1 OOD schema validity is 100.0%, and abstention accuracy is 0.0%.

The near-zero v1 validation loss reflects repeated evidence patterns in the synthetic generator even across the idea split. V2 uses paraphrases, shuffled evidence and distractors on the original training and validation ideas. OOD rows are excluded from training. The OOD set is also used for model selection, so its numbers are descriptive.

MAE uses numeric draft labels; invalid or unsupported predictions incur error 5. Valid-only MAE excludes invalid responses and predicted abstentions and reports its denominator; n/a means zero eligible outputs. Gold abstentions are excluded from MAE and scored separately for abstention accuracy. Real-id share is micro-averaged over all cited ids, including malformed predictions; No citations means n/a. JSON validity checks whether a JSON object can be extracted. Full schema validity adds score range, half steps and evidence rules. Latency excludes model loading. Local API cost is zero; this excludes electricity/hardware.

Verdicts group all six rows per idea, with portfolio weights 15/15/15/25/10/20 and weighted sum / 5; GO ≥70, NO-GO <50. Gold groups with null scores are ineligible; invalid/abstaining predictions on eligible groups count as disagreement.

## base_1b

Per-dimension MAE: {"demand_pain": 5.0, "competition": 5.0, "differentiation": 5.0, "feasibility": 5.0, "risk": 5.0, "learning": 5.0}

Abstention accuracy: 0.0%; eligible verdict ideas: 10; invalid predicted verdicts: 10.

| Gold / predicted | GO | PIVOT | NO-GO |
|---|---:|---:|---:|
| GO | 0 | 0 | 0 |
| PIVOT | 0 | 0 | 0 |
| NO-GO | 0 | 0 | 0 |

## base_1b_ood

Per-dimension MAE: {"demand_pain": 5.0, "competition": 5.0, "differentiation": 5.0, "feasibility": 5.0, "risk": 5.0, "learning": 5.0}

Abstention accuracy: 0.0%; eligible verdict ideas: 4; invalid predicted verdicts: 4.

| Gold / predicted | GO | PIVOT | NO-GO |
|---|---:|---:|---:|
| GO | 0 | 0 | 0 |
| PIVOT | 0 | 0 | 0 |
| NO-GO | 0 | 0 | 0 |

## tuned_1b

Per-dimension MAE: {"demand_pain": 0.3181818181818182, "competition": 0.041666666666666664, "differentiation": 0.0, "feasibility": 0.0, "risk": 0.4166666666666667, "learning": 0.45454545454545453}

Abstention accuracy: 0.0%; eligible verdict ideas: 10; invalid predicted verdicts: 1.

| Gold / predicted | GO | PIVOT | NO-GO |
|---|---:|---:|---:|
| GO | 0 | 0 | 0 |
| PIVOT | 0 | 4 | 1 |
| NO-GO | 0 | 0 | 4 |

## tuned_1b_ood

Per-dimension MAE: {"demand_pain": 1.3, "competition": 1.75, "differentiation": 0.75, "feasibility": 2.0, "risk": 1.5, "learning": 1.4}

Abstention accuracy: 0.0%; eligible verdict ideas: 4; invalid predicted verdicts: 0.

| Gold / predicted | GO | PIVOT | NO-GO |
|---|---:|---:|---:|
| GO | 0 | 0 | 1 |
| PIVOT | 0 | 2 | 0 |
| NO-GO | 0 | 1 | 0 |

## tuned_1b_v2

Per-dimension MAE: {"demand_pain": 1.7727272727272727, "competition": 1.625, "differentiation": 1.7083333333333333, "feasibility": 1.7916666666666667, "risk": 1.875, "learning": 2.090909090909091}

Abstention accuracy: 0.0%; eligible verdict ideas: 10; invalid predicted verdicts: 0.

| Gold / predicted | GO | PIVOT | NO-GO |
|---|---:|---:|---:|
| GO | 0 | 0 | 0 |
| PIVOT | 0 | 0 | 5 |
| NO-GO | 0 | 0 | 5 |

## tuned_1b_v2_ood

Per-dimension MAE: {"demand_pain": 2.2, "competition": 1.65, "differentiation": 2.25, "feasibility": 2.6666666666666665, "risk": 2.388888888888889, "learning": 2.8}

Abstention accuracy: 0.0%; eligible verdict ideas: 4; invalid predicted verdicts: 0.

| Gold / predicted | GO | PIVOT | NO-GO |
|---|---:|---:|---:|
| GO | 0 | 0 | 1 |
| PIVOT | 0 | 0 | 2 |
| NO-GO | 0 | 0 | 1 |

![Training and validation loss](loss_1b.png)

![Training and validation loss](loss_1b_v2.png)

## Concrete OOD failure or non-improvement case

`ood_0009:learning` — Shelf-stable batch notebook; gold score None. Base error 5.0, tuned error 5.0 (abstentions use 0/5 for this illustration).

This case illustrates an OOD error or a tie in which fine-tuning provided no scoring improvement. The training set is small and uses repeated signal language; learning the output format does not guarantee correct interpolation of every rubric level. This is an interpretation of the observed error, not a proven causal attribution.

The model scored 4.0 using card_a009#c2. The draft abstains because the prompt has no evidence supporting the learning score.

Prompt:
```text
IDEA: Shelf-stable batch notebook: Record ingredient lots for a research kitchen's classroom experiments and export reproducible recipes.
PROFILE: hours=10, weeks=6, team=2, skills=Python,spreadsheets, goal=portfolio
EVIDENCE: [card_a009#c0] One instructor requested batch tracking after two inconsistent recipes. Other kitchens have not been interviewed. (github) [card_a009#c1] Two inventory tools already track lots, but neither links them to classroom recipe revisions. (reddit) [card_a009#c2] The proposed spreadsheet import is familiar. No note mentions whether the pilot handles allergy advice, addresses, or external services. (hackernews)
```

Base:
```text
```json
{
    "idea": {
        "name": "Shelf- Stable Batch Notebook",
        "description": "Record ingredient lots for a research kitchen's classroom experiments and export reproducible recipes.",
        "time_required": "10 hours",
        "time_required_per_skill": {
            "Python": "2 hours",
            "Spreadsheets": "1 hour"
        },
        "team": {
            "instructor": "2 people",
            "team_size": "2"
        },
        "skills": {
            "Python": "1 hour",
            "Spreadsheets": "1 hour"
        },
        "goal": {
            "portfolio": "1 year",
            "research kitchen": "6 weeks"
        },
        "evidence": [
            ["One instructor requested batch tracking after two inconsistent recipes.", "GitHub"],
            ["Two inventory tools already track lots, but neither links them to classroom recipe revisions.", "Reddit"],
            ["The proposed spreadsheet import is familiar.", "Hacker News"]
        ]
    }
}
```
```

Tuned:
```text
{"score": 4.0, "confidence": 0.7, "evidence_ids": ["card_a009#c2"], "reason": "no supporting evidence for risk."}
```

## Human relabeling and limitations

Fill eval/finetune_handcheck.csv human_score/human_reason and checked=true. Use explicit null for abstention. Re-run eval.py with --labels; cached generations are rescored without GPU use. Unchecked rows retain drafts and the report records the count of reviewed labels.

Evidence and source URLs are synthetic fixtures, not verified facts. Official Section 5.1 level-5 anchors were supplied by the user and are implemented in the versioned rubrics. Shared signal families make this a rubric-imitation test, not a real-world validity claim. Model-selection feedback on the small test set introduces selection bias. Production M11 still owns final verdicts.
