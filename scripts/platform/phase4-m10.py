"""Verify the approved CPU artifact and activate it in the Phase 4 test namespace."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from uuid import uuid4

from phase4_deploy import EVIDENCE, NS, apply, data, kube, render

EXPORT = Path("jobs/finetune/results/export.json")
LOCAL_MODEL = Path("jobs/finetune/models/m10-rubric.gguf")
SCORER_RECEIPT = EVIDENCE / "scorer-images.json"
LABEL = "idea-validator/model-sha256"

IMPORT_MODEL = """
import hashlib
import os
from pathlib import Path
import shutil
import sys

destination = Path("/models/m10-rubric.gguf")
temporary = destination.with_name("." + sys.argv[3] + ".gguf.tmp")
size, expected = int(sys.argv[1]), sys.argv[2]

def verify(path):
    with path.open("rb") as stream:
        if stream.read(4) != b"GGUF" or path.stat().st_size != size:
            raise SystemExit("The PVC file has the wrong format or size")
        stream.seek(0)
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise SystemExit("The PVC file does not match the approved M10 checksum")

if sys.argv[4] == "check":
    if not destination.exists():
        raise SystemExit(3)
    verify(destination)
    print("Existing mounted GGUF verified: " + expected)
    raise SystemExit(0)

try:
    with temporary.open("xb") as output:
        shutil.copyfileobj(sys.stdin.buffer, output, length=1024 * 1024)
    verify(temporary)
    try:
        os.link(temporary, destination)
    except FileExistsError:
        verify(destination)
    print("Mounted GGUF verified: " + expected)
finally:
    temporary.unlink(missing_ok=True)
"""

SCORE_SMOKE = """
import json
from time import monotonic
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener

from schemas import DimensionScore

client = build_opener(ProxyHandler({}))

def get(url, body=None, timeout=10):
    request = url if body is None else Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with client.open(request, timeout=timeout) as response:
        return json.load(response)

base = "http://scorer:8000"
assert get(base + "/health")["status"] == "ok"
assert get(base + "/ready")["model"] == "scorer-lora@v1"
query = "privacy first local calendar and task scheduling for students"
evidence = get("http://kb:8000/search", {"query": query, "k": 3})["evidence"]
assert evidence, "The scorer smoke needs a real KB citation"
for item in evidence:
    result = get("http://kb:8000/evidence/" + quote(item["evidence_id"], safe=""))
    assert result["active"] and result["evidence"]["evidence_id"] == item["evidence_id"]
