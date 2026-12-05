"""Fuse the chosen adapter and export GGUF, preserving HF fallback on failure."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]


def compatible_gguf(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 1_000_000:
        return False
    with path.open("rb") as f:
        header = f.read(16 * 1024 * 1024)
    return header.startswith(b"GGUF") and b"tokenizer.ggml.merges" in header


def convert_with_llama_cpp(models: Path, gguf: Path) -> bool:
    converter = models / "converter"
    py = converter / ".venv/bin/python"
    scripts = list(converter.glob("*/vendor/llama.cpp/convert_hf_to_gguf.py"))
    if not py.is_file() or not scripts:
        print("llama.cpp converter unavailable. See scorer README.", flush=True)
        return False
    temporary = gguf.with_suffix(".partial.gguf")
    result = subprocess.run(
        [
            str(py),
            str(scripts[0]),
            str(models / "fused"),
            "--outfile",
            str(temporary),
            "--outtype",
            "f16",
        ],
        check=False,
    )
    if result.returncode or not compatible_gguf(temporary):
        return False
    temporary.replace(gguf)
    return True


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
        target = ROOT / old["path"]
        if (
            old["adapter_sha256"] == digest
            and target.exists()
            and (
                (target.is_dir() and not compatible_gguf(gguf))
                or compatible_gguf(target)
            )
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
    if result.returncode or not compatible_gguf(gguf):
        print(
            "Native GGUF failed or omitted BPE merges. Trying llama.cpp conversion.",
            flush=True,
        )
        fused = models / "fused"
        if not (fused / "config.json").is_file() or not list(
            fused.glob("*.safetensors")
        ):
            subprocess.run(command, check=True)
        if not convert_with_llama_cpp(models, gguf):
            print("Using dequantized HF fallback.", flush=True)
            backend, target = "transformers", fused
    receipt.write_text(
        json.dumps(
            {
                "backend": backend,
                "path": str(target.relative_to(ROOT)),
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
