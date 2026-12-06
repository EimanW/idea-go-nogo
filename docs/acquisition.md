# Controlled evidence acquisition

M4 is the internal entry point for the orchestrator. M5 is the only service that requests public data. All API examples use JSON. The M3 and M7 wire contracts remain unchanged.

## Service contracts

| Service | Endpoint | Payload and behavior |
| --- | --- | --- |
| M5 | `POST /search` or `POST /fetch` | `SearchRequest` with `source`, `query`, optional one-based `page` (1–25), `limit` (1–40), `published_after` inclusive and `published_before` exclusive as timezone-aware ISO dates. Hacker News supports `mode` of `all`, `show`, or `ask`. |
| M5 | `GET /health`, `GET /ready` | Liveness and Redis readiness. |
| M4 | `POST /scout` | `{"idea_title":"Student Project Management","description":"A team task planner"}`. Returns shared `EvidenceItem` objects, a sufficiency flag, overall status, and per-source request, failure, empty, candidate and cache-hit counts. |
| M4 | `GET /health`, `GET /ready` | Liveness and M5 readiness. |

A successful M5 response includes `source`, `status`, `records`, `next_page`, `cache_hit`, `attempts`, `dropped`, `truncated`, and available quota and cooldown signals. `empty` means the API returned no rows. Failures use `timeout`, `rate_limited`, `unavailable`, `rejected`, `malformed`, or `blocked`. Request validation uses HTTP 422. Page limits and provider truncation can end pagination while additional hits exist.

M4 generates up to two topical queries and runs up to six M5 calls in parallel, using a process-wide concurrency limit. It ranks by title and description overlap, deduplicates provider IDs and normalized citation or related URLs, and prioritizes a second independent platform where available. It returns up to ten citations. The sufficiency flag requires at least three selected items across at least two platforms and describes source coverage. M11 remains responsible for verdict gating. Use the HTTP result when per-source status matters. The compatibility call returns the evidence list, with an empty list if the service, validation or transport fails.

```python
from services.scouts.src.scout import scout

evidence = await scout(idea_title, description)
```

Configure `SCOUTS_URL=http://scouts:8000` in M3. Include the scout client code and shared schemas if using the Python function from an independently packaged process. The Kubernetes overlay permits ingress to M4 from pods labelled `app: orchestrator`. The orchestrator deployment must add its own corresponding egress policy. M7 and M6i can ingest the versioned JSONL export and keep its citation identifiers.

## Sources and provenance

