"""Training completion receipts prevent confusing checkpoints with finished runs."""

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path

import yaml


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--force", action="store_true")
    args = p.parse_args()
    path = Path(args.config)
    config = yaml.safe_load(path.read_text())
    output = Path(config["adapter_path"])
    receipt = output / "completed.json"
    weights = output / "adapters.safetensors"
    digest = hashlib.sha256(
        path.read_bytes()
        + b"".join(
            (Path(config["data"]) / f"{s}.jsonl").read_bytes()
            for s in ("train", "valid")
        )
    ).hexdigest()
    if not args.force and receipt.exists() and weights.exists():
        old = json.loads(receipt.read_text())
        if (
            old["input_sha256"] == digest
            and old["adapter_sha256"]
            == hashlib.sha256(weights.read_bytes()).hexdigest()
        ):
            print("Completed adapter valid; skipped", flush=True)
            return
        raise SystemExit("Existing run differs; choose new adapter path or --force")
    started = time.monotonic()
    for attempt in range(3):
        outcome = subprocess.run(
            [".venv/bin/python", "-u", "-m", "mlx_lm.lora", "--config", str(path)],
            check=False,
        )
        if outcome.returncode == 0:
            break
        if attempt == 2:
            raise SystemExit(outcome.returncode)
        if config["batch_size"] > 2:
            config["batch_size"] = 2
        else:
            config["num_layers"] = 8
        path.write_text(yaml.safe_dump(config, sort_keys=False))
        progress = Path("services/finetune/PROGRESS.md")
        with progress.open("a") as f:
            f.write(
                f"\n- Training exit {outcome.returncode}; retry with batch={config['batch_size']}, "
                f"layers={config['num_layers']} (config {path}).\n"
            )
        print(
            f"Retrying training after exit {outcome.returncode}: {config}", flush=True
        )
    digest = hashlib.sha256(
        path.read_bytes()
        + b"".join(
            (Path(config["data"]) / f"{s}.jsonl").read_bytes()
            for s in ("train", "valid")
        )
    ).hexdigest()
    receipt.write_text(
        json.dumps(
            {
                "input_sha256": digest,
                "config": config,
                "adapter_sha256": hashlib.sha256(weights.read_bytes()).hexdigest(),
                "training_seconds": time.monotonic() - started,
            },
            indent=2,
        )
    )
    print("TRAINING COMPLETE", flush=True)


if __name__ == "__main__":
    main()
