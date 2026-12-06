# M10 evidence-backed QLoRA scorer

Fine-tune Llama-3.2-1B-Instruct-4bit with MLX on Apple Silicon, then serve the fused model on CPU. This is a synthetic rubric-imitation benchmark, not verified market analysis. M11 remains responsible for verdicts.

## Dataset and rubric

`make_dataset.py` creates 60 ideas × six dimensions = 360 examples, with one example per (idea, evidence set, dimension). Each idea has three synthetic evidence cards with ids `card_XXXX#cN`, source, quote and URL. Ten domains and varied student profiles are represented. All eleven scores 0–5 in half steps occur in each dimension. Missing supporting evidence produces score null, confidence 0, evidence_ids []. Quotes for supported scores map transparently to integer anchors or an explicit transition between adjacent anchors; draft confidence is 0.7, not calibrated. Level-5 claims are corroborated across three distinct synthetic source cards and all supporting ids are cited.

Versioned rubrics are in `rubrics/<dimension>@v1.md`. Level-5 anchors are the official Section 5.1 text supplied by the user; levels 0–4 form a monotonic scale down from those anchors. Competition and risk are higher-is-better (weak competition and low risk). Evidence is explicitly synthetic; source landing-page URLs do not verify the quotes.

The split is by idea: 48 train-pool / 12 test ideas (80/20). Five training-pool ideas are held out for validation, leaving 258 train / 30 valid / 72 test rows. No idea overlaps. Every row includes `hand_checked:false`. `eval/finetune_handcheck.csv` lists all 72 test rows for review; the generator preserves this file unless `--force` is used. The messages follow the prescribed system/user/assistant format; additional metadata is ignored by MLX's chat loader.

`label_rubric` drafts all targets. If a provider key is set, `draft_hosted.py` adds a separately cached hosted draft for comparison without claiming human review or silently replacing the transparent target. No hosted key was available in this session.

## Run and resume

From repository root, on macOS arm64 with Python 3.12:

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r jobs/finetune/requirements.txt
.venv/bin/python jobs/finetune/scripts/make_dataset.py
.venv/bin/python -m pytest jobs/finetune/tests services/scorer/tests -q
nohup bash jobs/finetune/scripts/pipeline.sh > jobs/finetune/logs/pipeline.log 2>&1 &
tail -n 30 jobs/finetune/logs/pipeline.log
```

The pipeline performs base evaluation, QLoRA training, loss extraction/plotting, adapted evaluation, a diverse v2 comparison when enabled, hosted comparison or pending row, report, selection and export. Every stage logs timestamped START/DONE/FAILED lines. It writes `results/best_adapter.txt` and `results/PIPELINE_DONE`. Existing valid generations and completed adapters are reused; intermediate checkpoints are not mistaken for completion. For tool environments that kill background process groups, use Python Popen with `start_new_session=True`. Current PID and exact launch time are in PROGRESS.md.

Training config: `config/lora.yaml`. Frozen four-bit base, LoRA rank 8, scale 20, dropout 0, 16 layers, batch 4, learning rate 1e-4, 600 iterations, maximum sequence 1024, seed 4032, prompt masking, validation every 50 steps, checkpoint every 100. Nominal exposure is 9.30 epochs (600×4/258). V1 serving and evaluation use the best saved checkpoint before validation loss first fell to 0.005 or below. V2 uses 300 iterations at 5e-5 on paraphrased training and validation evidence with distractors. Pass M10_SKIP_V2=1 to skip that comparison. Errors trigger batch 2 then layers 8. Inspect validation loss for overfitting; final adapter selection uses OOD penalized MAE, then schema validity and abstention accuracy, and is subject to selection bias. The 3B comparison is optional, secondary to the required end-to-end work.

## Evaluation and hand checking

`results/eval.md` contains one comparison table: base 1B, fine-tuned 1B, optional second round and hosted (or pending: no key). Metrics: penalized numeric-label MAE and MAE on schema-valid numeric outputs only (n/a when none), within 1, JSON syntax validity, full schema validity, share of cited ids that occur in the prompt, mean generation latency and cost per score. Invalid predictions on numeric labels incur error 5; gold abstentions have a separate accuracy metric. No cited ids gives n/a evidence share. Local API cost is zero, excluding electricity/hardware.

Derived verdicts group six dimensions per idea with weights 15/15/15/25/10/20, weighted sum / 5; GO ≥70, NO-GO <50, otherwise PIVOT. Groups with gold abstention are ineligible; missing/invalid predicted dimensions count as disagreement. This diagnostic does not replace M11 evidence gates.

For human review, fill human_score, human_reason and checked=true. Use literal `null` for abstention, not a blank numeric cell. Re-score existing generations without loading the model:

```sh
.venv/bin/python jobs/finetune/scripts/eval.py --run-name base_1b --labels eval/finetune_handcheck.csv
.venv/bin/python jobs/finetune/scripts/eval.py --run-name tuned_1b \
  --adapter jobs/finetune/adapters/llama1b_v1_selected --labels eval/finetune_handcheck.csv
