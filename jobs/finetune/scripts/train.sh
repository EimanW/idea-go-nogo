#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
CONFIG="${1:-jobs/finetune/config/lora.yaml}"
FORCE="${2:-}"
.venv/bin/python jobs/finetune/scripts/train_runner.py --config "$CONFIG" ${FORCE:+"$FORCE"}
