# M10 CPU rubric service

Train on macOS using MLX, fuse/export the best adapter, then serve the GGUF on CPU. The container uses the exact training system prompt imported from the benchmark core. It validates all six dimensions, clamps scores to 1–5, rounds half-up to 0.5, retries malformed generation once, and returns HTTP 422 if both attempts fail. This experimental output has no verified evidence ids and must not be passed directly to production M11 as evidence-backed scores.

From the repository root:

```sh
docker build -f services/rubric-model/Dockerfile -t m10-rubric:local .
docker run -d --name m10-rubric -p 8001:8000 \
  -v "$PWD/services/finetune/models:/models:ro" \
  -e MODEL_PATH=/models/m10-rubric.gguf m10-rubric:local
curl --fail http://127.0.0.1:8001/health
curl --fail http://127.0.0.1:8001/score -H 'Content-Type: application/json' \
  -d '{"title":"Campus study planner","description":"Students complained in Reddit threads; three established alternatives exist; focuses on a specific campus niche; one feature uses only a public API; uses anonymous public data only; practices testing and deployment.","profile":{"skills":["Python"],"hours_per_week":12,"weeks_available":8,"team_size":2,"goal":"portfolio"}}'
```

Or use `docker compose --profile ml up --build rubric-model` with the repository's required Postgres environment variables supplied. The `ml` profile leaves default compose startup unchanged. Weights are mounted read-only and never included in the image. `/health` checks the process; `/ready` checks that the configured model path exists (model loading remains lazy). CPU generation is serialized to bound memory use.

Tests without a model: `.venv/bin/python -m pytest services/rubric-model/tests` (requires FastAPI and pytest). Set MODEL_THREADS for CPU thread count. The app also supports MODEL_BACKEND=transformers with MODEL_PATH pointing to the exported HF directory; that fallback needs CPU torch and transformers installed in a derivative image.
