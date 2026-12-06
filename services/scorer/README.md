# Evidence-backed scorer CPU container

POST `/score` accepts rubric, idea, evidence[], profile and dimension. Returns score (0–5 half-step or null), confidence, evidence_ids, reason, rubric_version and model `scorer-lora@v1`. Outputs are validated through the shared DimensionScore schema plus half-step, evidence-membership and abstention constraints. Invalid generation retries once; then uses a configured hosted provider if available, otherwise abstains. Every fallback is logged. No clamping silently turns invalid scores into valid ones.

GET `/health` checks the process. GET `/ready` returns 200 only after the model has loaded; missing weights leave readiness 503. The model loads on startup, and CPU requests are serialized. The API's model identifier versions this scoring service; hosted fallback provenance is recorded in logs.

From repository root, after the pipeline completes:

```sh
docker build -f services/scorer/Dockerfile -t m10-scorer:local .
docker run -d --name m10-scorer -p 8001:8000 \
  -v "$PWD/jobs/finetune/models:/models:ro" \
  -e MODEL_PATH=/models/m10-rubric.gguf m10-scorer:local
curl --fail http://127.0.0.1:8001/health
curl --fail http://127.0.0.1:8001/ready
curl --fail http://127.0.0.1:8001/score -H 'Content-Type: application/json' \
  -d '{"rubric":"risk@v1","dimension":"risk","idea":{"title":"Campus room finder","description":"A small public room directory."},"evidence":[{"evidence_id":"card_0001#c0","source":"github","quote":"risk: low exposure with anonymous data","url":"https://github.com/"}],"profile":{"hours_per_week":8,"weeks_available":8,"team_size":1,"skills":["Python"],"goal":"portfolio"}}'
```

`docker compose --profile ml up --build scorer` provides an opt-in service (repository Postgres interpolation variables are still required). MODEL_THREADS controls CPU threads; MODEL_CHAT_FORMAT defaults to llama-3. A Qwen fallback must use chatml. MODEL_BACKEND=transformers with MODEL_PATH=/models/fused uses fused HF weights and requires a CPU torch/transformers derivative image. Hosted fallback reads the provider keys described in jobs/finetune/README.md. Token prices are required only to compute benchmark cost. Pass keys through the runtime environment.

Weights ship as **GitHub release assets** with a checksum. The F16 GGUF is about 2.47 GB and exceeds the [per-asset limit](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases). From the model directory, package it as 1 GiB parts:

```sh
shasum -a 256 m10-rubric.gguf > m10-rubric.gguf.sha256
split -b 1073741824 -a 2 m10-rubric.gguf m10-rubric.gguf.part-
```

After downloading the parts and checksum into the mounted model directory:

```sh
cat m10-rubric.gguf.part-* > m10-rubric.gguf
shasum -a 256 -c m10-rubric.gguf.sha256
```

Model files and release parts stay under the ignored model directory. The Docker build context excludes them.

Actual HTTP outputs, CPU/memory measurements and Kubernetes sizing rationale will be recorded in jobs/finetune/results/container_demo.md and this README after the model is exported and served. Do not treat synthetic evidence as externally verified facts or bypass M11's evidence gates.

## Image hardening and vulnerability scan

The image is a two-stage build. The builder stage compiles llama-cpp-python into a virtualenv. The runtime stage is a fresh `python:3.12-slim` pinned by digest, runs `apt-get upgrade -y`, installs only `libgomp1`, removes pip/setuptools/wheel and the bundled ensurepip wheels, copies in the finished virtualenv, and runs as non-root uid 10001. It has no compiler, git or curl. `MODEL_PATH`, the `/models` volume and the endpoints are unchanged. FastAPI is pinned to 0.165.2, which brings starlette past three HIGH advisories.

Scan command (Trivy 0.x container, vulnerability scanner only, run 2026-12-06):

```sh
trivy image --severity HIGH,CRITICAL --scanners vuln m10-scorer:local
# or, without a local install:
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:latest image --severity HIGH,CRITICAL --scanners vuln m10-scorer:local
```

| Image | HIGH | CRITICAL | Image size |
|---|---|---|---|
| Before (single-stage runtime, unpinned base, no apt upgrade) | 57 | 0 | 389 MB |
| After (this change) | 48 | 0 | about 370 MB |

Why 48 HIGHs remain:

- **47 are Debian 13 OS packages with no fixed version published** (util-linux family: bsdutils, mount, login, libblkid1, libmount1, libuuid1, libsmartcols1, liblastlog2-2; plus libsqlite3-0, libacl1, libncursesw6 and similar). `apt-get upgrade` already installs everything Debian has released. They are not reachable from the scorer, which does not call mount, login or the sqlite library, and the container runs non-root with no shell entry point. Re-scan when Debian ships fixes.
- **1 is setuptools 70.3.0 (CVE-2025-47273, fixed in 78.1.1).** `find` shows no setuptools in the final image. The finding comes from a base-image layer record. It is a scanner artefact of the layer history, not an installed package, and the path-traversal needs `PackageIndex`, which is never run here.

Smoke test with the m10 GGUF mounted: `/health` and `/ready` return 200, and a real captured scoring request returns the same score, confidence and citation as the old image. The minimal `curl` sample above can abstain (`score: null`) because its evidence does not support a score. That is expected and identical on both images.

## Reproducing Llama 3 GGUF conversion

MLX's native exporter can write legacy tokenizer metadata for Llama 3.2. The export step checks for BPE merges and tries the llama.cpp converter from the pinned llama-cpp-python source distribution when needed. Run these from the worktree root to prepare it. This isolated environment is for CPU conversion.

```sh
python3.12 -m venv jobs/finetune/models/converter/.venv
jobs/finetune/models/converter/.venv/bin/pip install \
  torch==2.15.0 transformers==5.26.0 gguf sentencepiece protobuf mistral-common
.venv/bin/pip download --no-deps -d jobs/finetune/models/converter llama-cpp-python==0.3.16
tar -xzf jobs/finetune/models/converter/llama_cpp_python-0.3.16.tar.gz -C jobs/finetune/models/converter
.venv/bin/python jobs/finetune/scripts/export_model.py --force
```

When the llama.cpp conversion environment is unavailable and Ollama is installed locally, export can also use its [local Safetensors import](https://docs.ollama.com/import). It starts a temporary loopback server with a separate cache inside the ignored model directory. The serving container still uses llama-cpp-python.

## Measured resources

Docker stats captured 4 samples during two actual scoring requests: peak **2587.6 MiB**, **7.93 CPU cores**. Kubernetes requests 3072 MiB / 4000m CPU and limits 3584 MiB / 8 CPU cores. Memory allowances are 15%/35% above the measured peak; CPU request is half observed peak rounded up, limit is full peak rounded up. This short serialized workload is a starting point, not a concurrent-load capacity study. Re-measure on the target architecture. Populate the scorer-model PVC from the release asset before deploying; publish/tag the image for a remote cluster. Raw samples are in container_stats.json.
