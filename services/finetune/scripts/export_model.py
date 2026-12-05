"""Fuse the chosen adapter and export GGUF, preserving HF fallback on failure."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--force", action="store_true")
    args = p.parse_args()
    best = json.loads((BASE / "results/best_model.json").read_text())
    weights = ROOT / best["adapter"] / "adapters.safetensors"
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    models = BASE / "models"
    models.mkdir(exist_ok=True)
    gguf = models / "m10-rubric.gguf"
    receipt = BASE / "results/export.json"
    if not args.force and receipt.exists():
        old = json.loads(receipt.read_text())
        target = Path(old["path"])
        if (
            old["adapter_sha256"] == digest
            and target.exists()
            and (target.is_dir() or target.stat().st_size > 1000000)
        ):
            print("Existing export valid; skipped", flush=True)
            return
    command = [
        str(ROOT / ".venv/bin/python"),
        "-m",
        "mlx_lm.fuse",
        "--model",
        best["model"],
        "--adapter-path",
        str(ROOT / best["adapter"]),
        "--save-path",
        str(models / "fused"),
        "--dequantize",
    ]
    result = subprocess.run(
        command + ["--export-gguf", "--gguf-path", str(gguf)], check=False
    )
    backend = "gguf"
    target = gguf
    if result.returncode or not gguf.exists():
        print("GGUF export failed; preserving dequantized HF CPU fallback", flush=True)
        subprocess.run(command, check=True)
        backend, target = "transformers", models / "fused"
    receipt.write_text(
        json.dumps(
            {
                "backend": backend,
                "path": str(target),
                "adapter_sha256": digest,
                "model": best["model"],
            },
            indent=2,
        )
        + "\n"
    )
    print(f"EXPORT COMPLETE: {backend} {target}", flush=True)


if __name__ == "__main__":
    main()