.venv/bin/python jobs/finetune/scripts/report.py
```

Unchecked rows retain draft labels; metrics record the reviewed count. Hosted evaluation is ready with GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY, M10_HOSTED_MODEL, and **explicit current provider prices** M10_HOSTED_INPUT_USD_PER_MILLION / M10_HOSTED_OUTPUT_USD_PER_MILLION. Gemini defaults to gemini-3.5-flash-lite and takes precedence when its key is set. The copyable Gemini command is at the top of PROGRESS.md. Token usage and configured prices are saved for cost auditing:

```sh
.venv/bin/python jobs/finetune/scripts/eval.py --hosted --run-name hosted
```

Never put keys in repository files. The same optional hosted helper powers drafting and serving fallback. The report includes a concrete non-improvement case where one exists and explains observed limitations without inventing causality.

## Measured results

Llama 3.2 1B v1 checkpoint 200 won on OOD penalized MAE (1.443 versus v2's 2.274). The same checkpoint achieved 0.200 in-distribution. The base scored 5.000 on both sets under the invalid-output penalty, with zero eligible responses for valid-only MAE. The tuned valid-only MAEs were 0.130 in-distribution and 1.443 OOD. It missed 7 of 7 OOD abstention cases. One CPU demo also returned a score with a valid but irrelevant citation. The report and demo show the underlying generations and evidence for review.

## Export and deployment

`export_model.py` fuses the selected adapter and calls installed MLX's `--dequantize --export-gguf` flags. Weights live under ignored `jobs/finetune/models/` and `adapters/`. If export fails, preserve dequantized HF weights for transformers CPU serving. The separate service is `services/scorer`; its container mounts the model read-only. Weights ship as a **GitHub release asset**, not a Git commit or Docker layer. Follow the scorer README to package the F16 GGUF as split release assets and verify its checksum after reassembly.

## Quality and limitations

```sh
.venv/bin/ruff check jobs/finetune services/scorer
.venv/bin/python -m pytest jobs/finetune/tests services/scorer/tests -q
```

Tests never load/download a model. Training uses shared signal families, so disjoint ideas do not guarantee linguistic independence. All labels await human review. Format learning can dominate measured gains over a base model that was not taught this output contract. Source membership is not proof of evidentiary relevance. Tiny synthetic data, uncalibrated confidence, and test-triggered model selection limit generalization claims. See PROGRESS.md for actual outcomes and unresolved items.

The OOD set is `eval/finetune_ood.jsonl`. It contains 60 draft-scored rows over ten unseen domains, with natural evidence, competing claims, and unsupported dimensions. Use `eval.py --dataset eval/finetune_ood.jsonl --run-name base_1b_ood` for the base. The pipeline runs the matching adapter comparisons and reports both datasets. Neither v1 nor v2 trains on these rows.
