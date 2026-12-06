# ALL DONE — M10 evidence scorer

Selected **Llama 3.2 1B QLoRA v1 checkpoint 200** (validation loss 0.011 before the first near-zero reading). Total completed training time was **73 min 52 s** across v1 and v2.

| Held-out set | Penalized MAE base → tuned | Valid-only MAE base → tuned | JSON validity base → tuned | Verdict agreement base → tuned |
|---|---:|---:|---:|---:|
| In-distribution (72 rows) | 5.000 → 0.200 | n/a (0) → 0.130 (69) | 30.6% → 100% | 0% → 80% |
| OOD (60 rows) | 5.000 → 1.443 | n/a (0) → 1.443 (53) | 26.7% → 100% | 0% → 50% |

V2 OOD MAE was 2.274. V1 missed all seven OOD abstentions and one CPU demo response used an irrelevant citation. These are synthetic draft label results. See [evaluation](results/eval.md) and [container demo](results/container_demo.md).

Branch `feat/m10-finetune` rebased onto `origin/dev` and pushed. [PR #12 against dev](https://github.com/idea-go-nogo-team/idea-go-nogo/pull/12) is open.

Hosted comparison is **pending: no key**. With `GEMINI_API_KEY` already exported, run this from the worktree root to fill the hosted row using Google's published standard paid rates for Gemini 3.5 Flash-Lite.

```sh
M10_HOSTED_INPUT_USD_PER_MILLION=0.30 M10_HOSTED_OUTPUT_USD_PER_MILLION=2.50 .venv/bin/python jobs/finetune/scripts/eval.py --hosted --run-name hosted && .venv/bin/python jobs/finetune/scripts/report.py
```

Use `M10_HOSTED_MODEL` and its corresponding rates to switch models. [Google pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)

The GGUF checksum is recorded in `results/export.json`. The container demo, resource measurements, and Kubernetes manifest are committed.

## Definition of Done (official Section 6 override)
- [x] Python 3.12 / MLX GPU setup; Llama 1B download
- [x] 360 evidence-backed single-dimension examples; all six dimensions and 0–5 half-steps; abstentions
- [x] Versioned official-anchor rubrics and rubric-drafted labels; hosted drafting skipped (no key)
- [x] Idea-disjoint 80/20 split, validation 10% of training ideas; >=60 test rows and handcheck CSV
- [x] Base 1B evaluation, QLoRA training, loss CSV/PNG, tuned evaluation, optional improvement
- [x] Hosted comparison or explicit pending-no-key row; evidence, latency, cost and verdict metrics
- [x] GGUF export or documented CPU fallback; best adapter and PIPELINE_DONE
- [x] Model-free tests and Ruff clean
- [x] services/scorer API, schema validation, retry, logged hosted/abstain fallback, ready only when loaded
- [x] Actual container health/score demos and docker stats; measured k8s/scorer.yaml resources
- [x] README, ADR, AI log, failure example, release-asset weight delivery instructions
- [x] Push branch and open PR without merging

## Decisions / missing source
- Official Section 5.1 level-5 anchors were subsequently supplied by the user and are now implemented; levels 0–4 scale down from them.
- All evidence is synthetic, clearly identified as such; URLs are plausible source landing pages and are not evidence of verified claims.
- User explicitly authorized jobs/finetune, rubrics, eval, services/scorer and k8s edits.
- 60 ideas × 6 dimensions = 360 examples; 48 training-pool ideas / 12 test ideas; 5 of 48 reserved for validation, leaving 43 actual training ideas.
- All labels remain hand_checked=false until a human reviews the CSV; machine drafting is not human validation.

## Earlier execution history (superseded specification)
# M10 progress

Status: in progress. No model results yet.

- [x] 1. Setup and GPU verification
- [x] 2. Deterministic stratified dataset
- [ ] 3. Baseline evaluation
- [ ] 4. LoRA training and loss artifacts
- [ ] 5. Tuned evaluation (one improvement round if needed)
- [ ] 6. Optional larger model decision
- [ ] 7. Report, README, ADR, usage log
- [x] 8. Inference wrapper
- [x] 9. Tests and lint
- [ ] 10. Push and PR

## Decisions
- Work alone; Python 3.12 and MLX only. Offline synthetic benchmark; not production evidence-backed M11 scores.
- Explicit push/PR instructions are treated as exceptions to the network restriction, alongside pip and Hugging Face downloads.
- Shared Dimension enum will be imported; benchmark output is a narrower experimental contract, not a redefinition of production DimensionScore.

## Commands and session log
- Read task attachment, .github/copilot-instructions.md, shared/schemas/schemas/models.py; no prior PROGRESS.md exists.
- `git status --short --branch`: clean feat/m10-finetune.
- `find .. -name AGENTS.md -print`; `uname -m`; `mkdir -p services/finetune/{logs,data,results,scripts,src,tests}`
- `python3.12 -m venv .venv`
- `.venv/bin/pip install -r services/finetune/requirements.txt` (background setup log)

## Updated specification (2026-12-06)
- Primary is now Llama-3.2-1B-Instruct-4bit QLoRA; no 0.5B training/evaluation was run. Optional 3B only after required work.
- [ ] Export fused dequantized model / GGUF (HF CPU fallback if export fails)
- [x] CPU rubric-model service, Dockerfile, README, normalization tests
- [ ] Build/run container; health and two score demos
- [x] Compose ml profile and GGUF ignore rule
- New services/rubric-model and docker-compose edits explicitly authorized.
- Initial nohup pip process exited with its shell before starting; relaunched with shell wait so tool session keeps it alive.
- User authorized fallback to Qwen2.5-1.5B if Llama download is gated; Docker is installed and daemon responds (29.8.0), so no launch fallback needed.
- `nohup .venv/bin/pip install -r services/finetune/requirements.txt > services/finetune/logs/setup.log 2>&1 & wait` (tool session 97892).
- `nohup docker build -f services/rubric-model/Dockerfile -t m10-rubric:local . > services/finetune/logs/docker_build.log 2>&1 & wait`.
- New CPU container build is explicitly authorized network activity under the revised request.
- Wrote benchmark core, generator, evaluator, training config/runner, loss plotting, inference wrapper and model-free tests while installation runs.
- `.venv/bin/python -m compileall -q services/finetune services/rubric-model`: passed.
- Docker context now has Dockerfile.dockerignore allowlisting only source/requirements/shared schemas; no weights or secrets enter future build contexts.
- Added FastAPI to local requirements for model-free endpoint tests; install after initial pip operation completes.

## Pipeline priority override
- Self-contained pipeline now sequences download, base eval, training, loss plot, tuned eval, optional single 1000-iteration/5e-5 improvement, best-adapter selection, export, and PIPELINE_DONE.
- Inspected downloaded mlx-lm 0.32.2 wheel: prompt masking is supported; native fusion flag is `--dequantize` (not requested spelling `--de-quantize`). Export runner uses the installed spelling. Native GGUF supports Llama.
- Setup still downloading MLX Metal runtime; pipeline launch follows GPU verification and quick dataset tests.

- Setup completed: Python 3.12; MLX reports `Device(gpu, 0)`.
- `.venv/bin/python services/finetune/scripts/make_dataset.py`: 120/15/25 examples.
- `.venv/bin/python -m pytest services/finetune/tests -q`: 10 passed (0.07s).
- `.venv/bin/python -m mlx_lm.lora --help > services/finetune/logs/lora_help.log`.
- Current step: launch self-contained GPU pipeline immediately.

- Pipeline launched at 2026-12-06 02:55:58 PKT with PID 40977: `nohup bash services/finetune/scripts/pipeline.sh > services/finetune/logs/pipeline.log 2>&1 &`

- Detached relaunch 2026-12-06T02:56:12.548521+05:00, PID 41299: Python Popen of `nohup bash services/finetune/scripts/pipeline.sh` with start_new_session=True. Plain shell nohup was terminated by command-session cleanup; a new OS session isolates the pipeline.

- `.venv/bin/ruff check services/finetune services/rubric-model --fix --unsafe-fixes`, followed by manual subprocess-check and conditional fixes; formatter applied. Reviewed changes: dict literals and unused lint suppressions only, no rubric changes.
- `.venv/bin/ruff check services/finetune services/rubric-model`: all checks passed.
- `.venv/bin/python -m pytest services/finetune services/rubric-model/tests -q`: 22 passed in 0.17s. First combined test invocation preceded FastAPI installation and failed collection; installed FastAPI and reran successfully.
- `.venv/bin/mypy --ignore-missing-imports --follow-imports skip services/finetune/src/core.py services/finetune/src/scorer.py`: success after adding typed benchmark results/cache.
- Pinned direct requirements to installed versions using importlib.metadata.version.
- Verified detached pipeline PID 41299 has parent PID 1; model download in progress.

- 2026-12-06T02:59:03.014307+05:00: Xet weight download wrote zero bytes for nearly three minutes; restarted download using HF_HUB_DISABLE_XET=1 (ordinary Hugging Face HTTP). New detached pipeline PID 43534; existing cache preserved.
- HTTP download fix confirmed: 50 MB model data written shortly after relaunch; no gated-access fallback needed so far.
- Added actual HTTP container-demo recorder; explicit llama-3 chat format avoids legacy GGUF exports falling back to llama-2 formatting. Model-free tests remain 22/22 passing.
- Added `results/environment.txt` and pipeline reproduction instructions. HTTP weight download reached 300 MB at 03:00 local.
- Hardened serving normalizer against null/non-string completion content; 22 tests and Ruff still pass.

## Section 6 implementation commands
- Stopped pipeline process group 43534 during old base eval (5/25 complete); no training ran. Stopped obsolete rubric-model image build.
- Moved training/data/scripts to jobs/finetune; service files to services/scorer. Archived old partial baseline under results/superseded-six-dimension.
- Checked only presence of API keys: OPENAI_API_KEY=false, ANTHROPIC_API_KEY=false. No secrets printed.
- `.venv/bin/python jobs/finetune/scripts/make_dataset.py`: 258 train, 30 valid, 72 test rows; all 360 hand_checked=false.
- `.venv/bin/python -m pytest jobs/finetune/tests -q`: 8 passed in 0.07s, including idea disjointness, all 11 score levels in each dimension, evidence validation and abstention.
- `bash -n jobs/finetune/scripts/pipeline.sh`: passed.
- `.venv/bin/ruff check jobs/finetune --fix --unsafe-fixes --output-format concise`: passed after mechanical fixes.
- QLoRA config: rank 8, scale 20, dropout 0, lr 1e-4, 600 iterations, batch 4, 16 layers, prompt masking. Nominal epochs = 600×4/258 = 9.30; improvement 1000 iterations at 5e-5 if needed.

- Corrected pipeline launched 2026-12-06T03:08:20.685507+05:00, detached PID 50568; command `nohup bash jobs/finetune/scripts/pipeline.sh > jobs/finetune/logs/pipeline.log 2>&1 &` (new OS session via Popen).

- Corrected baseline completed at 03:11 local: 72 rows, JSON syntax valid 19.44%, full schema valid 0%, penalized MAE 5.0, within-1 0%, verdict agreement 0%, mean latency 2.192 s. No base outputs satisfy the full evidence-backed contract; report must not portray future improvement as pure scoring-reasoning gain.
- Training started automatically at 03:11 local with jobs/finetune/config/lora.yaml.
- `.venv/bin/python -m pytest jobs/finetune services/scorer/tests -q`: 17 passed (0.24s).
- `.venv/bin/ruff check jobs/finetune services/scorer`: passed.
- Updated service to official single-dimension API; readiness means model loaded; invalid outputs retry then hosted/abstain with logs.

## Official Section 5.1 anchors received
- User supplied all six official level-5 anchors. Removed the provisional designation; levels 0–4 scale down sensibly from those anchors.
- Stopped early training before the first checkpoint to avoid training on superseded targets. Archived prior baseline/loss data in results/before-official-anchors and prior training log in logs/before-official-train_1b.log.
- Regenerated all 360 rows and the still-unchecked 72-row CSV. Top-anchor claims now appear in three independent synthetic source cards, and labels cite all supporting cards.
- Added schema-valid-only numeric MAE (n/a when no eligible outputs), beside penalized MAE.
- `.venv/bin/python jobs/finetune/scripts/make_dataset.py --force`; `.venv/bin/python -m pytest jobs/finetune services/scorer/tests -q`: 17 passed.

- Official-anchor pipeline launched 2026-12-06T03:14:22.640755+05:00, detached PID 55209. Same nohup command with start_new_session=True; dataset/model downloads reuse validated cache.
- Removed provisional wording from active README, ADR and report generator after official anchors arrived. Historical log entries describe the superseded state only.
- Added valid-only MAE denominator and explicit n/a handling; added model-free tests for valid-only math and human CSV overrides. 19 tests pass; Ruff clean.
- Follow-up: the final Ruff invocation found one local-import spacing issue in the new human-label test; `ruff check jobs/finetune services/scorer --fix` corrected it and now passes.
- Official-anchor baseline completed with 72 outputs, 30.56% JSON validity, 0% schema validity, penalized MAE 5.0, and valid-only MAE n/a (0 scores).
- `git fetch origin` succeeded and fetched protected `origin/dev`. The upstream dev tip is already an ancestor. Rebase after pipeline artifact commits.
- Added Gemini REST support, incl. thought-token cost and separate cached model/provider configuration. Hosted result remains pending. No credentials used.
- Started detached `docker build -f services/scorer/Dockerfile -t m10-scorer:local .` (PID 93906; logs/scorer_build.log).
- Gemini REST mocked test verifies the authentication header is separate from the URL, conversation roles, thought exclusion from text, and thought inclusion in billed tokens. 20 model-free tests passed.
- Installed MLX GGUF converter labels the tokenizer as SentencePiece and omits BPE merges in its metadata. Llama 3.2 uses a BPE tokenizer. Downloading pinned llama.cpp converter source through pip so a compatible GGUF can be produced if native export fails or emits incompatible metadata.
- Started `caffeinate -i -w 55209` to keep this detached run active during idle periods.
- BPE-compatible export path now checks the GGUF header and can invoke the llama.cpp converter from the pinned source distribution. The isolated conversion environment is documented in the scorer README.
- `git rebase origin/dev` passed with no changes.
- Added an isolated local Ollama Safetensors import as a GGUF conversion fallback, using existing local Ollama 0.40.15 and a worktree-only cache.
- Added OOD benchmark of 60 per-dimension rows from 10 unseen domains. Natural synthetic quotes contain competing claims and unsupported dimensions. Draft scores and cited cards were authored against the same anchors.
- Old pipeline parent paused at PID 55209 while established training child 57536 finishes. Updated pipeline will wait for that child and use the completion receipt to skip duplicate training. First near-zero validation (≤0.005) occurred at iteration 250 (0.001). Best saved preceding checkpoint is iteration 200, validation loss 0.011.
- A 300-iteration v2 at 5e-5 uses independently paraphrased evidence and distractors on train/valid ideas only. At about 04:00 local there is time for one attempt before 06:00. Select on OOD penalized MAE with validity and abstention tie-breakers.

- OOD pipeline launched 2026-12-06T03:59:47.278278+05:00 as detached PID 2600; pipeline_ood.log; M10_WAIT_FOR_V1_PID=57536.
- CPU image `m10-scorer:local` built successfully. The import smoke test ran under the image's non-root user.
- OOD and v2 dataset generation completed. `.venv/bin/python -m pytest jobs/finetune/tests services/scorer/tests -q` passed 21 tests. Targeted test paths exclude the ignored converter's vendor tests.
- Launched detached demo waiter PID 4126. It runs `bash jobs/finetune/scripts/serve_demo.sh` after the OOD pipeline writes PIPELINE_DONE, checks actual model readiness, and records HTTP responses, docker stats and Kubernetes sizing. See logs/serve_demo.log.
- V1 completed all 600 iterations. The updated pipeline validated the receipt and reused the run. Retired paused parent PID 55209 after its child exited. The saved 200-step checkpoint is verified in results/v1_checkpoint.json, with training loss CSV/PNG retained.
- In-distribution checkpoint-200 result: penalized MAE 0.200, schema-valid-only MAE 0.1304 (69 numeric outputs), JSON validity 100%, schema validity 98.61%, verdict agreement 80%, abstention accuracy 0% (2 expected). The full v1 training run took 2685.8 seconds (44 min 46 s).
- Isolated llama.cpp converter dependencies installed and `convert_hf_to_gguf.py --help` passed. Initial pip download metadata error was fixed by restoring pip build isolation.
- Base OOD: 26.67% JSON validity, 0% schema validity, penalized MAE 5.0 and valid-only MAE n/a. `docker compose --profile ml config --services` includes scorer. The command used placeholder Postgres variables for interpolation validation only.
- V1 OOD checkpoint-200 result: penalized and valid-only MAE 1.4434 (53 numeric labels), 100% schema/JSON validity, 50% verdict agreement and 0/7 correct abstentions. The in-distribution-to-OOD degradation is documented with the learning example in results/eval.md.
- Ran hosted eval without credentials and recorded `pending: no key`. Committed the comparison before v2 finishes so the results survive interruptions.
- V2 started at about 04:06 local, 300 iterations at learning rate 5e-5. Initial validation loss 1.996. Final selection waits for v2 OOD.
- Normalized generated CSV line endings after `git diff --check origin/dev` flagged CRLF. Difference check is now clean.
- Smoke-running report.py caught a nested tuple in the new explanatory paragraphs. Flattened the strings and regenerated the actual report successfully.
- Trial export of v1 via `.venv/bin/python -u jobs/finetune/scripts/export_model.py` succeeded at 04:09. MLX fused/dequantized the adapter. The native output lacked BPE merges, so the pinned llama.cpp converter produced a 2.47 GB F16 GGUF. Image startup loaded it successfully and /ready returned 200.
- Documented 1 GiB split release assets and checksum verification because the F16 artifact exceeds GitHub's per-file limit. Release publication is outside this run.
- V1 GGUF /score smoke request returned HTTP 200, competition score 2.0 and input citation card_0035#c0 on the documented contract. Stopped only the pilot container afterward.
- Serving and optional label drafting now allow a configured hosted key without benchmark prices. Hosted eval still needs configured rates. Added pytest collection exclusion for ignored conversion/model directories. The broader `.venv/bin/python -m pytest jobs/finetune services/scorer/tests -q` passed 21 tests, and Ruff is clean. Rebuilding the image with the hosted-fallback adjustment.

- Resumed from first unchecked training/evaluation item. V2 active at iteration 190, so no duplicate training started. Added a GGUF SHA256 receipt and verified the v1 cached export. Fresh export stages use a temporary native file and regenerate fused weights if native export fails, so a new selection cannot accidentally reuse an old adapter.
- V2 training completed at 04:35:13 local, 300 iterations in 1745.9 seconds (29 min 06 s). Final validation loss 0.081, with a low of 0.079 at iteration 200. Total completed training time across v1 and v2: 4431.7 seconds (73 min 52 s).
- Verified v2's 288 train/validation row IDs match the original train/valid roster. No held-out idea IDs or full evidence quotes overlap with v2 training/validation. Both v2 evaluations are next.
- Skipped the optional 3B comparison. The 1B 600-iteration run alone took about 45 minutes, and this session prioritized the requested diversified 1B trial.

- V2 evaluation finished. Its penalized MAE was 1.807 in-distribution and 2.274 OOD. V1 checkpoint 200 won with 0.200 and 1.443 respectively. Both OOD runs missed all seven expected abstentions. The selected GGUF matched its checksum, and PIPELINE_DONE was written at 04:37:03 local.

- Final measured demo returned HTTP 200 on /health, /ready and two /score requests. The second score matched its draft but used an in-prompt evidence card that did not support it. The demo records the mismatch. Four docker stats samples peaked at 2587.6 MiB and 7.93 CPU cores. Kubernetes requests are 3072 MiB and 4000m CPU; limits are 3584 MiB and 8 cores. YAML parsed and resource values matched the measurements.
- Final local checks passed: `.venv/bin/ruff check jobs/finetune services/scorer`, `.venv/bin/python -m pytest jobs/finetune services/scorer/tests -q` (21 passed), and `git diff --check origin/dev`.

- Ran `git fetch origin`, `git rebase origin/dev` and `git push -u origin feat/m10-finetune`. The first push succeeded with the expected repository-moved warning. Then ran `git remote set-url origin https://github.com/idea-go-nogo-team/idea-go-nogo.git`, fetched, rebased, and retried the push successfully.
- Opened PR #12 via `gh pr create --repo idea-go-nogo-team/idea-go-nogo --base dev --head feat/m10-finetune --title "feat(m10): evidence-backed QLoRA scorer and CPU deployment" --body-file jobs/finetune/results/eval.md`. No merge was performed.
