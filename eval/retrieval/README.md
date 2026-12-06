# Retrieval benchmark review

The benchmark uses M6's PostgreSQL queries, pgvector, pinned MiniLM and all three retrieval modes. The CI corpus consists of 130 genuine, attributed Software Recommendations question excerpts. The full reproducible inventory contains 2,401 distinct cards from three platforms. See the [data license](DATA_LICENSE.md), [corpus manifest](../../docs/kb-corpus-manifest.json), and [provisional comparison](results.md).

Generate the review package from the repository root in an activated Python 3.12 environment.

```powershell
$env:PYTHONPATH = 'shared/schemas'
$root = '.cache/sulaim/m6'
python -m jobs.ingestion snapshot eval/retrieval/cc-by-sa-4.0.jsonl --output "$root/eval-corpus.json" --report "$root/eval-normalization.json"
python -m eval.retrieval.review "$root/eval-corpus.json" --catalog "$root/review-catalog.txt" --template "$root/review-queries.json"
```

1. Write at least 20 original search queries from student idea discovery or validation scenarios in the review JSON. Include a spread of topics, synonym phrasing, and a few date, source or niche filter cases.
2. Use the alphabetical catalog and linked sources to assign known relevant canonical IDs. An optional `--contains` literal filter narrows the catalog without running retrieval. Record the actual author and have a reviewer confirm or correct the labels from source material. Use up to five highly relevant IDs where feasible and ensure that they match any filters. Judge relevant cards from this catalog before viewing benchmark output.
3. Set the status to `human-reviewed` after authoring and review, then save the completed file as `eval/retrieval/reviewed.json`. The CI gate accepts 20 or more distinct texts with an author, reviewer and confirmed relevant IDs. A separate reviewer can apply or extend the same judgments on the full corpus after checking its independently generated catalog.

The provisional set's queries and relevance suggestions came from Codex reading the alphabetical catalog. They are engineering checks. The quality gate requires macro Recall@5 ≥ 0.60 and MRR ≥ 0.50 (reciprocal rank within the top five). Missing reviewed labels exit 2. Falling below either threshold exits 1. Baselines were fixed before scoring. No source provider is contacted during scoring or by the Actions retrieval jobs.

With the model available locally and the snapshot loaded into an isolated evaluation database, run the reviewed gate:

```powershell
python -m eval.retrieval.benchmark --snapshot "$root/eval-corpus.json" --queries eval/retrieval/reviewed.json --output "$root/reviewed-results.json" --gate
```

For full-corpus engineering replay, use the same provisional queries with the full snapshot identifier. The benchmark verifies every expected ID and requires the database to contain exactly the loaded snapshot.

```powershell
$labels = Get-Content -Raw eval/retrieval/provisional.json | ConvertFrom-Json
$labels.corpus_sha256 = (Get-FileHash "$root/corpus.json").Hash.ToLower()
$labels | ConvertTo-Json -Depth 12 | Set-Content -Encoding utf8 "$root/full-provisional.json"
$env:KB_DATABASE_URL = $env:KB_FULL_DATABASE_URL
python -m eval.retrieval.benchmark --snapshot "$root/corpus.json" --queries "$root/full-provisional.json" --output "$root/full-results.json"
```

Use UTF-8 for query sets. The runner accepts a UTF-8 BOM in PowerShell-generated JSON.
