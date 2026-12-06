# Phase 4 delivery and verification

The local candidate is reconciled onto `origin/dev` `d0471658a4ff2d3a21a8a728d4d329f507f1d428` (including PR #18). The earlier candidate delivery builds (#2–#4) were verified at base `0631e190836b923c6a24d65e332098281dfab236`, and the earlier local integration branch at `815f45fe13cd79ad90506b70339afb9f1ca213cc`, its test namespace `idea-validator-phase4`, and its Jenkins build history remain the historical reference.

## Topology and storage

The final candidate uses the existing Calico-enabled kind cluster and local registry at `127.0.0.1:5014`. Its test namespace is `idea-validator-final`, its Ingress host is `final.phase4.localhost` on port 8081, and its isolated Jenkins controller listens on `127.0.0.1:18085` when started. The namespace owns separate PostgreSQL, acquisition, orchestration trace and scorer-model claims. Database roles for the application, KB reader and KB writer are separate. Gateway Alembic and KB schema migrations remain independent.

M7, M8, M9, M12 and M13 run in the M3 orchestrator container. Real orchestration calls Scouts, KB, M10 and M11 via private HTTP. Only M5 has external TCP/443 egress. Kubernetes uses a writable trace claim for M3/M13. Its single-replica `Recreate` strategy and Gateway's fake-mode smoke are appropriate for this local test topology. Scheduled acquisition and ingestion are suspended so an operator can bound provider use. The evaluation template is also suspended and is invoked by Jenkins.

The full KB is restored from a read-only dump of the verified `kb` schema. Bootstrap checks acquisition, corpus and MiniLM files against `docs/kb-corpus-manifest.json` and validates storage after restore. The expected inventory is 2,401 cards, 2,471 linked source rows, 3,196 active chunks and 3,185 cached embeddings with HNSW and pgvector. Reuse the final Phase 3 retrieval receipts in `eval/retrieval/results.md`. PR #18 also committed `eval/results/full-kb-coverage.json` (`snapshot_sha256: cfb2d4b88dad741671ab3ae083302106dab62602c4a96b1bc7807e09384026da`, 2,540 cards and 3,272 active chunks from a fresh collection run where the original local exports were absent). Treat that 2,540-card snapshot strictly as a separate ingestion run—it is not deployed in `idea-validator-final` and was not the corpus measured by the pinned Phase 3 retrieval benchmarks.

## Local delivery

From the candidate worktree, set `IDEA_KUBECONFIG` to the existing kind credential. Use Python 3.12 with PyYAML and the running local registry. To start from scratch, create the registry/relay with `platform/phase4/registry.ps1`, build and scan the images, then run `python scripts/platform/phase4-images.py publish` before bootstrap. When using the unchanged historical PostgreSQL digest, copy its verified image manifest into `phase4-evidence/images.json` for bootstrap. The registry tag on a local uncommitted snapshot includes the base commit SHA and a patch SHA-256 suffix. Committed delivery uses the full commit SHA alone.

```powershell
$verified = (Resolve-Path '..\idea-go-nogo').Path
$env:IDEA_KUBECONFIG = Join-Path $verified '.cache/sulaim/kubeconfig'
python scripts/platform/phase4_deploy.py render
python scripts/platform/phase4_deploy.py bootstrap
python scripts/platform/phase4-corpus.py seed $verified
& .\platform\phase4\jenkins\start.ps1 -Revision (git rev-parse HEAD)
docker exec idea-final-jenkins python3 /phase4-setup/verify.py
docker exec idea-final-jenkins python3 /phase4-setup/verify.py --mode behavior
```

The isolated controller uses a read-only Git bundle and hashed patch, with a namespace-scoped Kubernetes credential. The local pipeline checks out the base, verifies the patch, stages it in the disposable workspace, and records the tree before running quality checks. The repository's publication index stays untouched. Docker scanning gates registry publication, and Kubernetes pulls by recorded manifest digest. Rollback exercises a separate verdict canary and verifies its prior digest and Ingress smoke. Historical build #2 succeeded at `c3d76347c00894c0c5634bdf2b1c675b7186082f`. Historical #3 intentionally failed on a missing image and restored the previous Ready digest. Old controller evidence is in the overnight worktree. Candidate evidence is under `.cache/phase4/jenkins-records/` and `phase4-evidence/`.

For the SCM delivery path, configure the project Jenkins job to use the root Jenkinsfile from reviewed `dev` and the `idea-platform` agent. Supply read-only repository authentication, Docker and the scoped `idea-kind-kubeconfig` file credential. Configure the agent's Trivy cache, kind Ingress access and local registry reachability. The root Jenkinsfile polls SCM every two minutes and defines nightly evaluation at 02:00 Asia/Karachi with Jenkins' hashed minute. Validate the actual checkout, delivery and timer records on that authorized job. The pinned controller has manual triggers.

## Model and real-workflow prerequisites

The [real-mode continuation](phase4-real-mode.md) specifies the approved GGUF receipt, strict scorer image gate, local installation, real HTTP smoke and final label handoff. Build M10 independently with the `--scorer` scope. A failed scorer scan blocks its publication. The normal delivery path excludes M10 and refuses to overwrite a Gateway configured for real mode. Use a distinct reviewed rollout for a running real-mode environment.

Offline behavior mode runs the packaged harness and stored behavior baseline. The revised live wrapper requires independently finalized labels for the complete cohort. It evaluates both the saved predictions and the new run against those same labels. The historical draft baseline, with 30 cases and 30% agreement, keeps its original provenance.

## Compose

Use a separate Compose project and an ignored environment file containing dedicated PostgreSQL, JWT and KB role credentials. Set `KB_READER_URL` and `KB_WRITER_URL` with the respective role and the hostname `postgres`. The overlay provisions those roles during new database initialization. Set `KB_ACQUISITION_DIR` to a previously verified export for bounded first-time ingestion. The real profile adds the orchestrator; the ml profile adds M10 and needs the approved host model directory.

```powershell
$compose = @('--project-name','idea-final','--env-file','.cache/phase4/compose.env',
             '-f','docker-compose.yml','-f','compose.phase4.yaml')
docker compose @compose --profile real --profile ml --profile jobs config --services
docker compose @compose up -d --build postgres redis
docker compose @compose build kb
docker compose @compose --profile jobs run --rm ingestion
docker compose @compose up -d --build
python scripts/platform/smoke.py http://127.0.0.1:18084
```

Set `PHASE4_UI_PORT` to a free loopback port if the historical Compose demo remains on 18084. The starter smoke validates UI through Gateway, authentication, persisted profile and fake Discover SSE with approval. Read the separate outcome and capture status in the Phase 4 evidence manifest.

## Candidate measurements and schedule verification

The candidate run `delivery-03` finished at 15:07 PKT with runner exit 0. Its live evaluation preflight separately returned exit 1. Candidate Jenkins build #2 delivered eight scanned images, #3 recovered the isolated verdict canary, and #4 ran the behavior Job. All 16 application network probes matched their policy and the separate ingestion Job probe also denied external TCP/443. M5 performed non-cached reads from HN, GitHub and Stack Exchange. A bounded collection Job wrote 12 records, four per source. Its checkpoint repeat kept the same 12 records and made no new successful collection pages. Live scheduled ingestion was demonstrated in the overnight run. The final candidate reused the full index and checked its ingestion template and network policy.

| Workload | Observed CPU / memory | Request CPU / memory | Limit CPU / memory |
| --- | --- | --- | --- |
| Gateway | 6m / 78 MiB | 100m / 128 MiB | 500m / 384 MiB |
| KB | 6m / 177 MiB | 100m / 192 MiB | 1 CPU / 300 MiB |
| Orchestrator | 5m / 47 MiB | 100m / 128 MiB | 1 CPU / 512 MiB |
| PostgreSQL | 47m / 77 MiB | 100m / 128 MiB | 500m / 384 MiB |
| Redis | 14m / 7 MiB | 25m / 32 MiB | 200m / 128 MiB |
| Scouts | 6m / 43 MiB | 50m / 96 MiB | 500m / 192 MiB |
| Tools | 9m / 53 MiB | 50m / 96 MiB | 500m / 192 MiB |
| UI | 1m / 10 MiB | 25m / 32 MiB | 150m / 96 MiB |
| Verdict | 5m / 39 MiB | 50m / 64 MiB | 300m / 192 MiB |

The full KB was the closest to its memory request, with 15 MiB of headroom in the sample. Retaining 192 MiB covers the observed model and indexed workload. The orchestrator request covers its measured memory plus room for in-process agents. PostgreSQL, Redis, UI and other services retain headroom for requests and provider bursts. These samples cover local smoke, KB reads and bounded collection. Full real-mode contention and autoscaler behavior need measurement after the model is ready. The one kind node measured 1,171m and 3,393 MiB. Gateway HPA reported 9% CPU against 65% with one of up to three replicas. The PostgreSQL, acquisition and trace claims were Bound. The scorer-model claim remained Pending while the scorer was excluded.

The candidate's local SCM Jenkinsfile and manual Jenkinsfile passed the declarative validator. The manual controller's #5 build verified that the live evaluation stage exits when the scorer prerequisite is missing. SCM polling and timer-triggered live evaluation still require the configured owner job and approved model.
