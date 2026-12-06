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

Weights ship as **GitHub release assets** (release `m10-v1`: <https://github.com/idea-go-nogo-team/idea-go-nogo/releases/tag/m10-v1>). The F16 GGUF is about 2.47 GB and exceeds the [per-asset limit](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases), so the release holds two parts and a checksum file: `m10-rubric.gguf.part-aa`, `m10-rubric.gguf.part-ab` and `SHA256SUMS.txt`. The parts are the original file split at 1900 MiB. To publish a new release, run this from the model directory:

```sh
split -b 1900m -a 2 m10-rubric.gguf m10-rubric.gguf.part-
shasum -a 256 m10-rubric.gguf m10-rubric.gguf.part-* > SHA256SUMS.txt
```

To use a release, download the parts and `SHA256SUMS.txt` into the mounted model directory, join them and verify:

```sh
gh release download m10-v1 --repo idea-go-nogo-team/idea-go-nogo
cat m10-rubric.gguf.part-* > m10-rubric.gguf
shasum -a 256 -c SHA256SUMS.txt        # Linux: sha256sum -c SHA256SUMS.txt
```

All three entries should print `OK`. The joined file's SHA-256 is `f4653a2497ecd5ed6e7ad32c576d0fcf45cad2e565f12e3d59874a4067d3d160`. Once the parts are deleted, `shasum -a 256 -c --ignore-missing SHA256SUMS.txt` checks only the joined file.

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

- **47 are Debian 13.8 OS packages with no upstream fix.** For 46 of them Trivy reports status `affected`, meaning no fixed version is published. One (`fix_deferred`) has a fix that Debian has deferred. `apt-get upgrade -y` already installs everything Debian has released, so there is nothing to upgrade to. The packages are the util-linux family, sqlite, ncurses, systemd and udev libraries, perl-base and libacl1. The scorer does not call mount, login, sqlite or perl, and the container runs non-root with no shell entry point. Re-scan when Debian ships fixes.
- **1 is setuptools 70.3.0 (CVE-2025-47273, fixed in 78.1.1).** `find` shows no setuptools in the final image. The finding comes from a base-image layer record, so it is a scanner artefact and not an installed package. The path traversal also needs `PackageIndex`, which is never run here.

Full list of the remaining HIGH findings (scan of `m10-scorer:after2`, Trivy vulnerability scanner, Debian 13.8, 6 December 2026):

| Package | CVE | Installed | Status |
| --- | --- | --- | --- |
| bsdutils | CVE-2026-76642 | 1:2.41.5-0+deb13u1 | no upstream fix published |
| bsdutils | CVE-2026-78408 | 1:2.41.5-0+deb13u1 | no upstream fix published |
| bsdutils | CVE-2026-78409 | 1:2.41.5-0+deb13u1 | no upstream fix published |
| bsdutils | CVE-2026-78410 | 1:2.41.5-0+deb13u1 | no upstream fix published |
| libacl1 | CVE-2026-54369 | 2.3.2-2+b1 | no upstream fix published |
| libblkid1 | CVE-2026-76642 | 2.41.5-0+deb13u1 | no upstream fix published |
| libblkid1 | CVE-2026-78408 | 2.41.5-0+deb13u1 | no upstream fix published |
| libblkid1 | CVE-2026-78409 | 2.41.5-0+deb13u1 | no upstream fix published |
| libblkid1 | CVE-2026-78410 | 2.41.5-0+deb13u1 | no upstream fix published |
| liblastlog2-2 | CVE-2026-76642 | 2.41.5-0+deb13u1 | no upstream fix published |
| liblastlog2-2 | CVE-2026-78408 | 2.41.5-0+deb13u1 | no upstream fix published |
| liblastlog2-2 | CVE-2026-78409 | 2.41.5-0+deb13u1 | no upstream fix published |
| liblastlog2-2 | CVE-2026-78410 | 2.41.5-0+deb13u1 | no upstream fix published |
| libmount1 | CVE-2026-76642 | 2.41.5-0+deb13u1 | no upstream fix published |
| libmount1 | CVE-2026-78408 | 2.41.5-0+deb13u1 | no upstream fix published |
| libmount1 | CVE-2026-78409 | 2.41.5-0+deb13u1 | no upstream fix published |
| libmount1 | CVE-2026-78410 | 2.41.5-0+deb13u1 | no upstream fix published |
| libncursesw6 | CVE-2025-69720 | 6.5+20250216-2 | no upstream fix published |
| libsmartcols1 | CVE-2026-76642 | 2.41.5-0+deb13u1 | no upstream fix published |
| libsmartcols1 | CVE-2026-78408 | 2.41.5-0+deb13u1 | no upstream fix published |
| libsmartcols1 | CVE-2026-78409 | 2.41.5-0+deb13u1 | no upstream fix published |
| libsmartcols1 | CVE-2026-78410 | 2.41.5-0+deb13u1 | no upstream fix published |
| libsqlite3-0 | CVE-2026-119373 | 3.46.1-7+deb13u2 | no upstream fix published |
| libsqlite3-0 | CVE-2026-119374 | 3.46.1-7+deb13u2 | no upstream fix published |
| libsqlite3-0 | CVE-2026-119379 | 3.46.1-7+deb13u2 | no upstream fix published |
| libsystemd0 | CVE-2026-16742 | 257.13-1~deb13u1 | no upstream fix published |
| libtinfo6 | CVE-2025-69720 | 6.5+20250216-2 | no upstream fix published |
| libudev1 | CVE-2026-16742 | 257.13-1~deb13u1 | no upstream fix published |
| libuuid1 | CVE-2026-76642 | 2.41.5-0+deb13u1 | no upstream fix published |
| libuuid1 | CVE-2026-78408 | 2.41.5-0+deb13u1 | no upstream fix published |
| libuuid1 | CVE-2026-78409 | 2.41.5-0+deb13u1 | no upstream fix published |
| libuuid1 | CVE-2026-78410 | 2.41.5-0+deb13u1 | no upstream fix published |
| login | CVE-2026-76642 | 1:4.16.0-2+really2.41.5-0+deb13u1 | no upstream fix published |
| login | CVE-2026-78408 | 1:4.16.0-2+really2.41.5-0+deb13u1 | no upstream fix published |
| login | CVE-2026-78409 | 1:4.16.0-2+really2.41.5-0+deb13u1 | no upstream fix published |
| login | CVE-2026-78410 | 1:4.16.0-2+really2.41.5-0+deb13u1 | no upstream fix published |
| mount | CVE-2026-76642 | 2.41.5-0+deb13u1 | no upstream fix published |
| mount | CVE-2026-78408 | 2.41.5-0+deb13u1 | no upstream fix published |
| mount | CVE-2026-78409 | 2.41.5-0+deb13u1 | no upstream fix published |
| mount | CVE-2026-78410 | 2.41.5-0+deb13u1 | no upstream fix published |
| ncurses-base | CVE-2025-69720 | 6.5+20250216-2 | no upstream fix published |
| ncurses-bin | CVE-2025-69720 | 6.5+20250216-2 | no upstream fix published |
| perl-base | CVE-2026-9538 | 5.40.1-6+deb13u1 | no upstream fix; Debian deferred the fix |
| setuptools | CVE-2025-47273 | 70.3.0 | fix exists (78.1.1) but package is not in the final image |
| util-linux | CVE-2026-76642 | 2.41.5-0+deb13u1 | no upstream fix published |
| util-linux | CVE-2026-78408 | 2.41.5-0+deb13u1 | no upstream fix published |
| util-linux | CVE-2026-78409 | 2.41.5-0+deb13u1 | no upstream fix published |
| util-linux | CVE-2026-78410 | 2.41.5-0+deb13u1 | no upstream fix published |

Raw reports are committed for review: [security/trivy-before.json](security/trivy-before.json) (57 HIGH, old image) and [security/trivy-after.json](security/trivy-after.json) (48 HIGH, this image).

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
