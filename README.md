# idea-go-nogo

A multi-agent system that helps a student decide whether a project idea is worth building.

- **Discover** takes a student profile and proposes 3 to 5 cited ideas, each with a verdict.
- **Validate** takes one idea, gathers evidence, asks one clarifying question, asks for budget approval, scores six dimensions, and returns **GO / PIVOT / NO-GO / INSUFFICIENT_EVIDENCE** with a confidence and a STABLE or BORDERLINE flag. It also supports what-if and challenge.
- **Principle:** no language model ever outputs the verdict. Models produce evidence-backed scores. The verdict engine (M11) is plain, deterministic code.

The [Phase 4 delivery runbook](docs/phase4-platform.md) covers the integrated
stack, model prerequisites, registry delivery and evaluation. Use the
[screenshot checklist](docs/phase4-screenshots.md) to capture evidence for the report.

## Contents

1. [Repository map](#repository-map)
2. [Prerequisites](#prerequisites)
3. [Configure](#configure)
4. [Fake mode (UI and gateway only)](#fake-mode)
5. [Real mode with Compose](#real-mode-with-compose)
6. [Kubernetes (kind and Calico)](#kubernetes-kind-and-calico)
7. [Run the tests](#run-the-tests)
8. [Evaluation](#evaluation)
9. [Observability](#observability)
10. [Where the docs are](#where-the-docs-are)

## Repository map

| Module | What it is | Where |
| --- | --- | --- |
| M1, M2 | Gateway (FastAPI, auth, SSE), React UI, Postgres profiles, Redis cache | `services/gateway`, `services/ui` |
| M3 | Orchestrator state machines (Discover, Validate) | `services/orchestrator` |
| M4, M5 | Scouts and the tool layer (the only internet exit) | `services/scouts`, `services/tools` |
| M6, M6i | Knowledge base (pgvector hybrid search) and ingestion | `services/kb`, `jobs/ingestion` |
| M7, M8, M9, M12 | Niche analyst, idea debate, validators, critic and guardrails | `services/analyst`, `ideation`, `validators`, `critic` |
| M10 | Fine-tuned scorer (Llama 3.2 1B QLoRA, GGUF on CPU) | `jobs/finetune`, `services/scorer` |
| M11 | Deterministic verdict engine | `services/verdict` |
| M13 | AgenticOps: traces, replay, budgets, metrics, dashboard, eval harness | `services/agentops`, `jobs/evaluation` |
| M14 | Docker, Compose, kind, NetworkPolicy, GitHub Actions, Jenkins | `platform/`, `k8s/`, `Jenkinsfile` |

Shared schemas are in `shared/schemas/schemas/models.py`.

## Prerequisites

| Tool | Version | Needed for |
| --- | --- | --- |
| Git | any recent | everything |
| Python | 3.12 | tests, gateway in fake mode, evaluation |
| Node.js and npm | 22 (any current LTS) | UI development server and UI tests |
| Docker | Docker Desktop or Engine with Compose v2 | Compose stacks, images |
| kind, kubectl | kind 0.32, kubectl 1.35 or 1.36 | Kubernetes only |
| `gh` or `curl` | any | downloading the model release |

Real mode also needs about 3 GB of free memory for the scorer container and 2.5 GB of disk for the model file.

Create the Python environment once, from the repository root:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt -r services/orchestrator/requirements.txt -e shared/schemas
```

## Configure

```sh
cp .env.example .env
```

`.env` is ignored by Git. Edit it and replace `change-me-locally` and `replace-with-a-long-random-secret`, or let the repository script generate private values for you:

```sh
rm -f .env && python3 scripts/platform/dev-config.py
```

The script writes `.env` from `.env.example` with a random database password and JWT secret. It refuses to overwrite an existing file, so remove it first only if you want new values. Hosted-LLM and provider keys in `.env` are optional. The system runs without any of them. Never commit `.env`, keys or model weights.

## Fake mode

Fake mode runs the gateway and UI against a canned downstream. It returns the worked-example verdict and a scripted live event stream, so login, profile, validation, approval and verdict screens work without an orchestrator, scorer or knowledge base.

**Option A: everything in containers.**

```sh
export IMAGE_TAG=$(git rev-parse HEAD)
docker compose build gateway verdict ui
docker compose up -d --wait --no-build
python scripts/platform/smoke.py http://localhost:8080
```

Open <http://localhost:8080>. Stop it with `docker compose down`.

**Option B: development servers with hot reload.**

```sh
docker compose up -d postgres redis      # ports 5432 and 6379 must be free
set -a; . ./.env; set +a
FAKE_DOWNSTREAM=true UI_ORIGIN=http://localhost:5173 \
  python -m uvicorn services.gateway.src.main:app --reload --port 8000
```

In a second terminal:

```sh
cd services/ui
npm ci
npm run dev
```

Open the URL Vite prints (normally <http://localhost:5173>). The UI calls only the gateway at `http://localhost:8000`. In the UI image, set `API_BASE_URL` when starting the container. Its entrypoint writes `/config.js` at startup, so the gateway address can change without a rebuild.

Check the gateway directly: `curl localhost:8000/ready` returns `{"status":"ready","database":"ready","redis":"ready"}`.

## Real mode with Compose

Real mode replaces the canned downstream with the orchestrator, scouts and tools (M4 and M5), the scorer (M10), the verdict engine, and optionally the knowledge base (M6). It works without any hosted API key.

### 1. Get the M10 model (release m10-v1)

The scorer weights are not in Git. They ship as a GitHub release with two parts and a checksum file: <https://github.com/idea-go-nogo-team/idea-go-nogo/releases/tag/m10-v1>.

```sh
mkdir -p jobs/finetune/models && cd jobs/finetune/models
gh release download m10-v1 --repo idea-go-nogo-team/idea-go-nogo
# or, without gh:
#   B=https://github.com/idea-go-nogo-team/idea-go-nogo/releases/download/m10-v1
#   curl -LO $B/m10-rubric.gguf.part-aa -O $B/m10-rubric.gguf.part-ab -O $B/SHA256SUMS.txt
cat m10-rubric.gguf.part-* > m10-rubric.gguf
shasum -a 256 -c SHA256SUMS.txt          # Linux: sha256sum -c SHA256SUMS.txt
cd ../../..
```

All three lines of `SHA256SUMS.txt` should print `OK` (the joined file and both parts). The joined file must hash to:

```text
f4653a2497ecd5ed6e7ad32c576d0fcf45cad2e565f12e3d59874a4067d3d160  m10-rubric.gguf
```

If you delete the parts after joining, use `shasum -a 256 -c --ignore-missing SHA256SUMS.txt` to check only the joined file. Delete a bad download and fetch it again. The parts are the original file split at 1900 MiB.

### 2. Start the core stack

```sh
export IMAGE_TAG=$(git rev-parse HEAD)
export FAKE_DOWNSTREAM=false
export ORCHESTRATOR_URL=http://orchestrator:8000
export SCORER_MODELS_DIR=$PWD/jobs/finetune/models     # the directory that contains m10-rubric.gguf
docker compose --profile real --profile ml up -d --build --wait
```

This starts Postgres, Redis, verdict, gateway, UI, orchestrator, scouts, tools and the CPU scorer. Open <http://localhost:8080>, register, save a student profile, then try Validate and Discover. Validate asks for the audience and scope. An approval card appears if the planned steps exceed the base run allowance. Discover returns up to five cited ideas ranked by verdict and score. It returns fewer ideas when evidence is thin. The scorer abstains on a dimension when evidence is thin or its output is invalid.

Without a knowledge base, Validate uses scout evidence only. Step 3 adds the knowledge base. The first scorer request after start-up can take a while on CPU, so watch `docker compose logs -f scorer` until it reports ready.

Smoke check against the local gateway (add `--discover` for the Discover flow, `--require-actionable` to demand a GO or PIVOT):

```sh
python scripts/orchestration/smoke.py --url http://127.0.0.1:8080/api
```

### 3. Add the knowledge base (optional but recommended)

The KB is a separate Compose project with its own Postgres and pgvector. Its network is internal, so it is reachable only from other containers, not from your host. Start Postgres, load a snapshot, then start the KB. This example loads the tracked 130-card licensed subset (CC BY-SA 4.0), which is enough to try retrieval. The larger corpus is not in Git; see [docs/knowledge-base.md](docs/knowledge-base.md) for regenerating it.

```sh
export IMAGE_TAG=$(git rev-parse HEAD)
export KB_COMPOSE_DB_PASSWORD=$(openssl rand -hex 12)
export KB_COMPOSE_DATABASE_URL=postgresql://kb:$KB_COMPOSE_DB_PASSWORD@postgres:5432/kb
mkdir -p .cache/kb-acquisition && cp eval/retrieval/cc-by-sa-4.0.jsonl .cache/kb-acquisition/records.jsonl
export KB_ACQUISITION_DIR=$PWD/.cache/kb-acquisition

docker compose -p kb -f platform/kb/compose.yaml up -d --build postgres
docker compose -p kb -f platform/kb/compose.yaml run --rm ingestion
docker compose -p kb -f platform/kb/compose.yaml up -d kb
```

The ingestion run should finish with status `passed` and 130 active chunks. Attach the KB to the real-mode network under the name the orchestrator expects (`KB_URL` defaults to `http://kb:8000`), then recreate the orchestrator so it picks the KB up:

```sh
NET=$(docker inspect "$(docker compose ps -q gateway)" -f '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}}{{end}}')
docker network connect --alias kb "$NET" "$(docker compose -p kb -f platform/kb/compose.yaml ps -q kb)"
docker compose --profile real up -d --no-deps --force-recreate orchestrator
```

`NET` is the main stack's default network (named `<project>_default`). Check from the orchestrator: `docker compose exec orchestrator python -c "import urllib.request as u; print(u.urlopen('http://kb:8000/ready').status)"` should print 200.

### 4. Where the scorer runs

The CPU container works everywhere but is slow: the measured p95 was 102.5 seconds per request on the development laptop, so the orchestrator reserves a 308-second timeout with one retry. Set `SCORER_THREADS` to the number of CPU cores you give the container, `SCORER_CONCURRENCY` to limit parallel requests, and `SCORER_TIMEOUT_SECONDS` if your hardware differs. `config/orchestration.json` holds base and extension budgets, retry limits and timeouts.

On Apple Silicon you can use the native MLX scorer instead (p95 4.5 seconds). It needs a Python environment with `mlx-lm`, FastAPI and Uvicorn, plus the fused model directory from `jobs/finetune`:

```sh
export MLX_MODEL_DIR=/absolute/path/to/fused-model
python -m uvicorn scripts.orchestration.mlx_scorer:app --host 127.0.0.1 --port 18011
# second terminal, with the real-mode variables above
export SCORER_TIMEOUT_SECONDS=30
docker compose -f docker-compose.yml -f platform/orchestration/compose.mlx.yaml \
  --profile real up -d --build --wait
```

Internal service URLs are set by Compose. Override them for other deployments:

| Variable | Role |
| --- | --- |
| `SCOUTS_URL` | M4 evidence acquisition through M5 |
| `KB_URL` | M6 hybrid retrieval, card inventory, evidence lookup |
| `SCORER_URL` | M10 model judgment |
| `VERDICT_URL` | M11 verdict and what-if |

### 5. Stop

```sh
docker compose --profile real --profile ml down
docker compose -p kb -f platform/kb/compose.yaml down        # add -v to delete the KB data
```

## Kubernetes (kind and Calico)

The full runbook, with the rationale for each step, is [k8s/README.md](k8s/README.md). In short, from the repository root (needs kind, kubectl and Docker; check that host port 8081 is free):

```sh
kube=$PWD/.cache/idea-validator/kubeconfig
python scripts/platform/bootstrap-kind.py --kubeconfig "$kube"        # kind + Calico + ingress + metrics-server
python scripts/platform/dev-config.py --kubeconfig "$kube"            # creates the cluster Secrets from .env
export IMAGE_TAG=$(git rev-parse HEAD)
docker compose build gateway verdict ui
python scripts/platform/deploy.py --tag "$IMAGE_TAG" --kubeconfig "$kube"
python scripts/platform/smoke.py http://localhost:8081
python scripts/platform/check-network.py --kubeconfig "$kube"        # NetworkPolicy checks
```

The base deploy runs in fake mode. To run the real workload, load the scorer weights and the orchestrator image, then apply the orchestration manifests:

```sh
kubectl --kubeconfig "$kube" -n idea-validator create configmap orchestration-budgets \
  --from-file=config/orchestration.json --dry-run=client -o yaml | kubectl --kubeconfig "$kube" apply -f -
sed "s/set-commit-sha/$IMAGE_TAG/g" k8s/orchestration.yaml | kubectl --kubeconfig "$kube" apply -f -
kubectl --kubeconfig "$kube" -n idea-validator rollout status deploy/orchestrator
kubectl --kubeconfig "$kube" -n idea-validator set env deployment/gateway FAKE_DOWNSTREAM=false
```

Before this, build and `kind load docker-image` the `idea-orchestrator:$IMAGE_TAG` image, populate the scorer model volume from the m10-v1 release (see `k8s/scorer.yaml`), and, if you want the KB, follow the Kubernetes section of [docs/knowledge-base.md](docs/knowledge-base.md). The real workload's NetworkPolicy allows only the internal services. M5 keeps the only public egress. The nightly Jenkins Eval stage uses the deployed orchestrator image and a Job from `k8s/eval-job.yaml`. Jenkins setup is in the platform runbook.

## Run the tests

Run from the repository root with the virtualenv active and `PYTHONPATH=shared/schemas:.` set (CI installs the schemas package instead).

```sh
export PYTHONPATH=shared/schemas:.

# Orchestration (CI job: orchestration-tests)
pytest -q services/orchestrator services/agentops services/analyst services/critic services/ideation services/validators jobs/evaluation/tests
python -m jobs.evaluation.harness --behavior-only --output /tmp/orchestration-eval.json
scripts/check_eval.sh eval/results/behavior.json /tmp/orchestration-eval.json

# Verdict engine (verdict-tests) and gateway (gateway-tests)
pytest -q services/verdict shared
pytest -q services/gateway

# Scorer, scouts and tools
pytest -q services/scorer
pytest -q services/tools services/scouts

# Knowledge base and retrieval (needs: pip install -r services/kb/requirements.txt)
pytest -q services/kb jobs/ingestion eval/retrieval

# UI (ui-tests)
cd services/ui && npm ci && npm test && npm run lint && npm run build
```

Lint and types, as CI runs them for the orchestration code:

```sh
ruff check services/{orchestrator,agentops,analyst,critic,ideation,validators} jobs/evaluation scripts/orchestration
mypy services/{orchestrator,agentops,analyst,critic,ideation,validators} jobs/evaluation scripts/orchestration
```

## Evaluation

### Verdict tuning (no live services)

Reruns the verdict-configuration tuning from the saved 30-case captures in `eval/results/captures/`:

```sh
./scripts/rerun_tuning.sh
```

It rewrites `eval/labelled/tuning_results.md` and `eval/results/tuning.json`. The first lines of the report say whether draft or human labels were used.

### Human labels

Two reviewers fill `eiman_verdict` and `sulaim_verdict` in `eval/labelled/labelling_sheet.csv`, then resolve any difference in `final_verdict`. The rubric anchors and worked examples are in `rubrics/`. Prompt or rubric changes require a fresh evaluation.

### Live labelled evaluation

With the real stack running:

```sh
docker compose --profile real exec orchestrator \
  python -m jobs.evaluation.harness --url http://orchestrator:8000 --output /app/traces/eval/latest.json
docker compose --profile real exec orchestrator \
  python -m services.agentops.replay <run_id> --trace-dir /app/traces
scripts/check_eval.sh eval/results/baseline.json <new report>
```

### Retrieval benchmark (M6)

The benchmark scores lexical, vector and hybrid retrieval against human-reviewed queries on the 130-card licensed corpus and the full corpus. It needs the pinned MiniLM ONNX model (an x86-64 AVX2 build) and a loaded pgvector database, so it is easiest on an x86-64 Linux machine or in CI. The frozen gate is macro Recall@5 at least 0.60 and MRR at least 0.50. Full commands, the review procedure and the results are in [eval/retrieval/README.md](eval/retrieval/README.md) and [eval/retrieval/results.md](eval/retrieval/results.md). The licensed corpus checksum to expect is `4f299342f49288438b70a27ec5845b757ecc911cbee15346fcded36350085cb1`.

```sh
python -m jobs.ingestion snapshot eval/retrieval/cc-by-sa-4.0.jsonl --output .cache/eval-corpus.json --report .cache/eval-normalization.json
python -m services.kb.src.provision .cache/model
KB_DATABASE_URL=postgresql://... KB_MODEL_DIR=.cache/model \
  python -m eval.retrieval.benchmark --snapshot .cache/eval-corpus.json \
  --queries eval/retrieval/reviewed.json --output .cache/reviewed-results.json --gate
```

## Observability

The orchestrator exposes `/metrics` (Prometheus), `/dashboard`, `/drift`, `POST /trace`, `GET /runs/{id}/trace` and `POST /check`. It is not published on the host by default. Reach it from Compose with `docker compose exec orchestrator python -c ...`, or publish its port with a Compose override. In Kubernetes:

```sh
kubectl -n idea-validator port-forward service/orchestrator 18082:8000
# then open http://localhost:18082/dashboard and http://localhost:18082/metrics
```

## Where the docs are

| What | Where |
| --- | --- |
| Architecture decisions (ADRs) | [docs/decisions/](docs/decisions/) |
| AI usage log (required) | [docs/ai-usage-log.md](docs/ai-usage-log.md) |
| Progress notes per milestone | [docs/progress/](docs/progress/), latest [docs/progress/m3.md](docs/progress/m3.md) |
| Knowledge base and ingestion | [docs/knowledge-base.md](docs/knowledge-base.md) |
| Evidence acquisition (M4, M5) | [docs/acquisition.md](docs/acquisition.md) |
| Platform, kind and Jenkins runbook | [k8s/README.md](k8s/README.md), [docs/phase4-platform.md](docs/phase4-platform.md) |
| Real-mode continuation and screenshots | [docs/phase4-real-mode.md](docs/phase4-real-mode.md), [docs/phase4-screenshots.md](docs/phase4-screenshots.md) |
| Scorer container, release and image scan | [services/scorer/README.md](services/scorer/README.md) |
| Fine-tuning pipeline and results | [jobs/finetune/README.md](jobs/finetune/README.md) |
| Verdict tuning and labelled set | [eval/labelled/](eval/labelled/) |
