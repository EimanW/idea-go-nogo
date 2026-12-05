"""Capture actual CPU container responses/stats and derive Kubernetes resources."""

import argparse
import json
import math
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]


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


def memory_mib(text):
    match = re.fullmatch(r"([\d.]+)\s*([KMGT]?i?B)", text.split("/")[0].strip())
    if not match:
        raise ValueError("Unknown docker memory unit: " + text)
    factor = {
        "B": 1,
        "kB": 1e3,
        "KB": 1e3,
        "KiB": 1024,
        "MB": 1e6,
        "MiB": 1024**2,
        "GB": 1e9,
        "GiB": 1024**3,
        "TB": 1e12,
        "TiB": 1024**4,
    }[match[2]]
    return float(match[1]) * factor / 1024**2


def capture_stats(name, stop, samples):
    while not stop.is_set():
        result = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", "{{json .}}", name],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            samples.append({"time": time.time(), **json.loads(result.stdout)})
        stop.wait(0.5)


def write_resources(samples):
    if not samples:
        raise RuntimeError("No docker stats samples")
    peak_mem = max(memory_mib(s["MemUsage"]) for s in samples)
    peak_cpu = max(float(s["CPUPerc"].rstrip("%")) for s in samples) / 100
    request_mem = max(128, math.ceil(peak_mem * 1.15 / 128) * 128)
    limit_mem = max(256, math.ceil(peak_mem * 1.35 / 128) * 128)
    request_cpu = max(100, math.ceil(peak_cpu * 0.5 * 10) * 100)
    limit_cpu = max(1, math.ceil(peak_cpu))
    summary = {
        "sample_count": len(samples),
        "peak_memory_mib": peak_mem,
        "peak_cpu_cores": peak_cpu,
        "request_memory_mib": request_mem,
        "limit_memory_mib": limit_mem,
        "request_cpu_millicores": request_cpu,
        "limit_cpu_cores": limit_cpu,
    }
    (BASE / "results/container_resources.json").write_text(
        json.dumps(summary, indent=2) + "\n"
    )
    yaml = f'''# Measured by docker stats during two requests; see jobs/finetune/results/container_resources.json.
# Peak {peak_mem:.1f} MiB, {peak_cpu:.2f} CPU cores; memory request +15%, limit +35%, CPU request half peak.
apiVersion: apps/v1
kind: Deployment
metadata:
  name: scorer
spec:
  replicas: 1
  selector:
    matchLabels:
      app: scorer
  template:
    metadata:
      labels:
        app: scorer
    spec:
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
      containers:
        - name: scorer
          image: m10-scorer:local
          imagePullPolicy: IfNotPresent
          ports:
            - containerPort: 8000
          env:
            - name: MODEL_PATH
              value: /models/m10-rubric.gguf
            - name: MODEL_THREADS
              value: "4"
          resources:
            requests:
              cpu: "{request_cpu}m"
              memory: "{request_mem}Mi"
            limits:
              cpu: "{limit_cpu}"
              memory: "{limit_mem}Mi"
          startupProbe:
            httpGet:
              path: /ready
              port: 8000
            periodSeconds: 5
            failureThreshold: 120
          readinessProbe:
            httpGet:
              path: /ready
              port: 8000
          livenessProbe:
            httpGet:
              path: /health
              port: 8000
          volumeMounts:
            - name: model
              mountPath: /models
              readOnly: true
      volumes:
        - name: model
          persistentVolumeClaim:
            claimName: scorer-model
---
apiVersion: v1
kind: Service
metadata:
  name: scorer
spec:
  selector:
    app: scorer
  ports:
    - port: 8000
      targetPort: 8000
'''
    (ROOT / "k8s/scorer.yaml").write_text(yaml)
    readme = ROOT / "services/scorer/README.md"
    text = readme.read_text().split("\n## Measured resources")[0]
    text += (
        f"\n## Measured resources\n\nDocker stats captured {len(samples)} samples during two actual "
        f"scoring requests: peak **{peak_mem:.1f} MiB**, **{peak_cpu:.2f} CPU cores**. "
        f"Kubernetes requests {request_mem} MiB / {request_cpu}m CPU and limits {limit_mem} MiB / "
        f"{limit_cpu} CPU cores. Memory allowances are 15%/35% above the measured peak; CPU request "
        "is half observed peak rounded up, limit is full peak rounded up. This short serialized "
        "workload is a starting point, not a concurrent-load capacity study. Re-measure on the "
        "target architecture. Populate the scorer-model PVC from the release asset before deploying; "
        "publish/tag the image for a remote cluster. Raw samples are in container_stats.json.\n"
    )
    readme.write_text(text)
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8001")
    p.add_argument("--container", default="m10-scorer")
    p.add_argument("--force", action="store_true")
    args = p.parse_args()
    receipt = BASE / "results/container_demo.json"
    if (
        not args.force
        and receipt.exists()
        and (BASE / "results/container_resources.json").exists()
    ):
        old = json.loads(receipt.read_text())
        if all(r["status"] == 200 for r in old):
            print("Existing successful demonstration; skipped")
            return
    records, samples = [], []
    for endpoint in ("/health", "/ready"):
        status, body = request(args.url + endpoint)
        records.append({"endpoint": endpoint, "status": status, "response": body})
    stop = threading.Event()
    thread = threading.Thread(
        target=capture_stats, args=(args.container, stop, samples)
    )
    thread.start()
    try:
        rows = [
            json.loads(line)
            for line in (BASE / "data/test.jsonl").read_text().splitlines()
        ]
        selected = []
        for row in rows:
            if row["idea_id"] not in {r["idea_id"] for r in selected}:
                selected.append(row)
            if len(selected) == 2:
                break
        for row in selected:
            payload = {
                "rubric": row["dimension"] + "@v1",
                "dimension": row["dimension"],
                "idea": row["idea"],
                "profile": row["profile"],
                "evidence": row["evidence"],
            }
            start = time.monotonic()
            status, body = request(args.url + "/score", payload)
            records.append(
                {
                    "endpoint": "/score",
                    "request": payload,
                    "status": status,
                    "elapsed_seconds": time.monotonic() - start,
                    "response": body,
                    "draft_label": row["label"],
                    "citations_match_draft": set(body.get("evidence_ids", []))
                    == set(row["label"]["evidence_ids"])
                    if status == 200 and isinstance(body, dict)
                    else None,
                }
            )
            print(f"Score response HTTP {status}", flush=True)
    finally:
        stop.set()
        thread.join(timeout=10)
    receipt.write_text(json.dumps(records, indent=2) + "\n")
    (BASE / "results/container_stats.json").write_text(
        json.dumps(samples, indent=2) + "\n"
    )
    resources = write_resources(samples)
    lines = [
        "# CPU container demonstration",
        "",
        "Actual HTTP responses and docker stats with read-only mounted weights.",
        "A citation can appear in the prompt without supporting the score. The draft comparison flags mismatches.",
        "",
        "Measured resources:\n```json\n" + json.dumps(resources, indent=2) + "\n```",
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
    (BASE / "results/container_demo.md").write_text("\n".join(lines))
    if any(r["status"] != 200 for r in records):
        raise SystemExit("Demonstration failed; see recorded responses")


if __name__ == "__main__":
    main()
