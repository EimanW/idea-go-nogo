#!/usr/bin/env bash
# Run from any working directory. Individual Python stages validate cached outputs.
set -Eeuo pipefail
cd "$(dirname "$0")/../../.."
BASE=jobs/finetune
PY="$PWD/.venv/bin/python"
export PYTHONUNBUFFERED=1 HF_HUB_DISABLE_PROGRESS_BARS=1 HF_HUB_DISABLE_XET=1
STEP=initialization
trap 'rc=$?; printf "[%s] FAILED step=%s exit=%s\n" "$(date -u +%FT%TZ)" "$STEP" "$rc"; exit "$rc"' ERR
stamp() { printf '[%s] %s\n' "$(date -u +%FT%TZ)" "$*"; }
run() {
  STEP="$1"; shift
  stamp "START $STEP"
  "$@" 2>&1 | tee -a "$BASE/logs/$STEP.log"
  stamp "DONE $STEP"
}
mkdir -p "$BASE/logs" "$BASE/results" "$BASE/models"
stamp "PIPELINE START pid=$$"
run dataset "$PY" "$BASE/scripts/make_dataset.py"
# Download the requested model; only a gated/auth failure triggers the authorized fallback.
run hosted_drafts "$PY" "$BASE/scripts/draft_hosted.py"
run model_download "$PY" "$BASE/scripts/prepare_model.py"
MODEL=$("$PY" -c 'import json; print(json.load(open("jobs/finetune/results/model_selection.json"))["model"])')
run base_1b "$PY" "$BASE/scripts/eval.py" --model "$MODEL" --run-name base_1b
run train_1b bash "$BASE/scripts/train.sh"
run loss_1b "$PY" "$BASE/scripts/plot_loss.py" --log "$BASE/logs/train_1b.log" --name 1b
run tuned_1b "$PY" "$BASE/scripts/eval.py" --model "$MODEL" --adapter "$BASE/adapters/llama1b" --run-name tuned_1b
STEP=improvement_decision
NEEDS=$("$PY" - <<'PY'
import json
from pathlib import Path
import yaml
p=Path('jobs/finetune')
b=json.loads((p/'results/base_1b.json').read_text())
t=json.loads((p/'results/tuned_1b.json').read_text())
need=t['overall_mae'] > .8*b['overall_mae'] or t['schema_valid_rate'] < .9
if need:
 c=yaml.safe_load((p/'config/lora.yaml').read_text())
 c.update(iters=1000, learning_rate=5e-5, adapter_path='jobs/finetune/adapters/llama1b_v2')
 (p/'config/lora_v2.yaml').write_text(yaml.safe_dump(c, sort_keys=False))
print('yes' if need else 'no')
PY
)
if [[ "$NEEDS" == yes ]]; then
  run train_1b_v2 bash "$BASE/scripts/train.sh" "$BASE/config/lora_v2.yaml"
  run loss_1b_v2 "$PY" "$BASE/scripts/plot_loss.py" --log "$BASE/logs/train_1b_v2.log" --name 1b_v2
  run tuned_1b_v2 "$PY" "$BASE/scripts/eval.py" --model "$MODEL" --adapter "$BASE/adapters/llama1b_v2" --run-name tuned_1b_v2
fi
run hosted_eval "$PY" "$BASE/scripts/eval.py" --hosted --run-name hosted
run report "$PY" "$BASE/scripts/report.py"
STEP=best_adapter
"$PY" - <<'PY'
import json
from pathlib import Path
p=Path('jobs/finetune/results')
best=json.loads((p/'best_model.json').read_text())
(p/'best_adapter.txt').write_text(best['adapter']+'\n')
PY
run export "$PY" "$BASE/scripts/export_model.py"
STEP=completion
"$PY" - <<'PY'
import json
from datetime import datetime, timezone
from pathlib import Path
p=Path('jobs/finetune/results')
best=json.loads((p/'best_model.json').read_text())
r=json.loads((p/(best['run']+'.json')).read_text())
b=json.loads((p/'base_1b.json').read_text())
summary=dict(completed_at=datetime.now(timezone.utc).isoformat(), best=best,
             base_mae=b['overall_mae'], tuned_mae=r['overall_mae'],
             json_valid_rate=r['json_valid_rate'], verdict_agreement=r['verdict_agreement'],
             export=json.loads((p/'export.json').read_text()))
(p/'PIPELINE_DONE').write_text(json.dumps(summary, indent=2)+'\n')
print(json.dumps(summary, indent=2))
PY
stamp 'PIPELINE DONE'
