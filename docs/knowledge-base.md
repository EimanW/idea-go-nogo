# M6 knowledge base and M6i ingestion

M6 serves ranked evidence and source-aware card inventories. M6i normalizes, chunks, embeds and indexes immutable acquisition snapshots or reads a finalized scheduled export. It accepts the shared Phase 2 `SourceRecord` wire schema. Both run from the KB image, using separate commands and database credentials in production.

## Corpus and snapshots

The verified pilot and bulk exports contain 2,599 rows representing 2,593 distinct provider IDs. Normalization retained 2,471 source records across 2,401 cards. Eight broad collections, 84 general discussions, and 30 sparse repository listings were excluded. Six records repeated a provider ID. Canonical citation URLs did not repeat once provider IDs were consolidated. Stable URL or exact text matching eliminated 70 further card duplicates. Fourteen resulting cards retain multiple source platforms.

| Platform | Source records | Linked unique cards |
| --- | ---: | ---: |
| Hacker News | 902 | 847 |
| GitHub | 599 | 598 |
| Stack Exchange | 970 | 970 |

Per-source card totals count shared cards in each linked source. `IdeaCard` represents unavailable customer, stage, problem or summary with `unknown`; funding and publication use null when unknown. Use native tags plus documented, literal niche tags derived from title and description. Treat source strings as untrusted data. Collector sanitation is followed by input hash, provider, canonical URL, quality and instruction-pattern checks. Retain public URLs, publication and retrieval dates, author attribution and returned reuse metadata. URL identity removes common tracking fields, canonicalizes public provider URLs and can use explicit project URLs to link HN to a GitHub repository. A longer exact normalized product description plus the same normalized name can join an additional identity. Distinct projects with similar names remain separate unless corroborated by these signals. The report records invalid input lines, exclusions and counts. Review uncertain pairs through their source records.