| Source value | Access and meaningful records | Attribution and limits |
| --- | --- | --- |
| `hackernews` | Algolia story search. Show HN finds product examples and Ask HN finds problem statements and discussions. | Credit Hacker News, link the discussion, retain its handle and keep a related project URL when supplied. Some stories have a title only and Algolia can cap pagination. [Algolia API](https://hn.algolia.com/api) · [Hacker News API](https://github.com/HackerNews/API) |
| `github` | Official repository search with public, non-archived, non-fork qualifiers. Repository metadata only. | Credit GitHub and the repository owner. Keep the repository URL and returned license metadata when available. Repository licenses and reuse rights need checking before snapshot redistribution. Search is capped to the first 1,000 hits. [Search API](https://docs.github.com/en/rest/search/search) · [Rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) |
| `stackexchange` | Official advanced search with site `softwarerecs`, collecting open Software Recommendations questions. These record user needs and feature requests. | Visually credit Stack Exchange and Software Recommendations and link the post and author when available. Preserve the returned revision license and indicate text modifications. Review rows with missing attribution before redistributing, and apply the corresponding CC BY-SA terms. [API attribution](https://stackoverflow.com/legal/api-terms-of-use) · [Content licensing](https://softwarerecs.stackexchange.com/help/licensing) · [Throttle rules](https://api.stackexchange.com/docs/throttle) |

Phase 3 should screen topical noise and duplicate products and confirm source-specific reuse terms before packaging a corpus snapshot or sharing data for training. The existing evidence schema carries a platform value and a citation URL. Rich attribution lives in `SourceRecord.provenance` for downstream presentation.

## Network, retries and cache

The outbound connector selects an exact HTTPS host and API path from the source enum. It validates every DNS answer, connects to a validated public IP, and sends the original TLS SNI and Host header. All redirects are rejected after destination validation. The displayed source and project URLs are data. M5 only calls the three search APIs and has no HTML page fetch route. Any later HTML fetcher must separately apply the target site's terms and robots policy before requesting a page.

M5 serializes calls within a provider and allows at most three simultaneous outbound requests across providers. Minimum spacing is one second for Hacker News, seven for GitHub, and two for Stack Exchange. This limit is process-local, so deploy one M5 replica and one runtime worker for the configured quota. Attempts time out after five seconds. An entire search takes at most 22 seconds, with up to three attempts for transient failures. Longer provider cooldowns are returned as telemetry and enforced for the running process. GitHub reset headers and Stack Exchange method backoff and daily quota are honored. Outbound request bodies are absent and responses are limited to 1 MiB both on the wire and after decompression. The API checks JSON media types.

Redis caches successful and genuinely empty pages by a hash of the complete request, including filters and pagination. The default TTL is 300 seconds (minimum 60). Logs report the provider, status, cache outcome, retry or backoff signals and timings, omitting provider credentials and query content. The collector logs its curated query set for reproducibility. Untrusted text passes through markup removal, obvious instruction and role-marker screening, token redaction and truncation. Downstream code must continue treating it as untrusted text.

| Setting | Default or purpose |
| --- | --- |
| `TOOLS_URL` | `http://tools:8000`, configured on M4 and collection jobs. |
| `SCOUTS_URL` | `http://scouts:8000`, configured on the orchestrator client. |
| `REDIS_URL` | `redis://redis:6379/0`, configured on M5. |
| `TOOLS_CACHE_TTL_SECONDS` | `300`. |
| `TOOLS_USE_GITHUB_TOKEN`, `GITHUB_TOKEN` | Optional, explicit opt-in with `TOOLS_USE_GITHUB_TOKEN=1` and a separately scoped credential approved for public search. The pilot used anonymous access. |
| `TOOLS_STACKEXCHANGE_KEY` | Optional app key. The pilot used anonymous access. |

## Build, run and reproduce

From the repository root in PowerShell with Docker running:

```powershell
$env:IMAGE_TAG = git rev-parse HEAD
docker compose -p idea-acquisition -f platform/acquisition/compose.yaml up -d --build --wait
docker compose -p idea-acquisition -f platform/acquisition/compose.yaml ps
docker compose -p idea-acquisition -f platform/acquisition/compose.yaml exec -T scouts python -c "import urllib.request; print(urllib.request.urlopen('http://tools:8000/ready').read().decode())"
```

The block below runs the same checked-in pilot query set from the Python 3.12 environment. Start M5 with local Redis in another terminal. Use the same output path to resume. Use a new output directory for an independent replay.

```powershell
$env:PYTHONPATH = 'shared/schemas'
$env:REDIS_URL = 'redis://127.0.0.1:6379/0'
python -m uvicorn services.tools.src.main:app --host 127.0.0.1 --port 18105 --no-access-log
```

```powershell
$env:PYTHONPATH = 'shared/schemas'
$env:TOOLS_URL = 'http://127.0.0.1:18105'
python -m services.scouts.src.collect --queries config/acquisition-pilot.json --output .cache/sulaim/acquisition/pilot --pages 2 --page-size 6 --max-records 108 --max-requests-per-source 6 --minimum-matches 0
```

The isolated Kubernetes overlay under `platform/acquisition/k8s` requires the Phase 1 namespace, default-deny, cluster DNS, and Redis. Load both SHA-tagged images into kind or use matching registry names, then render the overlay with its two placeholder tags replaced:

```powershell
$revision = git rev-parse HEAD
$kubeconfig = '.cache/sulaim/kubeconfig'
$kind = '.cache/sulaim/tools/kind.exe'
& $kind load docker-image --name idea-validator "idea-tools:$revision" "idea-scouts:$revision"
kubectl --kubeconfig $kubeconfig kustomize platform/acquisition/k8s |
  ForEach-Object { $_ -replace ':set-commit-sha', ":$revision" } |
  kubectl --kubeconfig $kubeconfig apply -f -
kubectl --kubeconfig $kubeconfig -n idea-validator rollout status deploy/tools
kubectl --kubeconfig $kubeconfig -n idea-validator rollout status deploy/scouts
kubectl --kubeconfig $kubeconfig -n idea-validator create job --from=cronjob/scout-collection scout-manual
kubectl --kubeconfig $kubeconfig -n idea-validator logs -f job/scout-manual
```

The CronJob starts suspended for explicit activation after a bounded manual test. It is set to 08:30 PKT daily, uses a durable PVC and forbids overlapping scheduled jobs. Daily mode searches the preceding three full UTC days and deduplicates across runs. Unsuspend it when the environment is ready for daily requests:

```powershell
kubectl --kubeconfig $kubeconfig -n idea-validator patch cronjob scout-collection --type merge -p '{\"spec\":{\"suspend\":false}}'
```

## Pilot observations from December 6, 2026

Anonymous API calls covered project management, developer tools and startup analytics. All 17 requested pages succeeded. The six GitHub and six HN pages and five Stack Exchange pages yielded 99 unique records after source identity and canonical URL deduplication. The repeated HN request was served by Redis with zero outbound attempts.

| Source | Returned / unique | Spot check of nine records sorted by stable ID | Metadata |
| --- | ---: | --- | --- |
| Hacker News | 36 / 36 | Six directly useful discussions or products, including a project-management question and a browser developer utility. The sample also had general discussion, a loosely related product, and an illustration. Useful for products and problems across niches. | 36 publication dates, 25 summaries, 20 linked project URLs. |
| GitHub | 36 / 36 | Six directly useful repos, including Hatch, a class project and a startup data toolkit. The others were broader directories or platforms. Useful for spotting competition and implementation patterns. | 36 publication dates and descriptions, 34 tagged items, 27 with a license label. Search quota declined from 9 to 4 during the pilot. |
| Stack Exchange | 27 / 27 | Eight directly useful concrete software needs, including project management and network diagnostics. A browser-inspector usage question was weaker. Useful for pain points, with lower yield for startup terms. | 27 publication dates, summaries and tagged items, 25 license labels, 24 profile links. Quota declined from 297 to 293. |

The pilot used two pages where available. The Stack Exchange startup analytics query ended after three results on one page. No live failures or backoffs occurred in the pilot. This spot check is a Codex review and does not constitute independently reviewed Phase 3 retrieval labels.

A separate bounded run used `config/acquisition-bulk.json` and collected 2,500 unique provider records over 78 successful pages with zero failed pages. It collected 950 Hacker News, 600 GitHub and 950 Software Recommendations records. The pilot and bulk exports contain 2,593 distinct provider IDs after merging, with six overlaps. They are candidate source records and still need Phase 3 normalization, product-level deduplication and reuse review.

Both SHA-tagged images passed the HIGH/CRITICAL vulnerability and secret scans and reached readiness under Compose and the existing kind/Calico cluster. On kind, Scouts reached Tools and M5 reached Redis and the public Hacker News API. Direct external TCP/443 timed out from Scouts and Gateway. A bounded manual Job created from the scheduled template stored 12 records on the collection PVC, four from each provider. A real M4 on-demand project management request returned ten citations across all three providers with all six M5 calls successful.

## Phase 3 ingestion format

The collector uses SQLite transactions to persist new records and page advancement together. It publishes `records.jsonl` atomically and writes `statistics.json`. The database is `checkpoint.sqlite3`. Failed pages remain resumable and durable results can be used after an interrupted run. Keep the query file, date filters, page size and cycle fixed when resuming. Increase page and record caps if additional collection is needed. The daily cycle changes at UTC midnight.

Each UTF-8 JSONL line validates as `schemas.acquisition.SourceRecord` v1. It contains `schema_version`, `card_id`, `source`, `source_id`, `canonical_url`, `title`, `summary`, `published_at`, `fetched_at`, `tags`, `content_hash`, and `provenance`. The content hash covers normalized title and summary. `card_id` is `card_` plus the first 24 hex characters of SHA-256 over `source:source_id`. The source identifiers are the numeric HN item and GitHub repository IDs, and `softwarerecs:<question-id>` for Stack Exchange. On-demand citations use `<card_id>#c0`. Preserve `#c0` and its historical quote when indexing a record whose content later changes. Add new chunk IDs for subsequent chunks. Keep all provider references when consolidating an idea across platforms.

Phase 3 owns final card normalization, applying license and attribution rules to publication, minimum card count and coverage, persistence, chunking, embeddings, indexing, filtering, reranking and retrieval evaluation.
