"""Execute the deployed evaluation image and preserve the actual Job outcome."""

import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from phase4_deploy import EVIDENCE, apply, bind_images, data, render


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("evaluation", "behavior", "configure"), default="evaluation")
    args = parser.parse_args()
    EVIDENCE.mkdir(exist_ok=True)
    if args.mode == "configure":
        template = next(item for item in render() if item["metadata"]["name"] == "phase4-evaluation")
        bind_images([template], EVIDENCE / "orchestrator-images.json")
        apply(template)
        return 0
    if args.mode == "evaluation":
        ready = data("get", "deploy/scorer", "--ignore-not-found", "-o", "json")
        deployed = json.loads(ready) if ready else {}
        pod = deployed.get("spec", {}).get("template", {})
        approved = json.loads(Path("jobs/finetune/results/export.json").read_text(encoding="utf-8"))["gguf_sha256"]
        if (not deployed.get("status", {}).get("readyReplicas")
                or pod.get("metadata", {}).get("annotations", {}).get("idea-validator/model-sha256") != approved):
            raise SystemExit("Live evaluation requires a Ready scorer with the approved model; no live Job created")
        labels = data("get", "configmap/phase4-evaluation-labels", "--ignore-not-found", "-o", "name")
        if not labels.strip():
            raise SystemExit("Live evaluation requires reviewed labels; no live Job created")
    name = args.mode + "-" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    job = json.loads(data(
        "create", "job", name, "--from=cronjob/phase4-evaluation", "--dry-run=client", "-o", "json",
    ))
    container = job["spec"]["template"]["spec"]["containers"][0]
    if args.mode == "behavior":
        job["spec"]["activeDeadlineSeconds"] = 150
        container["command"] = ["python", "-m", "jobs.evaluation.nightly", "--behavior-only"]
    elif not any(env["name"] == "EVAL_FINAL_LABEL_SHEET" for env in container["env"]):
        raise SystemExit("Refresh the evaluation Job template to mount the final labels")
    if not container["image"].startswith("localhost:5014/idea-orchestrator@sha256:"):
        raise SystemExit("Evaluation requires the locally scanned orchestrator digest")
    apply(job)
    deadline = time.monotonic() + job["spec"]["activeDeadlineSeconds"] + 45
    while time.monotonic() < deadline:
        state = json.loads(data("get", f"job/{name}", "-o", "json"))
        terminal = next(
            (row["type"] for row in state.get("status", {}).get("conditions", [])
             if row["status"] == "True" and row["type"] in {"Complete", "Failed"}),
            None,
        )
        if terminal:
            break
        time.sleep(10)
    else:
        terminal = "WaitTimedOut"
    (EVIDENCE / f"{name}.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    try:
        logs = data("logs", f"job/{name}")
    except subprocess.CalledProcessError as error:
        logs = error.stderr or str(error)
    (EVIDENCE / f"{name}.log").write_text(logs, encoding="utf-8")
    print(logs, flush=True)
    print(f"{name}: {terminal}", flush=True)
    return 0 if terminal == "Complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
