#!/bin/sh
# One-command rerun of verdict tuning from the saved captures. No live services needed.
# Reads human labels from eval/labelled/labelling_sheet.csv when filled, else draft labels.
set -eu
cd "$(dirname "$0")/.."
export PYTHONPATH=shared/schemas
C=eval/results/captures
.venv/bin/python -m jobs.evaluation.verdict_tuning "$C/observations.json" \
  --baseline-config "$C/baseline-config.yaml" --previous-report "$C/previous-report.json" \
  --selected-config "$C/selected-config.yaml"
