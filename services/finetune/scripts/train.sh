#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
CONFIG="${1:-services/finetune/lora_config.yaml}"
FORCE="${2:-}"
.venv/bin/python services/finetune/scripts/train_runner.py --config "$CONFIG" ${FORCE:+"$FORCE"}
