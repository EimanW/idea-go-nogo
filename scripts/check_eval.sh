#!/bin/sh
set -eu

baseline=${1:-eval/results/baseline.json}
candidate=${2:-eval/results/latest.json}
exec python3 -m jobs.evaluation.check_report "$baseline" "$candidate"
