"""Measure complete /score HTTP attempts with a captured real request."""

import argparse
import concurrent.futures
import json
import math
from pathlib import Path
from statistics import median
from time import perf_counter

import httpx

DIMENSIONS = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", type=Path)
    parser.add_argument("--url", required=True)
    parser.add_argument("--concurrency", type=int, choices=[1, 2, 3], default=2)
    parser.add_argument("--samples", type=int, default=12)
    args = parser.parse_args()
    payload = json.loads(args.payload.read_text())
    with httpx.Client(base_url=args.url, trust_env=False, timeout=150) as client:
        client.get("/ready").raise_for_status()

        def sample(index: int) -> tuple[float, bool]:
            dimension = DIMENSIONS[index % len(DIMENSIONS)]
            start = perf_counter()
            result = client.post("/score", json={**payload, "rubric": f"{dimension}@v1",
                                                "dimension": dimension}).raise_for_status().json()
            seconds = perf_counter() - start
            print(f"{dimension} {seconds:.3f}s score={result['score']}", flush=True)
            return seconds, result["score"] is not None

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            rows = list(pool.map(sample, range(args.samples)))
    values = sorted(row[0] for row in rows)
    p95 = values[math.ceil(0.95 * len(values)) - 1]
    print(json.dumps({"samples": len(values), "concurrency": args.concurrency,
                      "p50_seconds": round(median(values), 3), "p95_seconds": round(p95, 3),
                      "non_abstaining": sum(row[1] for row in rows),
                      "timeout_seconds": max(30, math.ceil(3 * p95))}), flush=True)


if __name__ == "__main__":
    main()
