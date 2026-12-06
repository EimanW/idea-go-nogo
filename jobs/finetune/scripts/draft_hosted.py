"""Optional second label draft; never marks examples hand-checked."""

import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from src.core import extract_json
from src.hosted import generate, provider


def main():
    if not provider():
        print("Hosted drafting skipped: no key")
        return
    cache_path = BASE / "data/hosted_drafts.jsonl"
    cache = (
        {r["id"]: r for r in map(json.loads, cache_path.read_text().splitlines())}
        if cache_path.exists()
        else {}
    )
    for split in ("train", "valid", "test"):
        path = BASE / f"data/{split}.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        for row in rows:
            if row["id"] not in cache:
                output = generate(row["messages"][:2], require_pricing=False)
                cache[row["id"]] = {"id": row["id"], **output}
                with cache_path.open("a") as f:
                    f.write(json.dumps(cache[row["id"]]) + "\n")
            row["hosted_draft"] = extract_json(
                cache[row["id"]]["text"],
                {e["evidence_id"] for e in row["evidence"]},
                row["dimension"],
            )
            # Keep transparent rubric target and separate model draft for human comparison.
            row["hand_checked"] = False
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))


if __name__ == "__main__":
    main()
