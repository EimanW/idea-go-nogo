"""Load and deploy starter images to the dedicated kind cluster."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from smoke import smoke

CLUSTER = "idea-validator"
CONTEXT = f"kind-{CLUSTER}"
WORKLOADS = ("gateway", "verdict", "ui")
MANIFESTS = Path("k8s")


def deploy(tag: str, kind: str, kubeconfig: Path, origin: str, rollback: bool) -> None:
    kube = ["kubectl", "--kubeconfig", str(kubeconfig), "--context", CONTEXT]
    namespaced = kube + ["-n", CLUSTER]

    def run(*args: str) -> None:
        subprocess.run(namespaced + list(args), check=True)

    def apply(text: str) -> None:
        subprocess.run(namespaced + ["apply", "-f", "-"], input=text.encode(), check=True)

    def manifest(name: str) -> str:
        text = (MANIFESTS / name).read_text(encoding="utf-8")
        for name in WORKLOADS:
            text = text.replace(f"image: idea-{name}:local", f"image: idea-{name}:{tag}")
        return text

    nodes = subprocess.check_output(kube + ["get", "nodes", "-o", "name"], text=True).split()
    if nodes != [f"node/{CLUSTER}-control-plane"]:
        raise RuntimeError(f"Unexpected nodes in {CONTEXT}: {nodes}")
    for name in ("postgres-auth", "gateway-auth"):
        run("get", "secret", name, "-o", "name")

    images = [f"idea-{name}:{tag}" for name in WORKLOADS]
    subprocess.run([kind, "load", "docker-image", "--name", CLUSTER, *images], check=True)
    for resource in ("config.yaml", "networkpolicy.yaml", "storage.yaml"):
        apply(manifest(resource))
    config = subprocess.check_output(namespaced + [
        "create", "configmap", "verdict-config",
        "--from-file=services/verdict/config/verdict.yaml", "--dry-run=client", "-o", "yaml",
    ])
    apply(config.decode("utf-8"))
    run("rollout", "status", "statefulset/postgres", "--timeout=160s")
    run("rollout", "status", "deployment/redis", "--timeout=100s")

    job = f"gateway-migrate-{tag}"
    apply(manifest("migration.yaml").replace("name: gateway-migrate-local", f"name: {job}"))
    try:
        run("wait", "--for=condition=Complete", f"job/{job}", "--timeout=165s")
    finally:
        subprocess.run(namespaced + ["logs", f"job/{job}"], check=False)

    previous = {}
    if rollback:
        for name in WORKLOADS:
            payload = subprocess.check_output(namespaced + [
                "get", f"deployment/{name}", "--ignore-not-found", "-o", "json",
            ])
            if payload.strip():
                data = json.loads(payload)
                current = data["spec"]["template"]["spec"]["containers"][0]["image"]
                rev = data["metadata"].get("annotations", {}).get("deployment.kubernetes.io/revision")
                if rev and current != f"idea-{name}:{tag}":
                    previous[name] = rev
    try:
        apply(manifest("apps.yaml"))
        apply(manifest("ingress.yaml"))
        for name in WORKLOADS:
            run("rollout", "status", f"deployment/{name}", "--timeout=180s")
        smoke(origin)
    except Exception:
        for name, revision in previous.items():
            undo = subprocess.run(namespaced + [
                "rollout", "undo", f"deployment/{name}", f"--to-revision={revision}",
            ], check=False)
            if undo.returncode == 0:
                subprocess.run(namespaced + [
                    "rollout", "status", f"deployment/{name}", "--timeout=120s",
                ], check=False)
            else:
                print(f"Rollback failed for {name}; inspect deployment events", file=sys.stderr)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--kind", default="kind")
    parser.add_argument("--kubeconfig", type=Path, required=True)
    parser.add_argument("--origin", default="http://localhost:8081")
    parser.add_argument("--rollback-on-failure", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"(?:[0-9a-f]{40}|m14-draft-[0-9a-f]{7,12})", args.tag):
        parser.error("tag must be a Git commit SHA or an explicitly identified local draft")
    deploy(args.tag, args.kind, args.kubeconfig.resolve(), args.origin, args.rollback_on_failure)
