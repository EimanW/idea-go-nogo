# M10 experimental fine-tuning

Offline rubric imitation with Llama 3.2 1B and MLX LoRA on Apple Silicon. See PROGRESS.md for resumable execution state. This benchmark does not supply verified evidence or replace M11 verdict logic.

## Dataset and rubric

160 deterministic offline examples (seed 4032) cover ten domains: campus tools, edtech, health/fitness, fintech/budgeting, dev tools, productivity, social/community, local business, sustainability, accessibility. Profiles vary skills, 4–20 hours/week, 4–16 weeks, 1–4 teammates, and startup/portfolio/course goals. Each example combines six explicit text signals and a short project description. All output scores are higher-is-better, including weak competition and low risk.

`label_rubric(idea, profile)` in `scripts/make_dataset.py` recognizes one phrase in each signal family. Low/middle/high signals map to:

| Dimension | Low / middle / high signal | Raw scores |
|---|---|---|
| demand_pain | no interviews / Reddit complaints / twelve pilot requests | 1.5 / 3 / 4.5 |
| competition | ten apps / three alternatives / no direct campus alternative | 1.5 / 3 / 4.5 |
| differentiation | generic copy / campus niche / unique offline accessibility | 1.5 / 3 / 4.5 |
| feasibility | hardware all-in-one / familiar three-feature web app / one public API feature | 1.5 / 2.75 / 4 |
| risk | payments plus health records / student contacts / anonymous public data | 1.5 / 3 / 4.5 |
| learning | repeated exercise / testing and deployment / guided new skill | 2 / 3 / 4 |

Feasibility adds 0.5 for Python skills and a capacity adjustment: -0.5 below 120 team-hours, +0.5 at 480 or more, otherwise zero. Team-hours = hours/week × weeks × team size. Learning adds 0.5 for a portfolio goal. Scores are rounded half-up to 0.5 and clamped to [1,5]. Reasons quote the triggering phrase and relevant profile adjustments. These are transparent synthetic assumptions, not real evidence.

The domain/quality-stratified split contains 120 training, 15 validation, and 25 test examples. Every split covers all ten domains, with rotating low/middle/high anchors. The manifest records input hashes, domain, and split; stats.md records score distributions. Files use mlx-lm chat JSONL format. No external API labels are used.

## Reproduce

Run from the repository root with Python 3.12 on Apple Silicon:

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r services/finetune/requirements.txt
.venv/bin/python -c 'import mlx.core as mx; print(mx.default_device())'
.venv/bin/python services/finetune/scripts/make_dataset.py
nohup .venv/bin/python -u services/finetune/scripts/eval.py --run-name base_1b > services/finetune/logs/base_1b.log 2>&1 &
# Poll the log until evaluation finishes before starting training.
nohup services/finetune/scripts/train.sh > services/finetune/logs/train_1b.log 2>&1 &
.venv/bin/python services/finetune/scripts/plot_loss.py --log services/finetune/logs/train_1b.log --name 1b
nohup .venv/bin/python -u services/finetune/scripts/eval.py --adapter services/finetune/adapters/llama1b --run-name tuned_1b > services/finetune/logs/tuned_1b.log 2>&1 &
.venv/bin/python services/finetune/scripts/report.py
.venv/bin/ruff check services/finetune services/rubric-model
.venv/bin/python -m pytest services/finetune services/rubric-model/tests
```

Training starts with 600 iterations, batch 4, learning rate 1e-4, 16 layers, context 1024, prompt masking, seed 4032, validation every 50 steps, checkpoint every 100. Four-bit frozen base weights plus trainable LoRA adapters constitute QLoRA. If memory fails, reduce batch to 2 then layers to 8. At most one improvement round is allowed if MAE reduction is below 20% or strict JSON validity below 90%.

Scripts skip valid existing outputs; `--force` deliberately regenerates them. Training uses a receipt with config/data/adapter hashes, rather than treating an intermediate checkpoint as completion. Evaluation resumes complete per-example JSONL records and rejects mismatched model/data fingerprints. Run names identify experiments. Full commands, adjustments, timing and resumability state are in PROGRESS.md.

## Evaluation and inference

See `results/eval.md` for measured results, per-dimension MAE, verdict confusion matrices and three fixed-index base/tuned comparisons. Invalid responses receive MAE 4.0 for all dimensions and count as failed verdict agreement. Validity checks the full contract, not just JSON syntax. Derived portfolio verdicts use weighted scores divided by 5 (not a 1–5 min/max rescale).

`src/scorer.py:score_idea(title, description, profile)` returns the six score/reason objects or None if local weights are absent or generation is invalid. M10_ADAPTER_PATH overrides the selected adapter; M10_MODEL overrides the model. It never implicitly downloads a model. `results/best_model.json` selects the best measured compliant model. CPU deployment lives in `services/rubric-model`, with the same system prompt and a mounted exported model.

## Limitations

This is rubric imitation on a small synthetic dataset. Shared signal templates across splits make it easier than real language understanding. Unique cohort titles guarantee prompt disjointness, not semantic independence. The small test set gives noisy rates; the prescribed improvement policy uses test feedback and introduces selection bias. Reasons are not independently graded. No external demand or competition claims were verified. Production integration needs evidence ids, confidence, evaluation on unseen human-authored ideas, and M11's actual gates. The serving normalization step is deliberately separate from strict raw-generation evaluation.

## Autonomous pipeline

```sh
nohup bash services/finetune/scripts/pipeline.sh > services/finetune/logs/pipeline.log 2>&1 &
tail -n 30 services/finetune/logs/pipeline.log
```

The pipeline downloads the selected model, evaluates the base, trains and plots losses, evaluates the adapter, performs at most one required improvement round, selects `results/best_adapter.txt`, fuses/exports, and writes `results/PIPELINE_DONE`. Each stage has timestamped START/DONE/FAILED lines and its own log. HTTP Hugging Face downloads are used because Xet did not make progress on this connection. In tool environments that terminate background process groups, launch with Python `subprocess.Popen(..., start_new_session=True)`; the running PID and local launch time are recorded in PROGRESS.md. `results/environment.txt` captures the installed packages.
