# ADR 002. Evidence-backed dimension scoring with local QLoRA and CPU serving

**Date** 2026-12-06

**Status** Accepted for the experimental M10 pipeline. Human review pending.

## Context

The official Section 6 requirements superseded the original six-score response design before any training ran. The scorer must use a 1B to 3B model, fine-tune it, and serve on CPU. The primary model is Llama-3.2-1B-Instruct-4bit trained with MLX QLoRA on an Apple M3. Llama's architecture supports a GGUF deployment path. Qwen2.5-1.5B is the authorized gated-download fallback. The Llama community weights downloaded without a login. Xet stalled, so ordinary Hugging Face HTTP downloads are used.

## Options considered

- **Few-shot prompting.** Cheaper to develop but does not fulfil fine-tuning.
- **Hosted fine-tuning.** Adds external cost and data transmission.
- **CUDA training.** Requires different hardware.
- **A 3B model.** Optional experiment after the required work.

## Decision

Train on 360 examples from 60 ideas, one row per idea/evidence/dimension. Each idea has three synthetic evidence cards. Transparent rubric labels cover 0 to 5 half steps and null abstention without supporting evidence. Split by idea: 43 actual train, 5 valid and 12 test ideas, with all 72 test rows queued in a human-review CSV. No labels are claimed to be hand checked. Optional hosted drafts are cached separately when a key exists.

Rubrics are versioned as dimension@v1. The user supplied official Section 5.1 level-5 anchors; levels 0 to 4 scale down from them. The early pre-anchor training attempt was interrupted and the dataset regenerated before restarting.

Evaluate base and tuned models with the same prescribed prompt. Distinguish JSON syntax validity from schema and evidence validity. Penalize invalid numeric-label predictions and report abstentions separately. Report both penalized MAE and schema-valid-only MAE to separate format failure from numeric accuracy. Record latency, citation membership, configured hosted token cost, derived verdict agreement and confusion matrices. Re-score cached generations with checked human CSV labels later. A base that does not know the output schema makes format learning a major component of improvement.

Fuse and dequantize, then export GGUF for a separate non-root Python 3.12 CPU container. If export is incompatible, retain the HF fused model for a transformers CPU fallback. Mount weights read-only and distribute them as GitHub release assets, not Git blobs or image layers. The service validates through the shared schema, retries once, then logs hosted fallback or returns abstention. Readiness requires a loaded model. Kubernetes resources are based on actual container measurements.

## Consequences

This architecture separates Apple GPU training from portable CPU serving. It also increases export size and CPU latency. Synthetic evidence, shared phrase templates, uncalibrated confidence and a small test set limit generalization. The test-triggered improvement round introduces selection bias. Neither this model nor its derived evaluation verdict bypasses M11's evidence gates or decides the production verdict.
