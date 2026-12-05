# ADR 001: Local QLoRA rubric scoring and CPU deployment

Date: 2026-12-06. Status: accepted for an experimental M10 benchmark.

## Context

The project needs a fine-tuned model in the 1B–3B range with measurable held-out improvement, while training runs on an Apple M3 laptop. Linux containers do not provide Apple's Metal backend. Scores must remain higher-is-better across six dimensions; the deterministic M11 engine owns verdict decisions.

## Decision

Use MLX QLoRA on a four-bit Llama-3.2-1B-Instruct community conversion. Llama supports the desired GGUF export path and keeps training costs suitable for an M3 laptop. The earlier 0.5B proposal was superseded before any baseline or training ran. If gated access prevents downloading Llama, use Qwen2.5-1.5B-Instruct-4bit, which satisfies the size requirement. A 3B comparison is optional after required work.

Create 160 deterministic template/component examples with transparent signal-based labels and domain/quality-stratified 120/15/25 splits. Measure base and adapted models with identical prompts and greedy generation. Penalize invalid outputs rather than silently omitting them. Record dataset fingerprints, raw generations, adapter receipts, losses and exact commands.

Fuse and dequantize the chosen adapter, exporting GGUF for llama-cpp-python CPU inference in a separate Python 3.12 container. Mount weights read-only; never commit or bake them into the image. If native export fails, attempt a compatible conversion or retain fused Hugging Face weights for a transformers CPU fallback. Serve a validated six-dimensional JSON result, normalize bounded half-step scores, and retry malformed generation once. Keep experimental scores separate from production evidence-backed schemas.

## Alternatives

- Few-shot prompting avoids training and is an appropriate future comparison, but does not fulfill the fine-tuning requirement.
- Hosted fine-tuning shifts infrastructure to a provider but requires external APIs, cost, and data transmission.
- CUDA on a PC supports mature PyTorch tooling but does not match the available machine.
- Training a larger 3B model may improve quality at higher time and memory cost; use only after the required experiment is complete.

## Consequences

Training uses Apple GPU acceleration while deployment is portable CPU inference. Fusion increases disk footprint and CPU serving may be slow. Synthetic labels are reproducible but encode arbitrary assumptions and template shortcuts. A 25-case test set and a test-triggered improvement round cannot establish broad real-world performance. No model-generated verdict replaces M11, and no synthetic reason is treated as verified evidence.
