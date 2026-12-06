#!/usr/bin/env bash
# Run the CPU demo after pipeline.sh has selected and exported an adapter.
set -Eeuo pipefail
cd "$(dirname "$0")/../../.."
BASE=jobs/finetune
NAME=m10-scorer
PORT="${M10_DEMO_PORT:-8001}"
IMAGE=m10-scorer:local
trap 'printf "FAILED scorer demo at line %s\n" "$LINENO" >&2' ERR
test -f "$BASE/results/PIPELINE_DONE"
BACKEND=$(.venv/bin/python -c 'import json; print(json.load(open("jobs/finetune/results/export.json"))["backend"])')
if [[ "$BACKEND" != gguf ]]; then
    echo 'Expected a compatible GGUF. Follow the HF backend instructions in services/scorer/README.md.' >&2
    exit 1
fi
if ! docker image inspect "$IMAGE" > /dev/null 2>&1; then
    docker build -f services/scorer/Dockerfile -t "$IMAGE" .
fi
if ! docker container inspect "$NAME" >/dev/null 2>&1; then
    docker run -d --name "$NAME" -p "127.0.0.1:$PORT:8000" \
        -v "$PWD/$BASE/models:/models:ro" -e MODEL_PATH=/models/m10-rubric.gguf "$IMAGE"
else
    docker start "$NAME" >/dev/null
fi
for ((i=0; i<120; i++)); do
    if curl --silent --fail "http://127.0.0.1:$PORT/ready" >/dev/null; then
        .venv/bin/python "$BASE/scripts/container_demo.py" --url "http://127.0.0.1:$PORT" --container "$NAME"
        exit
    fi
    sleep 2
done
docker logs "$NAME" >&2
exit 1