payload = {
    "rubric": "risk@v1", "dimension": "risk",
    "idea": {"title": "Private class calendar", "description": query},
    "evidence": evidence,
    "profile": {"hours_per_week": 8, "weeks_available": 8, "team_size": 1,
                "skills": ["Python"], "goal": "portfolio"},
}
started = monotonic()
result = get(base + "/score", payload, timeout=350)
score = DimensionScore.model_validate({**result, "dimension": "risk", "features": {}})
allowed = {item["evidence_id"] for item in evidence}
assert set(score.evidence_ids) <= allowed
assert bool(score.evidence_ids) == (score.score is not None)
assert score.rubric_version == "risk@v1" and score.model == "scorer-lora@v1"
print(json.dumps({"score": score.model_dump(mode="json"), "elapsed_seconds": monotonic() - started}))
"""


def verify_model(path, export):
    if export["backend"] != "gguf" or path.name != LOCAL_MODEL.name:
        raise ValueError("Use the approved m10-rubric.gguf export")
    if not path.is_file():
        raise ValueError("Approved GGUF file is missing")
    if path.stat().st_size != export["size_bytes"]:
        raise ValueError("Model size differs from the approved export receipt")
    with path.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            raise ValueError("The approved artifact must be a GGUF file")
        stream.seek(0)
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != export["gguf_sha256"]:
        raise ValueError("Model SHA-256 differs from the approved export receipt")
    print(f"Approved GGUF verified: {digest}", flush=True)


def scanned_image(receipt, name):
    row = json.loads(receipt.read_text(encoding="utf-8"))[name]
    ref = row["deployment_ref"]
    if row["scan"] != "passed" or not re.fullmatch(
        rf"localhost:5014/idea-{name}@sha256:[0-9a-f]{{64}}", ref
    ) or ref.rsplit("@", 1)[1] != row["manifest_digest"]:
        raise ValueError(f"A scanned registry digest is required for {name}")
    return ref


def install(path, export, receipt):
    scorer = scanned_image(receipt, "scorer")
    importer = scanned_image(EVIDENCE / "images.json", "orchestrator")
    verify_model(path, export)
    existing = data("get", "deploy/scorer", "--ignore-not-found", "-o", "json")
    if existing:
        pod = json.loads(existing)["spec"]["template"]
        if (pod["spec"]["containers"][0]["image"] != scorer
                or pod["metadata"].get("annotations", {}).get(LABEL) != export["gguf_sha256"]):
            raise SystemExit("An existing scorer has a different image or model. Review that rollout separately.")

    name = "phase4-model-import-" + uuid4().hex[:12]
    apply({
        "apiVersion": "v1", "kind": "Pod", "metadata": {"name": name, "namespace": NS},
        "spec": {
            "restartPolicy": "Never", "activeDeadlineSeconds": 480, "automountServiceAccountToken": False,
            "securityContext": {"runAsNonRoot": True, "runAsUser": 10001, "runAsGroup": 10001,
                                "fsGroup": 10001, "seccompProfile": {"type": "RuntimeDefault"}},
            "containers": [{
                "name": "importer", "image": importer, "command": ["python", "-c", "import time; time.sleep(480)"],
                "securityContext": {"readOnlyRootFilesystem": True, "allowPrivilegeEscalation": False,
                                    "capabilities": {"drop": ["ALL"]}},
                "volumeMounts": [{"name": "model", "mountPath": "/models"}],
            }],
            "volumes": [{"name": "model", "persistentVolumeClaim": {"claimName": "scorer-model"}}],
        },
    })
    try:
        kube("wait", "--for=condition=ready", f"pod/{name}", "--timeout=100s")
        command = ("python", "-c", IMPORT_MODEL, str(export["size_bytes"]), export["gguf_sha256"], name)
        present = kube("exec", f"pod/{name}", "--", *command, "check", check=False, capture_output=True)
        if present.returncode == 3:
            with path.open("rb") as stream:
                kube("exec", "-i", f"pod/{name}", "--", *command, "install", stdin=stream)
        else:
            if present.returncode:
                raise SystemExit(present.stderr.decode().strip() or "Could not verify the mounted GGUF")
            print(present.stdout.decode().strip())
    finally:
        kube("delete", "pod", name, "--ignore-not-found", "--wait=false")
    resources = render()
    deployment = next(item for item in resources if item["kind"] == "Deployment" and item["metadata"]["name"] == "scorer")
    deployment["spec"]["replicas"] = 1
    pod = deployment["spec"]["template"]
    pod["spec"]["containers"][0].update({"image": scorer, "imagePullPolicy": "Always"})
    pod["metadata"]["annotations"] = {LABEL: export["gguf_sha256"]}
    apply(deployment)
    # The GGUF startup probe allows ten minutes. Give the first Ready replica that full window.
    for _ in range(4):
        if json.loads(data("get", "deploy/scorer", "-o", "json"))["status"].get("readyReplicas") == 1:
            return
        result = kube("rollout", "status", "deploy/scorer", "--timeout=165s", check=False)
        if result.returncode == 0:
            return
    raise SystemExit("The scorer has not become Ready. Inspect its pod events and startup log.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("verify", "install", "smoke"))
    parser.add_argument("--model", type=Path, default=LOCAL_MODEL)
    parser.add_argument("--image-receipt", type=Path, default=SCORER_RECEIPT)
    args = parser.parse_args()
    export = json.loads(EXPORT.read_text(encoding="utf-8"))
    try:
        if args.mode == "verify":
            verify_model(args.model, export)
        elif args.mode == "install":
            install(args.model, export, args.image_receipt)
        else:
            deployment = json.loads(data("get", "deploy/scorer", "-o", "json"))
            if deployment["spec"]["template"]["metadata"].get("annotations", {}).get(LABEL) != export["gguf_sha256"]:
                raise SystemExit("The scorer was not installed with the approved GGUF")
            kube("exec", "deploy/orchestrator", "--", "python", "-c", SCORE_SMOKE, command_timeout=395)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error


if __name__ == "__main__":
    main()
