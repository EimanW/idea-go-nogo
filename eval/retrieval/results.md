# Phase 3 retrieval results

Both runs use 20 **provisional** Codex queries with suggested relevant cards selected from an alphabetical catalog. They ran against real PostgreSQL 16, pgvector 0.8.2 and the pinned MiniLM model. The same known-relevant IDs are present in both snapshots. These sets do not measure exhaustive relevance or independently reviewed quality.

| Corpus | Mode | Recall@5 | MRR |
| --- | --- | ---: | ---: |
| 130 CI cards | Lexical | 0.825 | 0.552 |
| 130 CI cards | Vector | 0.950 | 0.910 |
| 130 CI cards | Hybrid + reranking | 0.950 | 0.917 |
| 2,401 full cards | Lexical | 0.525 | 0.324 |
| 2,401 full cards | Vector | 0.850 | 0.733 |
| 2,401 full cards | Hybrid + reranking | 0.825 | 0.800 |

The vector branch found more labeled results in the top five on the full corpus. Hybrid placed the first known-relevant result higher on average. Lexical-only search had the lowest scores on both snapshots. An initial unweighted fusion gave full-corpus Recall@5 of 0.625 and MRR of 0.650. The ranking formula was revised once on these provisional queries to give noisy OR matches less influence. The thresholds stayed at Recall@5 ≥ 0.60 and MRR ≥ 0.50.

The final acceptance gate is pending the [human-written queries and reviewed judgments](README.md). The 130-card corpus exercises the genuine retrieval code in CI. Run the separately pinned full-corpus evaluation locally after reviewing judgments for that corpus.

[Machine-readable CI-corpus results](results-ci-provisional.json) · [Machine-readable full-corpus results](results-full-provisional.json).
