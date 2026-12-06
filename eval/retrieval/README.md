# Retrieval benchmark review

The benchmark uses M6's PostgreSQL queries, pgvector, pinned MiniLM and all three retrieval modes. The CI corpus consists of 130 attributed Software Recommendations question excerpts. The full reproducible inventory contains 2,401 distinct cards from three platforms. See the [data license](DATA_LICENSE.md), [corpus manifest](../../docs/kb-corpus-manifest.json), and [reviewed and provisional results](results.md).

Generate the review package from the repository root in an activated Python 3.12 environment.

```powershell
$env:PYTHONPATH = 'shared/schemas'
$root = '.cache/sulaim/m6'
python -m jobs.ingestion snapshot eval/retrieval/cc-by-sa-4.0.jsonl --output "$root/eval-corpus.json" --report "$root/eval-normalization.json"
python -m eval.retrieval.review "$root/eval-corpus.json" --catalog "$root/review-catalog.txt" --template "$root/review-queries.json"
```

1. Write at least 20 original search queries from student idea discovery or validation scenarios in the review JSON. Include a spread of topics, synonym phrasing, and a few date, source or niche filter cases.
2. Use the alphabetical catalog and linked sources to assign known relevant canonical IDs. An optional `--contains` literal filter narrows the catalog without running retrieval. Record the actual author and have a reviewer confirm or correct the labels from source material. Use up to five highly relevant IDs where feasible and ensure that they match any filters. Judge relevant cards from this catalog before viewing benchmark output.
3. Set the status to `human-reviewed` after authoring and independent review. The CI gate requires at least 20 distinct texts with an author, reviewer and confirmed relevant IDs. The finalized licensed file is `eval/retrieval/reviewed.json`. The full-corpus review uses the same query texts and filters with independently reviewed relevance judgments from its own catalog.

The provisional set's queries and relevance suggestions came from Codex reading the alphabetical catalog. They are engineering checks. The quality gate requires macro Recall@5 ≥ 0.60 and MRR ≥ 0.50 (reciprocal rank within the top five). Missing reviewed labels exit 2. Falling below either threshold exits 1. Baselines were fixed before scoring. No source provider is contacted during scoring or by the Actions retrieval jobs.

## Replay the reviewed benchmarks

Run from the repository root with Python 3.12, the pinned MiniLM cache, and the two isolated PostgreSQL/pgvector databases already loaded from their pinned snapshots. Set `KB_DATABASE_URL` to the licensed database and `KB_FULL_DATABASE_URL` to the full database through your local configuration. The scorer checks exact indexed card membership and the completed ingestion snapshot and model. The full snapshot and its reviewed judgments are local artifacts.

```powershell
$root = '.cache/sulaim/m6'
$env:PYTHONPATH = "$PWD;$PWD/shared/schemas"
$env:KB_MODEL_DIR = (Resolve-Path "$root/model").Path
$out = Join-Path $root ('reviewed-replay-' + [guid]::NewGuid().ToString('N'))
$review = '.cache/sulaim/runs/phase3-closure-01/validate-review.py'
python $review "$root/eval-corpus.json" eval/retrieval/reviewed.json
python $review "$root/corpus.json" "$root/full-reviewed.json"
python -m eval.retrieval.benchmark --snapshot "$root/eval-corpus.json" --queries eval/retrieval/reviewed.json --output "$out/reviewed-results.json" --gate
$licensedExit = $LASTEXITCODE
$licensedDb = $env:KB_DATABASE_URL
try {
    $env:KB_DATABASE_URL = $env:KB_FULL_DATABASE_URL
    python -m eval.retrieval.benchmark --snapshot "$root/corpus.json" --queries "$root/full-reviewed.json" --output "$out/full-reviewed-results.json" --gate
    $fullExit = $LASTEXITCODE
} finally {
    $env:KB_DATABASE_URL = $licensedDb
}
"Gate exits: licensed=$licensedExit full=$fullExit"
```

For a detached evidence run in the shared workspace, use the existing Windows runner. It keeps both results, per-corpus exit codes, corpus and query hashes, model revision, and integration provenance together under the run ID.

```powershell
$id = 'm6-reviewed-' + [guid]::NewGuid().ToString('N')
& .cache/sulaim/runs/Start-PhaseRun.ps1 -Id $id -WorkingDirectory . -Revision (git rev-parse HEAD) `
    -ScriptPath .cache/sulaim/runs/phase3-closure-score-reviewed.ps1 `
    -CorpusHash (Get-FileHash "$root/eval-corpus.json").Hash.ToLower() `
    -ModelRevision '1110a243fdf4706b3f48f1d95db1a4f5529b4d41'
Get-Content ".cache/sulaim/runs/$id/status.json"
```

Use UTF-8 for query sets. The runner accepts a UTF-8 BOM in PowerShell-generated JSON.
