# M10 progress

Status: in progress. No model results yet.

- [x] 1. Setup and GPU verification
- [x] 2. Deterministic stratified dataset
- [ ] 3. Baseline evaluation
- [ ] 4. LoRA training and loss artifacts
- [ ] 5. Tuned evaluation (one improvement round if needed)
- [ ] 6. Optional larger model decision
- [ ] 7. Report, README, ADR, usage log
- [ ] 8. Inference wrapper
- [ ] 9. Tests and lint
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
- [ ] CPU rubric-model service, Dockerfile, README, normalization tests
- [ ] Build/run container; health and two score demos
- [ ] Compose ml profile and GGUF ignore rule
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
