# Phase 3 retrieval results

## Human-reviewed acceptance, 6 December 2026

Eiman Wasim authored 20 distinct queries. M Huzaima independently reviewed relevance judgments for each corpus. AI assistance identified possible relevance corrections, which the human reviewer assessed. Both datasets use the same query texts and filters. The licensed set has 31 judgments and the full set has 57. See the [AI usage log](../../docs/ai-usage-log.md).

The detached run `phase3-final-reviewed-02` scored both completed, pinned PostgreSQL 16 / pgvector 0.8.2 indexes using cached MiniLM at `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. The integration tree was `71fb258a9aadc42fff1ed1214f7873a3fcea4373`, from feature head `0d8fa26643b493dd0bed10cd32e37b5cca1828da` and dev `3754a7f0923ac8857546880deff73095146dac93`. An offline preflight confirmed the corpus pins, canonical IDs, attribution and matching source, niche and date metadata for q04, q08, q12, q16 and q18. The scorer verified exact indexed card membership and the completed snapshot and model on each database.

| Corpus | Cards | Queries | Judgments | Corpus SHA-256 | Query SHA-256 |
| --- | ---: | ---: | ---: | --- | --- |
| Licensed CI | 130 | 20 | 31 | `4f299342f49288438b70a27ec5845b757ecc911cbee15346fcded36350085cb1` | `2d2ae8c4ba225b5749be876a12d071e708fc6582cbd3c93c828fe9830a0f15b7` |
| Full | 2,401 | 20 | 57 | `e209b1c6eca1c0380293b83f27cbed0c97d48aeb45d60bcbbacbf05d3e316c6e` | `06edbe3f7e70b5d4daf21c10217cb01cce53903b196adbd188e3bd78c593be06` |

| Corpus | Mode | Recall@5 | MRR |
| --- | --- | ---: | ---: |
| Licensed | Lexical | 0.7958 | 0.7267 |
| Licensed | Vector | 0.9500 | 0.8875 |
| Licensed | Hybrid + reranking | 0.9500 | 0.8917 |
| Full | Lexical | 0.4533 | 0.6017 |
| Full | Vector | 0.6450 | 0.9000 |
| Full | Hybrid + reranking | 0.6425 | 0.8292 |

Both hybrid gates passed with exit code `0` at the frozen thresholds of Recall@5 ≥ 0.60 and MRR ≥ 0.50. MRR uses the first relevant rank within the top five. The full-corpus vector mode scored higher than hybrid on both metrics. No ranking or threshold changes were made for this evaluation.

### Per-query Recall@5 / MRR

| ID | Licensed lexical | Licensed vector | Licensed hybrid | Full lexical | Full vector | Full hybrid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| q01 | 0.6667 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.2000 / 1.0000 | 0.2000 / 1.0000 | 0.4000 / 1.0000 |
| q02 | 0.0000 / 0.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.0000 / 0.0000 | 0.3333 / 1.0000 | 0.3333 / 1.0000 |
| q03 | 1.0000 / 0.5000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 0.2000 | 1.0000 / 1.0000 | 1.0000 / 0.5000 |
| q04 | 0.7500 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.5000 / 1.0000 | 0.5000 / 1.0000 | 0.5000 / 1.0000 |
| q05 | 0.0000 / 0.0000 | 0.0000 / 0.0000 | 0.0000 / 0.0000 | 0.0000 / 0.0000 | 0.2500 / 0.5000 | 0.2500 / 0.5000 |
| q06 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.2000 / 1.0000 | 0.4000 / 0.5000 | 0.4000 / 0.3333 |
| q07 | 1.0000 / 0.2000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.0000 / 0.0000 | 0.4000 / 1.0000 | 0.4000 / 1.0000 |
| q08 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| q09 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| q10 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.0000 / 0.0000 | 1.0000 / 1.0000 | 0.5000 / 1.0000 |
| q11 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.5000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| q12 | 1.0000 / 0.3333 | 1.0000 / 0.2500 | 1.0000 / 0.3333 | 0.0000 / 0.0000 | 0.0000 / 0.0000 | 0.0000 / 0.0000 |
| q13 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.2500 / 1.0000 | 0.5000 / 1.0000 | 0.5000 / 1.0000 |
| q14 | 1.0000 / 0.5000 | 1.0000 / 0.5000 | 1.0000 / 0.5000 | 0.6667 / 1.0000 | 0.6667 / 1.0000 | 0.6667 / 1.0000 |
| q15 | 0.0000 / 0.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.0000 / 0.0000 | 0.4000 / 1.0000 | 0.4000 / 0.2500 |
| q16 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| q17 | 0.5000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.5000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| q18 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 0.3333 | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| q19 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.5000 / 1.0000 | 0.5000 / 1.0000 | 0.5000 / 1.0000 |
| q20 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.7500 / 0.5000 | 0.7500 / 1.0000 | 1.0000 / 1.0000 |

All modes missed q05 on the licensed corpus and q12 on the full corpus. Full-corpus hybrid retrieved some but fewer than all known relevant cards for q01, q02, q04, q05, q06, q07, q10, q13, q14, q15 and q19. Full lexical additionally missed every judgment for q02, q05, q07, q10 and q15. These scores cover the reviewed judgments for these two snapshots. The full-corpus ranked IDs, missed-card IDs and benchmark inputs stay in the private run directory.

See the [offline reproduction commands](README.md#replay-the-reviewed-benchmarks) and the [licensed reviewed queries](reviewed.json).

## Historical provisional results

Both earlier runs use 20 **provisional** Codex queries with suggested relevant cards selected from an alphabetical catalog. They ran against real PostgreSQL 16, pgvector 0.8.2 and the pinned MiniLM model. The same known-relevant IDs were present in both snapshots.

| Corpus | Mode | Recall@5 | MRR |
| --- | --- | ---: | ---: |
| 130 CI cards | Lexical | 0.825 | 0.552 |
| 130 CI cards | Vector | 0.950 | 0.910 |
| 130 CI cards | Hybrid + reranking | 0.950 | 0.917 |
| 2,401 full cards | Lexical | 0.525 | 0.324 |
| 2,401 full cards | Vector | 0.850 | 0.733 |
| 2,401 full cards | Hybrid + reranking | 0.825 | 0.800 |

The vector branch found more labeled results in the top five on the full corpus. Hybrid placed the first known-relevant result higher on average. Lexical-only search had the lowest scores on both snapshots. An initial unweighted fusion gave full-corpus Recall@5 of 0.625 and MRR of 0.650. The ranking formula was revised once on these provisional queries to give noisy OR matches less influence. The thresholds stayed at Recall@5 ≥ 0.60 and MRR ≥ 0.50.

[Machine-readable CI-corpus results](results-ci-provisional.json) · [Machine-readable full-corpus results](results-full-provisional.json).
