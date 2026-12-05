"""Resumable deterministic MLX evaluation with raw generations."""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from src.core import extract_json, metrics


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="mlx-community/Llama-3.2-1B-Instruct-4bit")
    p.add_argument("--adapter")
    p.add_argument("--run-name", required=True)
    p.add_argument("--force", action="store_true")
    args = p.parse_args()
    if Path(args.run_name).name != args.run_name:
        p.error("run-name must be a filename stem")
    test = BASE / "data/test.jsonl"
    rows = [json.loads(line) for line in test.read_text().splitlines()]
    fingerprint = hashlib.sha256(test.read_bytes()).hexdigest()
    adapter_hash = None
    if args.adapter:
        adapter_hash = hashlib.sha256(
            (Path(args.adapter) / "adapters.safetensors").read_bytes()
        ).hexdigest()
    config = {
        "model": args.model,
        "adapter": args.adapter,
        "adapter_sha256": adapter_hash,
        "test_sha256": fingerprint,
        "max_tokens": 400,
        "temperature": 0,
    }
    result_path = BASE / "results" / f"{args.run_name}.json"
    raw_path = result_path.with_name(f"{args.run_name}_generations.jsonl")
    existing = []
    if not args.force and raw_path.exists():
        try:
            existing = [json.loads(line) for line in raw_path.read_text().splitlines()]
            assert len(existing) <= len(rows)
            assert all(
                r["config"] == config and r["index"] == i
                for i, r in enumerate(existing)
            )
        except (ValueError, KeyError, AssertionError):
            raise SystemExit(
                "Incompatible/incomplete raw file; use --force to regenerate"
            ) from None
    if args.force:
        raw_path.write_text("")
    start = time.monotonic()
    if len(existing) < len(rows):
        from mlx_lm import generate, load
        from mlx_lm.sample_utils import make_sampler

        model, tokenizer = load(args.model, adapter_path=args.adapter)
        for i in range(len(existing), len(rows)):
            prompt = tokenizer.apply_chat_template(
                rows[i]["messages"][:2], tokenize=False, add_generation_prompt=True
            )
            text = generate(
                model,
                tokenizer,
                prompt=prompt,
                max_tokens=400,
                sampler=make_sampler(temp=0),
                verbose=False,
            )
            record = {"index": i, "config": config, "text": text}
            with raw_path.open("a") as f:
                f.write(json.dumps(record) + "\n")
                f.flush()
            existing.append(record)
            print(
                f"{i + 1}/{len(rows)} valid={extract_json(text) is not None}",
                flush=True,
            )
    result = metrics(
        [json.loads(r["messages"][2]["content"]) for r in rows],
        [extract_json(r["text"]) for r in existing],
    )
    result.update(config=config, elapsed_seconds=time.monotonic() - start)
    if not args.force and result_path.exists():
        old = json.loads(result_path.read_text())
        if all(old.get(k) == v for k, v in result.items() if k != "elapsed_seconds"):
            print("Existing evaluation valid; skipped")
            return
    result_path.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
