#!/bin/sh
set -eu

baseline=${1:-eval/results/baseline.json}
candidate=${2:-eval/results/latest.json}
python3 - "$baseline" "$candidate" <<'PY'
import json
from pathlib import Path
import sys

baseline, result = (json.loads(Path(name).read_text()) for name in sys.argv[1:])
failures = []
for behavior, required in baseline["behavior"].items():
    if required and not result["behavior"].get(behavior):
        failures.append(f"behavior check failed: {behavior}")
if baseline["mode"] == "live":
    if result["mode"] != "live" or result["cases"] != baseline["cases"]:
        failures.append("the live labelled set is incomplete")
    if result["live_scored_cases"] < baseline["live_scored_cases"]:
        failures.append("fewer labelled cases received a successful M10 response")
    if result["agreement"] < baseline["agreement"]:
        failures.append("verdict agreement fell below the baseline")
    if result["false_gos"] > baseline["false_gos"]:
        failures.append("false GO count exceeded the baseline")
if failures:
    raise SystemExit("\n".join(failures))
print("Evaluation met the baseline.")
PY
