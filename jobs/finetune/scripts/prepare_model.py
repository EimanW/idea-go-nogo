"""Download primary model, falling back only when access is gated."""

import json
from pathlib import Path

import yaml
from huggingface_hub import snapshot_download
from huggingface_hub.errors import GatedRepoError, HfHubHTTPError

BASE = Path(__file__).resolve().parents[1]
PRIMARY = "mlx-community/Llama-3.2-1B-Instruct-4bit"
FALLBACK = "mlx-community/Qwen2.5-1.5B-Instruct-4bit"


def main():
    selection = BASE / "results/model_selection.json"
    model = (
        json.loads(selection.read_text())["model"] if selection.exists() else PRIMARY
    )
    reason = "Primary requested Llama 1B"
    try:
        snapshot_download(model)
    except (GatedRepoError, HfHubHTTPError) as exc:
        if model != PRIMARY or (
            not isinstance(exc, GatedRepoError)
            and getattr(exc.response, "status_code", None) not in (401, 403)
        ):
            raise
        model = FALLBACK
        reason = (
            "Primary download gated or unauthorized; user-authorized Qwen 1.5B fallback"
        )
        print(reason, flush=True)
        snapshot_download(model)
    config_path = BASE / "config/lora.yaml"
    config = yaml.safe_load(config_path.read_text())
    config["model"] = model
    config_path.write_text(yaml.safe_dump(config, sort_keys=False))
    selection.write_text(
        json.dumps({"model": model, "reason": reason}, indent=2) + "\n"
    )
    print("MODEL READY: " + model, flush=True)


if __name__ == "__main__":
    main()
