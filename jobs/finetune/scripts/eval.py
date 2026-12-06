"""Base/tuned/hosted scoring with optional human label overrides and resume."""

import argparse
import csv
import hashlib
import json
import os
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from src.core import extract_json, metrics
from src.hosted import generate as hosted_generate
from src.hosted import model_name, provider


def apply_labels(rows, path):
    if not path:
        return rows, 0
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        overrides = {r["id"]: r for r in csv.DictReader(f)}
    count = 0
    for row in rows:
        override = overrides.get(row["id"])
        if not override or override["checked"].lower() not in ("true", "1", "yes"):
            continue
        raw = override["human_score"].strip()
        # The interactive checker used an empty score with a reason for abstention.
        reason = override["human_reason"]
        if not raw and not reason.strip():
            raise ValueError("Checked rows need a score or a documented abstention")
        value = None if raw.lower() in ("null", "") else float(raw)
        if value is not None and (not 0 <= value <= 5 or value * 2 % 1):
            raise ValueError("Human scores must be 0–5 half steps or explicit null")
        row["label"] = {
            **row["label"],
            "score": value,
            "reason": reason,
        }
        row["hand_checked"] = True
        count += 1
    return rows, count


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="mlx-community/Llama-3.2-1B-Instruct-4bit")
    p.add_argument("--adapter")
    p.add_argument("--run-name", required=True)
    p.add_argument("--labels")
    p.add_argument("--dataset", type=Path, default=BASE / "data/test.jsonl")
    p.add_argument("--hosted", action="store_true")
    p.add_argument("--force", action="store_true")
    args = p.parse_args()
    if Path(args.run_name).name != args.run_name:
        p.error("Invalid run name")
    result_path = BASE / f"results/{args.run_name}.json"
    if args.hosted and not provider():
        if result_path.exists() and "overall_mae" in json.loads(
            result_path.read_text()
        ):
            print("No hosted key. Preserving the completed hosted result.", flush=True)
            return
        result_path.write_text(
            json.dumps({"status": "pending: no key", "model": "hosted"}) + "\n"
        )
        print("Hosted evaluation pending: no key", flush=True)
        return
    test_path = args.dataset
    rows = [json.loads(line) for line in test_path.read_text().splitlines()]
    rows, human_count = apply_labels(rows, args.labels)
    adapter_hash = (
        hashlib.sha256(
            (Path(args.adapter) / "adapters.safetensors").read_bytes()
        ).hexdigest()
        if args.adapter
        else None
    )
    config = {
        "model": args.model if not args.hosted else "hosted",
        "adapter": args.adapter,
        "adapter_sha256": adapter_hash,
        "test_sha256": hashlib.sha256(test_path.read_bytes()).hexdigest(),
        "max_tokens": 220,
        "temperature": 0,
        "contract": "dimension-evidence-v1",
    }
    if args.hosted:
        selected = provider()
        config.update(
            hosted_provider=selected,
            hosted_model=model_name(selected),
            input_price=float(os.environ["M10_HOSTED_INPUT_USD_PER_MILLION"]),
            output_price=float(os.environ["M10_HOSTED_OUTPUT_USD_PER_MILLION"]),
        )
    raw_path = BASE / f"results/{args.run_name}_generations.jsonl"
    existing = []
    if not args.force and raw_path.exists():
        existing = [json.loads(line) for line in raw_path.read_text().splitlines()]
        if len(existing) > len(rows) or any(
            r["config"] != config or r["id"] != rows[i]["id"]
            for i, r in enumerate(existing)
        ):
            raise SystemExit(
                "Cached generation inputs differ; use a new run name or --force"
            )
    if args.force:
        raw_path.write_text("")
    if len(existing) < len(rows):
        if not args.hosted:
            from mlx_lm import generate, load
            from mlx_lm.sample_utils import make_sampler

            model, tokenizer = load(args.model, adapter_path=args.adapter)
        for i in range(len(existing), len(rows)):
            row = rows[i]
            messages = row["messages"][:2]
            if args.hosted:
                output = hosted_generate(messages)
            else:
                prompt = tokenizer.apply_chat_template(
                    messages, tokenize=False, add_generation_prompt=True
                )
                start = time.monotonic()
                text = generate(
                    model,
                    tokenizer,
                    prompt=prompt,
                    max_tokens=220,
                    sampler=make_sampler(temp=0),
                    verbose=False,
                )
                output = {
                    "text": text,
                    "latency_seconds": time.monotonic() - start,
                    "cost_usd": 0.0,
                }
            record = {"id": row["id"], "config": config, **output}
            with raw_path.open("a") as f:
                f.write(json.dumps(record) + "\n")
            existing.append(record)
            valid = extract_json(
                output["text"],
                {e["evidence_id"] for e in row["evidence"]},
                row["dimension"],
            )
            print(f"{i + 1}/{len(rows)} schema_valid={valid is not None}", flush=True)
    result = metrics(rows, existing)
    result.update(
        config=config,
        hand_checked_labels=human_count,
        labels=args.labels,
        labels_sha256=hashlib.sha256(Path(args.labels).read_bytes()).hexdigest()
        if args.labels
        else None,
        label_status="human-reviewed subset plus drafts"
        if human_count
        else "unreviewed synthetic drafts",
    )
    result_path.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
