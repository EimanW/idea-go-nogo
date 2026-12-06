# Report data

Every number the final report needs, with the file or command it came from. Anything not recorded in the repository or measured in this session is marked **MISSING**. Snapshot taken 6 December 2026 on `origin/dev` at `6c6d26b`, after pull requests #20 to #23, #26 and #27 merged. Where a figure was read from a running service, the section says so, because that figure changes as the system is used.

**Read these three notes first.**

1. **The deployed verdict configuration matches the tuned one.** Tuning selected floor 1.0 (`eval/results/captures/selected-config.yaml`). Pull request #26 set the same value in `services/verdict/config/verdict.yaml` and it is merged. The Kubernetes ConfigMap is generated from that file. Thresholds and weights already matched.
2. **All 30 evaluation labels are drafts.** No `final_verdict` is filled in `eval/labelled/labelling_sheet.csv`, so every accuracy figure is against draft labels.
3. **The M10 hosted-model comparison is MISSING.** No hosted API key was available, so there is no hosted row.

## 1. M11 verdict engine

Source: `services/verdict/config/verdict.yaml` (floor 1.0 since pull request #26), `services/verdict/tests/test_engine.py`, `services/verdict/tests/conftest.py`. Engine and weights versions: `m11@v1`, `w1`.

**Gate order.** Evidence, then feasibility, then risk, then duplicate. The evidence gate needs at least 3 sources on at least 2 platforms, otherwise the verdict is INSUFFICIENT_EVIDENCE.

**Score.** Weighted sum of the six dimension scores, each 0 to 5: `score = sum(weight x score) / 5`, expressed out of 100, with weights as percentages.

| Rule | Value |
| --- | --- |
| GO threshold `T_go` | 70 or more |
| NO-GO threshold `T_no` | below 50 |
| PIVOT | between the two |
| Dimension floor | 1.0 (tuned value, pull request #26); learning is excluded from the floor |
| Minimum confidence | 0.5 |
| Sensitivity | 14 reruns; any flip makes the verdict BORDERLINE, otherwise STABLE |
| Challenge | each accepted objection lowers the score by 0.5 and confidence by 0.1, capped at 1.0 total |

**Weights by goal** (percent, from `verdict.yaml`):

| Goal | demand_pain | competition | differentiation | feasibility | risk | learning |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| startup | 25 | 20 | 20 | 15 | 15 | 5 |
| portfolio | 15 | 15 | 15 | 25 | 10 | 20 |
| course_project | 10 | 10 | 15 | 35 | 10 | 20 |

**Worked example** (portfolio profile, 5 sources on 3 platforms, confidence 0.9; `test_worked_example_is_borderline_and_whatif_can_be_stable`):

| Dimension | Score | Weight | Contribution |
| --- | ---: | ---: | ---: |
| demand_pain | 3.5 | 15 | 52.5 |
| competition | 2.0 | 15 | 30.0 |
| differentiation | 3.0 | 15 | 45.0 |
| feasibility | 4.0 | 25 | 100.0 |
| risk | 3.5 | 10 | 35.0 |
| learning | 4.5 | 20 | 90.0 |
| **Sum / 5** | | | **70.5** |

Result: score 70.5, GO, BORDERLINE. Lowering the feasibility weight by 20% gives 69.87 and flips the verdict to PIVOT. What-if with competition raised from 2.0 to 3.0: score 73.5, GO, STABLE.

## 2. Verdict tuning, before and after

Source: `eval/labelled/tuning_results.md`, `eval/results/tuning.json`, `eval/results/baseline.json`. Rerun with `./scripts/rerun_tuning.sh`. 30 labelled cases (20 tuning split, 10 holdout), all draft labels, 14 cases with six dimension scores, 33 configurations compared.

| Stage | Accuracy | False GOs |
| --- | ---: | ---: |
| Previous live pipeline (earlier 130-card KB) | 30.0% | 0 |
| Full-corpus uncalibrated control | 30.0% | 0 |
| Before tuning, updated pipeline | 30.0% | 0 |
| After tuning (floor 1.0, thresholds and weights unchanged) | 43.3% | 0 |

Holdout accuracy after tuning: 70.0%, with 0 false GOs.

Confusion matrix before tuning (rows expected, columns predicted; GO, PIVOT, NO-GO, INSUFFICIENT_EVIDENCE):

| Expected | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
| --- | ---: | ---: | ---: | ---: |
| GO | 1 | 2 | 0 | 5 |
| PIVOT | 0 | 4 | 0 | 4 |
| NO-GO | 0 | 5 | 0 | 3 |
| INSUFFICIENT_EVIDENCE | 0 | 2 | 0 | 4 |

Confusion matrix after tuning:

| Expected | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
| --- | ---: | ---: | ---: | ---: |
| GO | 1 | 1 | 1 | 5 |
| PIVOT | 0 | 4 | 0 | 4 |
| NO-GO | 0 | 1 | 4 | 3 |
| INSUFFICIENT_EVIDENCE | 0 | 1 | 1 | 4 |

Earlier diagnosis (`eval/labelled/diagnosis.md`, before retrieval and calibration changes): M10 returned feasibility 1.0 for all 30 cases, 3 cases failed platform diversity, 10 more had an abstaining dimension, and the 17 scored verdicts ranged from 27 to 64 with median 50.

Open items: final human labels are **MISSING**. Five of eight expected-GO ideas still return INSUFFICIENT_EVIDENCE because of the strict evidence gate. Pull request #21 (merged) tightened feasibility analogue matching. The saved captures do not change under it, and an offline recheck gave the same result (43.3%, 0 false GOs, holdout 70%). A fresh live capture under the new rule has not been run.

## 3. M10 fine-tuned scorer

Source: `jobs/finetune/results/eval.md` and the per-run JSON files next to it. Model: Llama 3.2 1B Instruct 4-bit, MLX QLoRA, GGUF F16 for CPU. Data: 360 rows from 60 ideas, split 43 train, 5 validation, 12 test ideas (72 test rows) plus a 60-row out-of-distribution (OOD) set across ten unseen domains. Labels are synthetic and `hand_checked=false` in this file; the human review of the 72 test labels is a separate pull request (#17).

| Set | Run | Penalized MAE | Valid-only MAE (n) | Within 1 | Valid JSON | Schema valid | Real cited ids | Latency s/score | Verdict agreement |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| In-distribution | base 1B | 5.000 | n/a (0) | 0.0% | 30.6% | 0.0% | n/a | 2.119 | 0.0% |
| OOD | base 1B | 5.000 | n/a (0) | 0.0% | 26.7% | 0.0% | n/a | 2.345 | 0.0% |
| In-distribution | tuned v1 (selected) | 0.200 | 0.130 (69) | 95.7% | 100.0% | 98.6% | 98.8% | 0.859 | 80.0% |
| OOD | tuned v1 (selected) | 1.443 | 1.443 (53) | 49.1% | 100.0% | 100.0% | 100.0% | 0.766 | 50.0% |
| In-distribution | tuned v2 | 1.807 | 1.807 (70) | 44.3% | 100.0% | 100.0% | 100.0% | 0.857 | 50.0% |
| OOD | tuned v2 | 2.274 | 2.274 (53) | 20.8% | 100.0% | 100.0% | 100.0% | 0.708 | 25.0% |
| Both | hosted model | **MISSING** (no API key) | | | | | | | |

Other facts from the same file: v1 checkpoint 200 had validation loss 0.011 and the first loss at or below 0.005 was at iteration 250. Abstention accuracy of the selected adapter is 0.0%. USD per score is 0 for all local runs. Source of the base-versus-tuned figures is `base_1b*.json` and `tuned_1b*.json`.

Serving measurements (`eval/results/scorer-runtime.json`, `jobs/finetune/results/container_resources.json`):

| Measurement | Value |
| --- | --- |
| CPU container (8 GGUF threads, 2 requests in flight, 12 samples) p50 / p95 | 51.209 s / 102.512 s |
| Reserved CPU timeout | 308 s, with one retry |
| Native MLX (2 in flight, 6 samples) p50 / p95 | 4.158 s / 4.516 s |
| Container peak memory / peak CPU (4 samples) | 2,587.6 MiB / 7.93 cores |

### Phase 5 deployed scorer

Both public evidence-backed requests returned HTTP 200 and passed the existing scorer validator on the approved GGUF.

| Request | Rubric | Score | Confidence | Model inference | API wall time | Verified source |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Local Markdown notes | Competition | 4.5 | 0.0 | 163.901 s | 164.097 s | [Octarine](https://news.ycombinator.com/item?id=42279694), `card_1b58567766c1b8257b6836ae#c1918174795569835723` |
| Workout rotation calendar | Demand pain | 5.0 | 0.7 | 44.127 s | 44.160 s | [Repetitive activities calendar](https://softwarerecs.stackexchange.com/questions/50573), `card_ffd9067ae0588d3dbd95c3ff#c16404253586813031673` |

Both returned reasons quote their cited source. The first model-produced confidence was 0.0. The 26 native grammar checks covered attribution, invalid references, and abstention. Trivy passed with zero HIGH, CRITICAL, or detected secret findings on the deployed image `sha256:50c38496d24278cebb4a43ae4fd53c220763b79212a8bfa922805937344131ed`. The mounted, read-only GGUF matched `f4653a2497ecd5ed6e7ad32c576d0fcf45cad2e565f12e3d59874a4067d3d160`. Requests, raw output, parsed results, source mappings and the scan are in the local Phase 5 evidence bundle under `p5-m10-targeted/attempt-4/`.

### Phase 5 real workflows

**Validate** completed through real Ingress in 302.219 seconds. Run `0213100e-641b-49f4-9f6f-04acca124e7e` retained 32 trace records, 36 evidence items, and six successful scorer calls. All six final dimensions were numeric and cited, with confidence 0.0. The verdict was `INSUFFICIENT_EVIDENCE` and the reported gate was “Confidence too low.” The result cited [fine-grained daily planning](https://softwarerecs.stackexchange.com/questions/39145) and [the feasibility calibration source](https://softwarerecs.stackexchange.com/questions/14202).

**Discover** reported `completed` in 1543.500 seconds for run `c10309a9-b5f6-447f-a87d-c922257535d2`. The retained trace has 139 records, 30 successful scorer calls and 29 numeric model responses. The gateway returned 5 ideas.

| Ranked idea | Verdict | Cited gap IDs | Cited score IDs | Gates |
| --- | --- | --- | --- | --- |
| Students Checklist | `PIVOT` | `card_0cf014cac7f755e2809d65e0#c5450656238606115505`, `card_a14bd6a9c994a4b479515606#c14322900466207370633`, `card_c82a168ba0ab7cb0bde7d2ba#c8227904707198032305` | [`card_039c6a7b8b31c85105f75142#c0`](https://github.com/Cyb3rC3lt/OSCP-Exercise-Checklist), [`card_657702b8eeac8b3af96f3b3d#c0`](https://github.com/basilysf1709/firstyear-checklist), [`card_a3b843bf3810a1601527c27e#c6388801688217313211`](https://softwarerecs.stackexchange.com/questions/10063) | None |
| Markdown Directory | `INSUFFICIENT_EVIDENCE` | `card_f0309de0b699795fd37b01c8#c4637762285381617334`, `card_4369601ae0f0da249972cc04#c12536160839370335638`, `card_cc3cd6b5f7ede8defacdae04#c17231002199002035572`, `card_677a79543ed020c9d670e1b9#c9432750863637507804`, `card_75b35aae50d3ebea73ddaf88#c6801945203327622493` | [`card_01b7b64ab6bd07b63cc276c1#c0`](https://github.com/bingryan/obsidian-markdown-export-plugin), [`card_56a4e5252f0a64be3873aeb0#c0`](https://news.ycombinator.com/item?id=50690451), [`card_6bf37d2b652a12959e57e4d1#c0`](https://github.com/mil/markdown-tree), [`card_b5d8261b0519748c4911b266#c0`](https://softwarerecs.stackexchange.com/questions/18832), [`card_f0309de0b699795fd37b01c8#c4637762285381617334`](https://softwarerecs.stackexchange.com/questions/95026) | Confidence too low |
| Offline Offline Notebook | `INSUFFICIENT_EVIDENCE` | `card_eea1a8695e49cf0e190e042d#c571795719638791544`, `card_9419115d5967dc11568704b8#c2991375192294144694`, `card_63ba504f882c34bb48d2dc25#c6625360119600373194`, `card_c6177d9c9f41c7590dd3f30e#c17714113389142853328`, `card_5febba645934cd5119b78167#c12048926547599340992` | [`card_3a8bfe63488ea5bafbda5c15#c0`](https://github.com/incubated-geek-cc/offline-mapping-server), [`card_eea1a8695e49cf0e190e042d#c571795719638791544`](https://softwarerecs.stackexchange.com/questions/2981) | Confidence too low |
| Markdown Checklist | `INSUFFICIENT_EVIDENCE` | `card_4369601ae0f0da249972cc04#c12536160839370335638`, `card_f0309de0b699795fd37b01c8#c4637762285381617334`, `card_cc3cd6b5f7ede8defacdae04#c17231002199002035572`, `card_677a79543ed020c9d670e1b9#c9432750863637507804`, `card_75b35aae50d3ebea73ddaf88#c6801945203327622493` | [`card_4369601ae0f0da249972cc04#c12536160839370335638`](https://softwarerecs.stackexchange.com/questions/94925), [`card_75b35aae50d3ebea73ddaf88#c6801945203327622493`](https://softwarerecs.stackexchange.com/questions/32311), [`card_f0309de0b699795fd37b01c8#c4637762285381617334`](https://softwarerecs.stackexchange.com/questions/95026) | Confidence too low |
| Offline Checklist | `INSUFFICIENT_EVIDENCE` | `card_9419115d5967dc11568704b8#c2991375192294144694`, `card_eea1a8695e49cf0e190e042d#c571795719638791544`, `card_63ba504f882c34bb48d2dc25#c6625360119600373194`, `card_c6177d9c9f41c7590dd3f30e#c17714113389142853328`, `card_5febba645934cd5119b78167#c12048926547599340992` | [`card_79cda6a2a01fe252973aed41#c0`](https://news.ycombinator.com/item?id=33778229), [`card_c6177d9c9f41c7590dd3f30e#c17714113389142853328`](https://softwarerecs.stackexchange.com/questions/34931), [`card_eea1a8695e49cf0e190e042d#c571795719638791544`](https://softwarerecs.stackexchange.com/questions/2981) | Missing score for differentiation |

The local Phase 5 evidence bundle under `p5-publication/` retains each available request, terminal result, event stream, citation mapping, and full trace.

**30-case live evaluation.** At the observed Validate pace, a serial 30-case run would take about 9,067 seconds (151 minutes), before variability and setup. The configured Kubernetes job allows 6,300 seconds (105 minutes). The full cohort was left unrun for this candidate. Published cohort metrics above still refer to their recorded evaluation sources.

## 4. M6 retrieval and knowledge base

Source: `eval/retrieval/results.md`, `docs/knowledge-base.md`, `eval/results/full-kb-coverage.json`.

**Retrieval benchmark** (human-reviewed, 20 queries; frozen gate: Recall@5 at least 0.60 and MRR at least 0.50; both hybrid gates passed):

| Corpus | Mode | Recall@5 | MRR |
| --- | --- | ---: | ---: |
| Licensed (130 cards, 31 judgments) | Lexical | 0.7958 | 0.7267 |
| Licensed | Vector | 0.9500 | 0.8875 |
| Licensed | Hybrid with reranking | 0.9500 | 0.8917 |
| Full (2,401 cards, 57 judgments) | Lexical | 0.4533 | 0.6017 |
| Full | Vector | 0.6450 | 0.9000 |
| Full | Hybrid with reranking | 0.6425 | 0.8292 |

Full-corpus vector scored higher than hybrid on MRR (0.9000 against 0.8292); `results.md` discusses this. The per-query table is in the same file. ADR 004 also records an earlier provisional comparison (MRR 0.733 to 0.800 for hybrid against vector only).

**Card counts.**

| Corpus | Cards | Chunks | Source |
| --- | ---: | ---: | --- |
| Original full snapshot (retained exports; the corpus in the Phase 4 test cluster) | 2,401 | 3,196 active (3,185 cached embeddings), 2,471 linked source rows | `docs/phase4-platform.md`, `docs/knowledge-base.md`; the original inputs are no longer available locally |
| Licensed CI subset | 130 | 130 | `eval/retrieval/`, `eval/results/integration-smoke.json` |
| Regenerated full corpus (used for the 30-case rerun) | 2,540 | 3,272 | `eval/results/full-kb-coverage.json` |

Regenerated corpus by platform: GitHub 707 cards (708 records), Hacker News 851 (899 records), Stack Exchange 997 (997 records); 2,180 niche tags; snapshot SHA-256 `cfb2d4b88dad741671ab3ae083302106dab62602c4a96b1bc7807e09384026da`. The original 2,401-card breakdown is in `docs/knowledge-base.md`: Hacker News 902 records and 847 cards, GitHub 599 and 598, Stack Exchange 970 and 970. Licensed subset: 141 niche tags. The Phase 4 test cluster uses the original 2,401-card corpus. The 2,540-card corpus above is a separate ingestion run and is not deployed there (`docs/phase4-platform.md`).

## 5. AgenticOps

Source for the live figures: the orchestrator's `/metrics` endpoint on the running local stack, read on 6 December 2026. It summarizes the latest 250 trace files on that machine's trace volume, so it reflects local development runs, not a controlled benchmark. Source for smoke figures: `eval/results/integration-smoke.json`.

| Metric | Value | Source |
| --- | ---: | --- |
| Completed runs | 67 | `/metrics` |
| Verdicts produced | 75 | `/metrics` |
| Approvals requested / granted | 70 / 70 | `/metrics` |
| Blocked injections | 8 | `/metrics` |
| Cost per verdict (USD) | 0.0 (all models local, zero billed) | `/metrics` |
| Cache hit rate | 0.0 as exposed | `/metrics`; **MISSING**: no run was designed to exercise the cache, so this is not evidence about cache behavior |
| Validate smoke run | 32 trace records, 11 responses replayed offline, same verdict (PIVOT) | smoke JSON |
| Discover smoke run | 123 trace records, 4 cited ideas | smoke JSON |
| Discover topic check (full corpus) | 143 trace records, 3 non-abstaining ideas, critic supported 1 of 25 claims | `docs/progress/m3.md` and PR #18 |
| Accepted challenge | dimension score 3.0 to 2.5 | smoke JSON |
| Drift report | distribution shift 0.3167 between two verdict windows | smoke JSON |
| Operations endpoints | dashboard, metrics, drift all returned 200 | smoke JSON |
| End-to-end wall-clock per Validate run | **MISSING** (not recorded as a single figure) | |

Mean seconds per call and call counts by agent, and fallback counts (an abstention or recovered failure on that agent), from `/metrics`:

| Agent | Mean s per call | Calls | Fallbacks |
| --- | ---: | ---: | ---: |
| scout | 9.913 | 77 | 0 |
| competition | 6.494 | 175 | 29 |
| feasibility | 5.699 | 168 | 12 |
| risk | 5.434 | 107 | 28 |
| demand | 4.605 | 86 | 8 |
| gap_analysis | 0.158 | 15 | 0 |
| retrieval | 0.110 | 79 | 0 |
| drift | 0.073 | 47 | 0 |
| trend | 0.058 | 138 | 0 |
| critic | 0.050 | 1 | 0 |
| verdict | 0.021 | 80 | 0 |
| analyst | 0.019 | 11 | 1 |

Behavior checks (`eval/results/behavior.json`, run in CI): tools used, evidence cited, budget kept, injection resisted, timeout retried, empty source handled. All pass.

## 6. Platform

**Images** (local `docker images` size column on 6 December 2026; registry sizes are **MISSING**):

| Image | Size |
| --- | ---: |
| idea-ui | 30.2 MB |
| idea-scouts | 125 MB |
| idea-verdict | 126 MB |
| idea-tools | 128 MB |
| idea-orchestrator | 131 MB |
| idea-gateway | 201 MB |
| idea-postgres-vector | 412 MB |
| idea-kb | 503 MB |
| M10 scorer, before hardening | 389 MB |
| M10 scorer, after hardening (pull request #20, merged) | 375 MB |

**Kubernetes objects** declared under `k8s/` and `platform/*/` (counted by parsing every manifest; 62 documents, including the Phase 4 overlay added by pull request #27):

| Kind | Count |
| --- | ---: |
| NetworkPolicy | 18 |
| Service | 10 |
| Deployment | 9 |
| ConfigMap | 3 |
| Job | 3 |
| PersistentVolumeClaim | 3 |
| Kustomization | 4 |
| Secret (examples only) | 2 |
| CronJob | 2 |
| Ingress, HorizontalPodAutoscaler, Namespace, StatefulSet, kind Cluster, ServiceAccount, Role, RoleBinding | 1 each |

The Phase 4 overlay deploys the same objects into the namespace `idea-validator-final`, adds a 4 GiB `scorer-model` volume claim and Jenkins RBAC, raises the KB memory request to 192Mi, and deletes the KB bootstrap Job.

**Requests and limits** (from the manifests):

| Workload | CPU request / limit | Memory request / limit |
| --- | ---: | ---: |
| gateway | 100m / 500m | 128Mi / 384Mi |
| verdict | 50m / 300m | 64Mi / 192Mi |
| ui | 25m / 150m | 32Mi / 96Mi |
| postgres (StatefulSet) | 100m / 500m | 128Mi / 384Mi |
| redis | 25m / 200m | 32Mi / 128Mi |
| orchestrator | 100m / 1 | 128Mi / 512Mi |
| scorer | 4000m / 8 | 3072Mi / 3584Mi |
| tools | 50m / 500m | 96Mi / 192Mi |
| scouts | 50m / 500m | 96Mi / 192Mi |
| kb | 100m / 1 | 150Mi / 300Mi (192Mi request in the Phase 4 overlay) |
| kb ingestion (Job and CronJob) | 100m / 2 | 192Mi / 450Mi |
| scout collection (CronJob) | 25m / 300m | 64Mi / 160Mi |
| gateway migration Job | 50m / 300m | 64Mi / 192Mi |
| eval Job | 100m / 500m | 128Mi / 384Mi |

**How these were measured.** The scorer was measured with Docker stats over four samples during two real scoring requests: a 2,587.6 MiB peak and 7.93 cores. Its request is 3,072 MiB and its limit 3,584 MiB, which the scorer README describes as 15% and 35% above the peak. The CPU request is half the observed peak rounded up and the limit is the full peak rounded up. The other workloads were sampled in the Phase 4 test cluster during local smoke, KB reads and bounded collection (`docs/phase4-platform.md`, run `delivery-03`, scorer excluded):

| Workload | Observed CPU / memory | Request CPU / memory | Limit CPU / memory |
| --- | --- | --- | --- |
| Gateway | 6m / 78 MiB | 100m / 128 MiB | 500m / 384 MiB |
| KB | 6m / 177 MiB | 100m / 192 MiB | 1 CPU / 300 MiB |
| Orchestrator | 5m / 47 MiB | 100m / 128 MiB | 1 CPU / 512 MiB |
| PostgreSQL | 47m / 77 MiB | 100m / 128 MiB | 500m / 384 MiB |
| Redis | 14m / 7 MiB | 25m / 32 MiB | 200m / 128 MiB |
| Scouts | 6m / 43 MiB | 50m / 96 MiB | 500m / 192 MiB |
| Tools | 9m / 53 MiB | 50m / 96 MiB | 500m / 192 MiB |
| UI | 1m / 10 MiB | 25m / 32 MiB | 150m / 96 MiB |
| Verdict | 5m / 39 MiB | 50m / 64 MiB | 300m / 192 MiB |

The KB sat closest to its memory request, with 15 MiB of headroom. The single kind node measured 1,171m CPU and 3,393 MiB. The gateway HPA read 9% CPU against its 65% target with one replica, and may scale to three. The PostgreSQL, acquisition and trace claims were Bound, and the scorer-model claim was Pending because the scorer was excluded. These samples are light smoke load. Scorer usage inside the cluster, and any real-mode contention or autoscaling behaviour, are **MISSING**: the Phase 4 document says they need measurement once the model is installed.

**Phase 4 delivery evidence** (`docs/phase4-platform.md`; these are the recorded results of the Phase 4 candidate run, not re-run here):

| Item | Result |
| --- | --- |
| Images delivered by Jenkins build #2 | 8, each scanned |
| Rollback canary (build #3) | recovered the verdict canary to its prior digest |
| Network policy probes | all 16 application probes matched their policy; the ingestion Job probe also denied external TCP/443 |
| Bounded collection Job | 12 records, 4 per source; a checkpoint repeat kept the same 12 |
| Live evaluation preflight | exit 1 (scorer excluded); behavior Job (build #4) ran |
| Nightly timer | configured at 02:00 Asia/Karachi; an observed timer-triggered run is **MISSING** |

## 7. Tests per CI job

Counts from running each job's test command locally on the `origin/dev` tip (`6c6d26b`, with this branch's own files added), 6 December 2026. CI logs were not re-read. Pytest skips are noted.

| CI job | Command scope | Tests |
| --- | --- | ---: |
| verdict-tests | `services/verdict` | 20 |
| gateway-tests | `services/gateway` | 31 |
| ui-tests | `services/ui` (Vitest, 3 files) | 20 |
| orchestration-tests | orchestrator 4, agentops 3, analyst 2, critic 7, ideation 1, validators 7, evaluation 4 | 28 |
| acquisition-tests | `services/tools`, `services/scouts` | 40 |
| kb-tests | `services/kb`, `eval/retrieval` | 5 passed, 2 skipped (need PostgreSQL) |
| Scorer (not a separate CI job) | `services/scorer` | 9 |
| M10 fine-tuning (not a separate CI job) | `jobs/finetune/tests` | 12 |

The retrieval-quality CI job runs the benchmark gate rather than unit tests. The image and manifest jobs (`platform-image-*`, `acquisition-images`, `kb-images`, `kb-manifests`, `platform-manifests`, `platform-pr-target`) run builds and checks, not test suites. Since pull request #27 the `platform-manifests` job also renders the Phase 4 overlay and validates it with kubeconform. Coverage percentages for verdict-tests are produced by CI (`--cov`) and are **MISSING** here.

## 8. Other figures the report may want

| Item | Value | Source |
| --- | --- | --- |
| Commits and lines per member | see the contribution table (pull request #24, open) | `docs/contribution-table.md` |
| Scorer image scan | 57 HIGH before, 48 after, 0 CRITICAL; raw reports under `services/scorer/security/` | pull request #20 (merged), `services/scorer/README.md` |
| Model weights release | `m10-v1`, SHA-256 `f4653a2497ecd5ed6e7ad32c576d0fcf45cad2e565f12e3d59874a4067d3d160` | `SHA256SUMS.txt` on the release |
| Critic support rate | 0 of 6 (Validate smoke), 0 of 17 (Discover smoke), 1 of 25 (topic check) | smoke JSON, `docs/progress/m3.md` |
| Known limits | draft labels, strict evidence gate, strict critic, synthetic M10 training data (OOD MAE 1.44 against 0.20) | `docs/progress/m3.md` |
