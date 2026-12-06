# idea-go-nogo

## Run the starter platform

Use the [platform runbook](k8s/README.md) to start the complete starter stack with
Compose, reproduce the kind deployment, or configure Jenkins delivery.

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