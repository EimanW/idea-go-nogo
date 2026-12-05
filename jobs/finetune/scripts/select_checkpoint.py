"""Select the best saved checkpoint before the first near-zero validation loss."""

import csv
import json
import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def main():
    source = BASE / "adapters/llama1b"
    target = BASE / "adapters/llama1b_v1_selected"
    with (BASE / "results/train_loss_1b.csv").open() as f:
        vals = {
            int(row["iteration"]): float(row["loss"])
            for row in csv.DictReader(f)
            if row["split"] == "val"
        }
    threshold = 0.005
    boundary = min(
        (i for i, loss in vals.items() if loss <= threshold), default=max(vals) + 1
    )
    options = [
        (loss, i, source / f"{i:07d}_adapters.safetensors")
        for i, loss in vals.items()
        if i < boundary
    ]
    loss, iteration, checkpoint = min(
        option for option in options if option[2].exists()
    )
    target.mkdir(exist_ok=True)
    for path, name in (
        (checkpoint, "adapters.safetensors"),
        (source / "adapter_config.json", "adapter_config.json"),
    ):
        dest = target / name
        if not dest.exists() or path.read_bytes() != dest.read_bytes():
            shutil.copyfile(path, dest)
    receipt = {
        "iteration": iteration,
        "validation_loss": loss,
        "first_near_zero_iteration": boundary,
        "threshold": threshold,
        "checkpoint": checkpoint.name,
        "adapter": str(target.relative_to(BASE.parents[1])),
    }
    (BASE / "results/v1_checkpoint.json").write_text(
        json.dumps(receipt, indent=2) + "\n"
    )
    print(receipt)


if __name__ == "__main__":
    main()
