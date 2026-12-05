"""Record real HTTP health and two score requests against the running container."""

import argparse
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def request(url, data=None):
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=600) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8001")
    p.add_argument("--force", action="store_true")
    args = p.parse_args()
    output = BASE / "results/container_demo.md"
    receipt = BASE / "results/container_demo.json"
    if not args.force and receipt.exists():
        old = json.loads(receipt.read_text())
        if output.exists() and all(r["status"] == 200 for r in old):
            print("Existing successful container demo; skipped")
            return
    rows = [
        json.loads(line) for line in (BASE / "data/test.jsonl").read_text().splitlines()
    ]
    records = []
    status, body = request(args.url + "/health")
    records.append({"endpoint": "/health", "status": status, "response": body})
    for row in rows[:2]:
        item = json.loads(row["messages"][1]["content"])
        payload = {**item["idea"], "profile": item["profile"]}
        start = time.monotonic()
        status, body = request(args.url + "/score", payload)
        records.append(
            {
                "endpoint": "/score",
                "request": payload,
                "status": status,
                "elapsed_seconds": round(time.monotonic() - start, 2),
                "response": body,
            }
        )
        print(f"Score response HTTP {status}", flush=True)
    receipt.write_text(json.dumps(records, indent=2) + "\n")
    lines = [
        "# CPU container demonstration",
        "",
        "Actual HTTP responses from the local Docker container. Model weights mounted read-only.",
        "",
    ]
    for record in records:
        lines += [
            f"## {record['endpoint']} — HTTP {record['status']}",
            "",
            "```json",
            json.dumps(record, indent=2),
            "```",
            "",
        ]
    output.write_text("\n".join(lines))
    if any(r["status"] != 200 for r in records):
        raise SystemExit("Container demonstration failed; see saved responses")


if __name__ == "__main__":
    main()
