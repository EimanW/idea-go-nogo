# ADR 004. PostgreSQL hybrid retrieval

**Date** 2026-12-06

**Status** Implemented. Human retrieval acceptance pending.

## Context

M6 needs searchable product and problem evidence for M3 and M7, persistent citations and dated, source-aware coverage. M6i receives versioned acquisition exports. Runtime requests must remain inside the platform.

## Options considered

- **A separate vector database.** Would require another persistent workload and coordination of card, filter and evidence updates.
- **Lexical-only search.** Misses conceptual paraphrases.
- **Vector-only search.** Handles paraphrases better and remains available for diagnostic comparison.
- **A cross-encoder reranker.** Would add a second model and more CPU per query.

## Decision

Keep the gateway's PostgreSQL 16 engine. Add pgvector 0.8.2 to the Phase 1 Alpine base and use independent, checksummed SQL migrations in schema `kb`. Use GIN-backed English full text and HNSW cosine search over 384-dimensional MiniLM embeddings. Model and tokenizer artifacts are pinned and verified at build and startup. Ingest in restartable transactions, cache by model and content hash, and track original citations separately from searchable chunks.

## Consequences

Reciprocal rank fusion uses both branches, with cosine and literal term overlap reranking the bounded union. On the provisional full corpus, hybrid improved MRR from 0.733 to 0.800 relative to vector-only and returned fewer known relevant items in the top five (0.825 vs. 0.850 Recall@5). Keeping lexical candidates in the union supports literal names and terms. The designed threshold can be confirmed once human judgments are available. Strong filters use exact cosine scoring on the eligible slice. The pinned ONNX artifact targets x86-64 with AVX2.

AI usage: Codex drafted the ADR, implemented and measured the comparison, and identified the outstanding independent review. [Benchmark and metrics](../../eval/retrieval/results.md)