Regenerate the ignored full snapshot from the two retained exports. The linked manifest records both verified inputs and the derived checksum. Re-collecting today can yield a different corpus. Keep the full exports and snapshot within the approved working environment. HN user submissions and repository descriptions remain linked and attributed locally. Repository license metadata alone does not authorize publication of collected descriptions. Stack Exchange text with unverified revision-level licensing or missing attribution is excluded from the redistributed subset. The tracked 130-card CI subset preserves CC BY-SA 4.0 attribution and records its transformations. [Corpus manifest](kb-corpus-manifest.json) · [Evaluation data license](../eval/retrieval/DATA_LICENSE.md) · [GitHub terms](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service) · [YC terms](https://www.ycombinator.com/legal/)

From the repository root, set up Python 3.12 and a dedicated PostgreSQL 16 database with pgvector.

```powershell
python -m pip install -r services/kb/requirements.txt -e shared/schemas
$root = '.cache/sulaim/m6'
$env:KB_MODEL_DIR = "$root/model"
python -m services.kb.src.provision "$env:KB_MODEL_DIR"
Get-FileHash .cache/sulaim/acquisition/bulk/records.jsonl, .cache/sulaim/runs/m5-m4-pilot-01/dataset/records.jsonl
python -m jobs.ingestion snapshot .cache/sulaim/acquisition/bulk/records.jsonl .cache/sulaim/runs/m5-m4-pilot-01/dataset/records.jsonl --output "$root/corpus.json" --report "$root/normalization.json"
$sha = (Get-FileHash "$root/corpus.json").Hash.ToLower()
python -m jobs.ingestion apply "$root/corpus.json" --sha256 $sha --result "$root/full-result.json"
```

Set `KB_DATABASE_URL` in the shell before `apply`. Use the same checksum and command to resume. A single advisory lock serializes writers. Embedding cache commits survive a failure, and the ingestion run ledger tracks the last committed group and counters. Replaying an already passed run processes upserts again; the measured replay created zero cards or embeddings. Use a fresh isolated database to reproduce exact snapshot counts. Scheduled runs are additive and can retain previously fetched source records absent from a new export.

## Storage, embeddings and citations

The Phase 1 PostgreSQL workload uses a matched Alpine PostgreSQL 16.13 image with pgvector 0.8.2 built from a SHA-verified release. The KB migrations use their own `kb.schema_migrations` ledger and never edit gateway Alembic revisions. Apply them via `python -m services.kb.src.db` or ingestion. Run with a database role allowed to create the schema and extension. Grant the service reader `USAGE` on the schema and `SELECT` on its tables. The read-only HTTP service needs no database DDL rights.

The model is the Apache-2.0 all-MiniLM-L6-v2 quantized ONNX build pinned at `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. Tokenizer and model files are verified by SHA-256. CPU inference uses two intra-op threads by default, batches of up to 32, attention-mask-aware mean pooling and L2 normalization. Text is Unicode NFKC-normalized, whitespace-collapsed and split into 120-word bodies with 24 words of overlap and the title prepended. WordPiece inputs are capped at 256 tokens. Embedding identity includes the normalized text hash, model revision, artifact and pooling version. [MiniLM model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) · [pgvector indexing](https://github.com/pgvector/pgvector)

Original provider IDs retain their 24-hex acquisition card ID and `#c0` evidence. A new card normally starts with the lowest provider card ID in its group. Incremental merges keep the oldest persisted card and its historical aliases. Each searchable chunk uses the source provider ID and a numeric content-hash suffix. Retired chunks and archived citations still resolve, including first-seen text and link. The `resolved_card_id` field identifies the current canonical card. A historically excluded record can resolve as archived evidence with an exclusion reason. Evidence never observed in an export cannot be reconstructed from its identifier alone.

English FTS and cosine retrieval each contribute up to 120 candidates. With date/source/niche filters, vector ranking uses exact cosine over the eligible slice. Unfiltered queries use HNSW. Each branch contributes up to 40 distinct cards to weighted reciprocal rank fusion, then an explicit cosine and term-overlap score reranks the union. Identifiers break ties. The API returns one source-backed chunk per card.

## Internal HTTP contracts

| Endpoint | Contract |
| --- | --- |
| `POST /search` | `query`, optional `k` from 1 to 20, `sources`, `niches`, aware `published_after` inclusive and `published_before` exclusive. Optional `mode` is hybrid (default), vector or lexical. Returns `{"evidence":[...]}` with shared EvidenceItem objects in rank order. |
| `GET /health`, `GET /ready` | Process liveness and readiness for the pinned local model, database and populated index. |
| `GET /cards/{card_id}` | Canonical shared IdeaCard plus all source metadata. Provider aliases resolve to the existing canonical card. |
| `GET /evidence/{evidence_id}` | Shared EvidenceItem plus the resolved canonical ID, active status and applicable exclusion. Encode the hash as `%23` in HTTP paths. |
| `GET /cards` | M7 inventory. Same filter names repeated as query parameters, optional `after` cursor and `limit` 1–100. Each result includes per-source publication/fetch dates, tags and attribution with the shared card. |
| `GET /coverage` | Overall distinct cards, active chunks, by-source cardinality and most recent dates, distinct cards per tag, stale source counts and ingestion outcome/update totals. |

Sources match any supplied platform. Niches match any supplied normalized tag at card level. Filters combine with AND across fields. The date range applies to the corresponding provider row and excludes unknown publication dates if specified. On the inventory endpoint a matching card still includes its other corroborating references. M7 can use the per-source dates for monthly counts without deriving trends from the primary card date alone. The default freshness window is 30 days from source fetch; set `KB_STALE_AFTER_DAYS` to adjust it.

M3 can call `services.kb.src.client.search(query, k=5)` synchronously or await `search_async(query, k=5)`. The thin client validates shared evidence and propagates HTTP and availability errors for the orchestrator to handle. Configure `KB_URL=http://kb:8000`; package the client and shared schemas or call the HTTP endpoints directly. M3 and M7 were placeholders on the fetched dev tip. No business logic owned by the other account is edited here.

## Workloads

The standalone overlay under `platform/kb` allows this branch to test independently. The Compose overlay provisions an isolated vector database and a named volume. Set `IMAGE_TAG` to the commit SHA; set `KB_COMPOSE_DB_PASSWORD` and a matching `KB_COMPOSE_DATABASE_URL` (host `postgres:5432`, database/user `kb`). Optionally set `KB_ACQUISITION_DIR` to a directory holding the finalized records export.

```powershell
docker compose -f platform/kb/compose.yaml up -d --build postgres kb
docker compose -f platform/kb/compose.yaml run --rm ingestion
Invoke-RestMethod http://127.0.0.1:18086/ready
```

The Kubernetes overlay expects the Phase 1 namespace, DNS, default-deny and PostgreSQL plus the Phase 2 acquisition claim named `scout-acquisition`. PRs #11 and #13 supply these dependencies on `dev`. Build `idea-kb:$revision` and `idea-postgres-vector:$revision` locally or obtain the same tags from the approved registry. After a PostgreSQL backup, update only the existing StatefulSet image in place to the tested vector build. Retain its PostgreSQL 16 PVC. Use the configured installation's procedure to populate Secrets `kb-db-reader` and `kb-db-writer` (key `url`), and keep their values out of Git. Use separate DSNs and grant reader access after applying migrations.

```powershell
$revision = git rev-parse HEAD
$kubeconfig = '.cache/sulaim/kubeconfig'
$kind = '.cache/sulaim/tools/kind.exe'
& $kind load docker-image --name idea-validator "idea-kb:$revision" "idea-postgres-vector:$revision"
kubectl --kubeconfig $kubeconfig -n idea-validator set image sts/postgres "postgres=idea-postgres-vector:$revision"
kubectl --kubeconfig $kubeconfig -n idea-validator rollout status sts/postgres
kubectl --kubeconfig $kubeconfig kustomize platform/kb/k8s |
  ForEach-Object { $_ -replace ':set-commit-sha', ":$revision" } |
  kubectl --kubeconfig $kubeconfig apply -f -
kubectl --kubeconfig $kubeconfig -n idea-validator wait --for=condition=complete job/kb-ingestion-bootstrap --timeout=600s
kubectl --kubeconfig $kubeconfig -n idea-validator rollout status deploy/kb
```

The bootstrap Job expects `/data/daily/records.jsonl`; create a bounded upstream acquisition run or render a different completed export path before applying it. For repeats, use a distinct Job name derived from the suspended CronJob. Schedule M6i after the M4 collector completes and keep both schedules suspended until the deployment is ready. The ingestion mount is read-only, and the runtime model is already present. Calico permits only the database port and cluster DNS from KB and ingestion workloads. Pods labelled `orchestrator` or `analyst` can reach KB on port 8000. M5 owns application egress.

Both independently reviewed hybrid benchmarks passed the frozen local gate. Licensed Recall@5/MRR was 0.9500/0.8917 on 130 cards. Full-corpus Recall@5/MRR was 0.6425/0.8292 on 2,401 cards. The [retrieval results](../eval/retrieval/results.md) contain the corpus and query pins, per-query scores and limitations.

[Evaluation workflow](../eval/retrieval/README.md) · [Retrieval ADR](decisions/004-hybrid-retrieval.md)
