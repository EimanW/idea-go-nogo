# idea-go-nogo

## Run the starter platform

Use the [platform runbook](k8s/README.md) to start the complete starter stack with
Compose, reproduce the kind deployment, or configure Jenkins delivery.

The [Phase 4 delivery runbook](docs/phase4-platform.md) covers the integrated
stack, model prerequisites, registry delivery and evaluation. Use the
[screenshot checklist](docs/phase4-screenshots.md) to capture evidence for the report.

## Run the gateway and web UI locally

The UI calls only the API gateway. Start the local Postgres and Redis services,
then run the gateway with the canned downstream enabled:

```sh
cp .env.example .env
docker compose up -d postgres redis
set -a
. ./.env
set +a
FAKE_DOWNSTREAM=true UI_ORIGIN=http://localhost:5173 \
  .venv/bin/python -m uvicorn services.gateway.src.main:app --reload --port 8000
```

In another terminal, start the Vite development server:

```sh
cd services/ui
npm ci
npm run dev
```

Open the URL Vite prints (normally `http://localhost:5173`). The local UI
runtime config points to `http://localhost:8000`; in the container, set
`API_BASE_URL` when starting the UI image. Its entrypoint writes `/config.js`
at container startup, so the gateway URL can be changed without rebuilding.

The fake downstream returns the worked-example verdict and a canned live event
stream, allowing the login, profile, validation, approval, and verdict flows to
be explored without an orchestrator.
## Real orchestration

Copy the local development settings with `python3 scripts/platform/dev-config.py`. With
Docker running and the M10 GGUF available, start the real stack from the repo root.

```sh
export FAKE_DOWNSTREAM=false
export ORCHESTRATOR_URL=http://orchestrator:8000
export SCORER_MODELS_DIR=/absolute/path/to/directory-containing-m10-rubric.gguf
docker compose --profile real --profile ml up -d --build --wait
```

Open the UI on port 8080 by default, register, and save a student profile. Validate asks
for the first audience and scope. An approval card appears if the planned steps exceed
the base run allowance. Discover uses KB trends and returns up to five cited ideas
ranked by their verdict and score. Fewer ideas are returned when there is insufficient
evidence. The Compose real profile includes M4 and M5. Set `KB_URL` to a reachable
deployment of the M6 API. With KB unavailable, Validate uses the scouts and Discover
uses scout evidence when it can find enough distinct proposals. The scorer can abstain
when the retrieved evidence is thin or its response is invalid. Real mode works
without any hosted API key.

`config/orchestration.json` sets base and extension budgets, retry limits, and timeouts.
`SCORER_CONCURRENCY` limits outstanding scorer requests and `SCORER_TIMEOUT_SECONDS`
overrides the measured HTTP timeout when hardware differs. Set `SCORER_THREADS` to the
number of CPU cores assigned to the scorer container. The following internal URLs are
set through Compose or the deployment environment.

| Variable | Internal role |
| --- | --- |
| `SCOUTS_URL` | M4 evidence acquisition via M5 |
| `KB_URL` | M6 hybrid retrieval, card inventory and evidence lookup |
| `SCORER_URL` | Local M10 model judgment |
| `VERDICT_URL` | Deterministic M11 verdict and what-if |

Run a smoke check using the local gateway. Set `--discover` for the Discover flow.
`--require-actionable` requires a GO or PIVOT from Validate.

```sh
python scripts/orchestration/smoke.py --url http://127.0.0.1:8080/api
docker compose --profile real exec orchestrator \
  python -m services.agentops.replay <run_id> --trace-dir /app/traces
docker compose --profile real exec orchestrator \
  python -m jobs.evaluation.harness --url http://orchestrator:8000 --output /app/traces/eval/latest.json
```

### Local Apple Silicon scorer

The CPU benchmark on the development machine used eight GGUF threads and two
concurrent HTTP requests. The measured p95 was 102.512 seconds, so the CPU
configuration reserves a 308-second timeout with one retry. Native MLX with the same
fused adapter measured 4.516 seconds p95 across six compact-citation calls. The local
override uses native MLX for the evaluation with a 30-second timeout.

Use the M10 environment that has `mlx-lm`, FastAPI and Uvicorn installed. The adapter
preserves M10 validation, retry and abstention behavior.

```sh
export MLX_MODEL_DIR=/absolute/path/to/fused-model
python -m uvicorn scripts.orchestration.mlx_scorer:app --host 127.0.0.1 --port 18011
# In a second terminal with the real-mode variables above
export SCORER_TIMEOUT_SECONDS=30
docker compose -f docker-compose.yml -f platform/orchestration/compose.mlx.yaml \
  --profile real up -d --build --wait
```

The internal orchestrator exposes `/metrics`, `/dashboard`, `/drift`, `POST /trace`,
`GET /runs/{id}/trace` and `POST /check`. In Kubernetes, inspect the dashboard via
`kubectl -n idea-validator port-forward service/orchestrator 18082:8000`.

### Cluster deployment

Deploy the existing platform and acquisition overlays, and provision the M10 weights and
optional M6 service. Build and load `idea-orchestrator:$IMAGE_TAG` into the cluster.
Mount the versioned run budget and apply the real-mode workload.

```sh
kubectl -n idea-validator create configmap orchestration-budgets \
  --from-file=config/orchestration.json --dry-run=client -o yaml | kubectl apply -f -
sed "s/set-commit-sha/$IMAGE_TAG/g" k8s/orchestration.yaml | kubectl apply -f -
kubectl -n idea-validator rollout status deploy/orchestrator
kubectl -n idea-validator set env deployment/gateway FAKE_DOWNSTREAM=false
```

The existing base deploy stays in fake mode. The opt-in real workload restricts its
network policy to the internal services. Acquisition retains M5's existing policy for
public egress. The nightly Jenkins Eval stage uses the deployed orchestrator image
and a new Job from `k8s/eval-job.yaml`. To run it manually, substitute the loaded image
tag and use `kubectl create` so each Job has its own name.

Fill the independent reviewer columns in `eval/labelled/labelling_sheet.csv`, then
resolve differences in `final_verdict`. The harness uses the draft label until that
column is present and shows the source of every label in its report. Compare reports
with `scripts/check_eval.sh`. Prompt or rubric changes require a fresh evaluation.
