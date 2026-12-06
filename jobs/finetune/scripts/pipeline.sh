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
STEP=wait_for_existing_v1
if [[ -n "${M10_WAIT_FOR_V1_PID:-}" ]]; then
  stamp "WAIT for running v1 training process $M10_WAIT_FOR_V1_PID"
  while [[ ! -f "$BASE/adapters/llama1b/completed.json" ]] && kill -0 "$M10_WAIT_FOR_V1_PID" 2>/dev/null; do
    sleep 5
  done
fi
run train_1b bash "$BASE/scripts/train.sh"
run loss_1b "$PY" "$BASE/scripts/plot_loss.py" --log "$BASE/logs/train_1b.log" --name 1b
run select_v1 "$PY" "$BASE/scripts/select_checkpoint.py"
run dataset_ood "$PY" "$BASE/scripts/make_ood.py"
run tuned_1b "$PY" "$BASE/scripts/eval.py" --model "$MODEL" --adapter "$BASE/adapters/llama1b_v1_selected" --run-name tuned_1b
run base_1b_ood "$PY" "$BASE/scripts/eval.py" --model "$MODEL" --dataset eval/finetune_ood.jsonl --run-name base_1b_ood
run tuned_1b_ood "$PY" "$BASE/scripts/eval.py" --model "$MODEL" --adapter "$BASE/adapters/llama1b_v1_selected" --dataset eval/finetune_ood.jsonl --run-name tuned_1b_ood
if [[ "${M10_SKIP_V2:-0}" != 1 ]]; then
  run diverse_data "$PY" "$BASE/scripts/make_diverse.py"
  run train_1b_v2 bash "$BASE/scripts/train.sh" "$BASE/config/lora_v2.yaml"
  run loss_1b_v2 "$PY" "$BASE/scripts/plot_loss.py" --log "$BASE/logs/train_1b_v2.log" --name 1b_v2
  run tuned_1b_v2 "$PY" "$BASE/scripts/eval.py" --model "$MODEL" --adapter "$BASE/adapters/llama1b_v2" --run-name tuned_1b_v2
  run tuned_1b_v2_ood "$PY" "$BASE/scripts/eval.py" --model "$MODEL" --adapter "$BASE/adapters/llama1b_v2" --dataset eval/finetune_ood.jsonl --run-name tuned_1b_v2_ood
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
ood_base=json.loads((p/'base_1b_ood.json').read_text())
ood_tuned=json.loads((p/(best['run']+'_ood.json')).read_text())
summary=dict(ood_base_mae=ood_base['overall_mae'], ood_tuned_mae=ood_tuned['overall_mae'],
             completed_at=datetime.now(timezone.utc).isoformat(), best=best,
             base_mae=b['overall_mae'], tuned_mae=r['overall_mae'],
             json_valid_rate=r['json_valid_rate'], verdict_agreement=r['verdict_agreement'],
             export=json.loads((p/'export.json').read_text()))
(p/'PIPELINE_DONE').write_text(json.dumps(summary, indent=2)+'\n')
print(json.dumps(summary, indent=2))
PY
stamp 'PIPELINE DONE'
