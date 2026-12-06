"""Deploy immutable images into the dedicated Phase 4 namespace."""

import argparse
import base64
import copy
import hashlib
import json
import os
import re
import secrets
import subprocess
from pathlib import Path

import yaml

from smoke import smoke

NS = "idea-validator-final"
CONTEXT = "kind-idea-validator"
EVIDENCE = Path("phase4-evidence")
PULL_REF = re.compile(r"localhost:5014/idea-([a-z-]+)@sha256:[0-9a-f]{64}")
DEPLOYMENTS = ("redis", "verdict", "gateway", "ui", "tools", "scouts", "kb", "orchestrator")
CANARY = "phase4-verdict-rollback"


def kube(*args, check=True, command_timeout=240, **options):
    return subprocess.run(
        ("kubectl", "--kubeconfig", os.environ["IDEA_KUBECONFIG"], "--context", CONTEXT,
         "--namespace", NS, f"--request-timeout={command_timeout - 30}s", *args),
        check=check, timeout=command_timeout, **options,
    )


def data(*args):
    return kube(*args, capture_output=True, text=True, encoding="utf-8").stdout


def apply(*resources):
    payload = {"apiVersion": "v1", "kind": "List", "items": resources}
    kube("apply", "-f", "-", input=json.dumps(payload), text=True)


def resource(kind, name, **fields):
    return {"apiVersion": "v1", "kind": kind, "metadata": {"name": name, "namespace": NS}, **fields}


def read_secret(name, factory):
    existing = data("get", "secret", name, "--ignore-not-found", "-o", "json")
    if existing:
        return {key: base64.b64decode(value).decode() for key, value in json.loads(existing)["data"].items()}
    values = factory()
    payload = resource("Secret", name, type="Opaque", stringData=values)
    kube("create", "-f", "-", input=json.dumps(payload), text=True, capture_output=True)
    return values


def pg(query, confidential=False):
    result = kube(
        "exec", "-i", "postgres-0", "--", "psql", "-X", "-U", "postgres", "-d", "idea_go_nogo",
        "-Atq", "-v", "ON_ERROR_STOP=1", input=query, text=True, capture_output=True
    )
    if not confidential:
        return result.stdout


def bootstrap(state, namespace):
    apply(namespace)
    read_secret("postgres-auth", lambda: {
        "POSTGRES_USER": "postgres", "POSTGRES_DB": "idea_go_nogo", "POSTGRES_PASSWORD": secrets.token_hex(24),
    })
    db_url = "postgresql://{role}:{password}@postgres:5432/idea_go_nogo"

    def connection(role):
        return db_url.format(role=role, password=secrets.token_hex(24))

    urls = {
        "idea_app": read_secret("gateway-auth", lambda: {
            "DATABASE_URL": connection("idea_app").replace("postgresql:", "postgresql+psycopg:"),
            "JWT_SECRET": secrets.token_hex(32),
        })["DATABASE_URL"],
        "kb_writer": read_secret("kb-db-writer", lambda: {"url": connection("kb_writer")})["url"],
        "kb_reader": read_secret("kb-db-reader", lambda: {"url": connection("kb_reader")})["url"],
    }
    apply(state)
    kube("rollout", "status", "sts/postgres", "--timeout=180s")
    statements = []
    for role, url in urls.items():
        password = url.split("@", 1)[0].rsplit(":", 1)[1]
        if not re.fullmatch(r"[0-9a-f]{48}", password):
            raise RuntimeError("The Phase 4 credential is missing or malformed")
        statements.append(f"""
            DO $$ BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                    CREATE ROLE {role} LOGIN PASSWORD '{password}';
                END IF;
            END $$;""")
    statements.append("""
        REVOKE CREATE ON SCHEMA public FROM PUBLIC;
        GRANT CREATE ON SCHEMA public TO idea_app;
        CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
        GRANT CREATE ON DATABASE idea_go_nogo TO kb_writer;
        ALTER DEFAULT PRIVILEGES FOR ROLE kb_writer GRANT SELECT ON TABLES TO kb_reader;
    """)
    try:
        pg("BEGIN;\n" + "\n".join(statements) + "\nCOMMIT;\n", confidential=True)
    except subprocess.CalledProcessError:
        raise RuntimeError("Could not provision Phase 4 PostgreSQL roles") from None


def bind_images(resources, receipt=EVIDENCE / "images.json"):
    images = json.loads(receipt.read_text(encoding="utf-8"))
    refs = {key: row["deployment_ref"] for key, row in images.items() if "deployment_ref" in row}
    if any(not (match := PULL_REF.fullmatch(ref)) or match[1] != name for name, ref in refs.items()):
        raise ValueError("Every application image must come from the dedicated registry by digest")
    if any(images[name].get("scan") != "passed"
           or images[name].get("manifest_digest") != ref.rsplit("@", 1)[1] for name, ref in refs.items()):
        raise ValueError("Every registry digest must match its successful scan receipt")
    for item in resources:
        kind = item["kind"]
        if kind not in ("Deployment", "StatefulSet", "CronJob", "Job"):
            continue
        spec = item["spec"]
        if kind == "CronJob":
            if spec["suspend"] is not True:
                raise ValueError("Phase 4 schedules must stay suspended")
            spec = spec["jobTemplate"]["spec"]
        for container in spec["template"]["spec"]["containers"]:
            image = container["image"]
            name = image.split(":", 1)[0].removeprefix("idea-")
            if item["metadata"]["name"] == "postgres":
                name = "postgres-vector"
            if name in refs:
                container["image"] = refs[name]
                container["imagePullPolicy"] = "Always"
            elif name != "redis" and item["metadata"]["name"] != "scorer":
                raise ValueError(f"Missing scanned registry image for {name}")
    return refs


def current_images():
    document = json.loads(data("get", "deployments", "-o", "json"))
    return {
        item["metadata"]["name"]: item["spec"]["template"]["spec"]["containers"][0]["image"]
        for item in document["items"]
        if item["metadata"]["name"] in DEPLOYMENTS
    }


def restore(resource_name, container, image):
    kube("set", "image", resource_name, f"{container}={image}")
    kube("rollout", "status", resource_name, "--timeout=150s")


def migration_job(job, gateway_image):
    # A completed migration for the same image is reusable across pipeline runs.
    name = "gateway-migrate-" + gateway_image.split(":")[-1][:16]
    job["metadata"]["name"] = name
    apply(job)
    kube("wait", "--for=condition=complete", f"job/{name}", "--timeout=155s")
    kube("logs", f"job/{name}")


def verify(origin):
    for name in DEPLOYMENTS:
        kube("rollout", "status", f"deploy/{name}", "--timeout=150s")
    smoke(origin, "final.phase4.localhost")
    (EVIDENCE / "workloads.json").write_text(
        data("get", "deploy,sts,pods,pvc,hpa,cronjob", "-o", "json"), encoding="utf-8"
    )


def protect_real_gateway():
    raw = data("get", "configmap/gateway-config", "--ignore-not-found", "-o", "json")
    if raw and json.loads(raw)["data"].get("FAKE_DOWNSTREAM", "").lower() != "true":
        raise RuntimeError("The Gateway is configured for real mode. Preserve it and use a reviewed real-mode rollout.")


def render():
    raw = subprocess.check_output(("kubectl", "kustomize", "platform/phase4/k8s"))
    resources = list(yaml.safe_load_all(raw))
    for path in ("k8s/orchestration.yaml", "k8s/scorer.yaml"):
        for item in yaml.safe_load_all(Path(path).read_text(encoding="utf-8")):
            item["metadata"]["namespace"] = NS
            if item["metadata"]["name"] == "orchestrator":
                if item["kind"] == "Service":
                    item["spec"]["selector"]["component"] = "orchestration-api"
                elif item["kind"] == "Deployment":
                    item["spec"]["template"]["metadata"]["labels"]["component"] = "orchestration-api"
            if item["kind"] == "Deployment" and item["metadata"]["name"] == "scorer":
                item["spec"]["replicas"] = 0
                pod = item["spec"]["template"]["spec"]
                pod["automountServiceAccountToken"] = False
                pod["securityContext"].update({
                    "runAsGroup": 10001, "fsGroup": 10001, "seccompProfile": {"type": "RuntimeDefault"},
                })
                container = pod["containers"][0]
                container["image"] = "idea-scorer:set-commit-sha"
                container["securityContext"] = {
                    "allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True,
                    "capabilities": {"drop": ["ALL"]},
                }
                container["env"].extend([
                    {"name": "MODEL_BACKEND", "value": "gguf"},
                    {"name": "MODEL_CHAT_FORMAT", "value": "chat_template.default"},
                    {"name": "PYTHONDONTWRITEBYTECODE", "value": "1"},
                ])
                pod["volumes"].append({"name": "scratch", "emptyDir": {}})
                container["volumeMounts"].append({"name": "scratch", "mountPath": "/tmp"})
            resources.append(item)
    resources.append(resource("ConfigMap", "orchestration-budgets", data={
        "orchestration.json": Path("config/orchestration.json").read_text(encoding="utf-8"),
    }))
    gateway = next(item for item in resources if item["metadata"]["name"] == "gateway-config")
    gateway["data"]["ORCHESTRATOR_URL"] = "http://orchestrator:8000"
    job = yaml.safe_load(Path("k8s/eval-job.yaml").read_text(encoding="utf-8"))
    eval_pod = job["spec"]["template"]["spec"]
    eval_pod["volumes"].append({
        "name": "final-labels", "configMap": {"name": "phase4-evaluation-labels", "optional": True},
    })
    eval_pod["containers"][0]["volumeMounts"].append({
        "name": "final-labels", "mountPath": "/evaluation-labels", "readOnly": True,
    })
    eval_pod["containers"][0]["env"].append({
        "name": "EVAL_FINAL_LABEL_SHEET", "value": "/evaluation-labels/labelling_sheet.csv",
    })
    resources.append({
        "apiVersion": "batch/v1", "kind": "CronJob",
        "metadata": {"name": "phase4-evaluation", "namespace": NS},
        "spec": {"schedule": "0 2 * * *", "timeZone": "Asia/Karachi",
                 "suspend": True, "concurrencyPolicy": "Forbid", "jobTemplate": {"spec": job["spec"]}},
    })
    return resources


def deliver(resources, origin, refs):
    protect_real_gateway()
    prior = current_images()
    migration = next(item for item in resources if item["kind"] == "Job")
    if json.loads(data("get", "statefulset", "postgres", "-o", "json"))["spec"]["template"]["spec"]["containers"][0]["image"] != refs["postgres-vector"]:
        raise RuntimeError("Provision a changed PostgreSQL image separately with the operator")
    static = [
        item for item in resources
        if item["kind"] not in ("Namespace", "StatefulSet", "Job", "Deployment")
    ]
    apps = [
        item for item in resources if item["kind"] == "Deployment"
        and item["metadata"]["name"] != "scorer"
    ]
    config = Path("services/verdict/config/verdict.yaml").read_text(encoding="utf-8")
    static.append(resource("ConfigMap", "verdict-config", data={"verdict.yaml": config}))
    config_hashes = {
        item["metadata"]["name"]: hashlib.sha256(json.dumps(item["data"], sort_keys=True).encode()).hexdigest()
        for item in static if item["kind"] == "ConfigMap"
    }
    for app in apps:
        name = app["metadata"]["name"]
        config_name = "orchestration-budgets" if name == "orchestrator" else name + "-config"
        if config_name in config_hashes:
            metadata = app["spec"]["template"]["metadata"]
            metadata.setdefault("annotations", {})["idea-validator/config-sha256"] = config_hashes[config_name]
    apply(*static)
    migration_job(migration, refs["gateway"])
    try:
        apply(*apps)
        verify(origin)
    except Exception:
        # Restore prior deployment images after a bad rollout or failed smoke test.
        # Database migrations, schedules and resources remain in the isolated namespace.
        updated = current_images()
        for name, image in prior.items():
            if updated.get(name) != image:
                restore(f"deploy/{name}", name, image)
        raise


def demonstrate_failure(resources, origin, ref):
    deployment = copy.deepcopy(next(
        item for item in resources if item["kind"] == "Deployment" and item["metadata"]["name"] == "verdict"
    ))
    deployment["metadata"]["name"] = CANARY
    deployment["spec"]["selector"]["matchLabels"]["app"] = CANARY
    deployment["spec"]["template"]["metadata"]["labels"]["app"] = CANARY
    apply(deployment)
    target = f"deploy/{CANARY}"
    kube("rollout", "status", target, "--timeout=120s")
    before = current_images()
    try:
        kube("set", "image", target, "verdict=localhost:5014/idea-verdict:phase4-intentional-missing")
        try:
            kube("rollout", "status", target, "--timeout=35s")
        except subprocess.CalledProcessError:
            pods = data("get", "pods", "-l", f"app={CANARY}", "-o", "json")
            (EVIDENCE / "canary-failure-pods.json").write_text(pods, encoding="utf-8")
            waiting = [
                status["state"].get("waiting", {}).get("reason")
                for item in json.loads(pods)["items"]
                for status in item["status"].get("containerStatuses", [])
            ]
            if not {"ErrImagePull", "ImagePullBackOff"}.intersection(waiting):
                raise RuntimeError("Expected an image pull failure") from None
        else:
            raise RuntimeError("The intentionally missing image rolled out unexpectedly")
    finally:
        kube("rollout", "undo", target)
        kube("rollout", "status", target, "--timeout=120s")
        restored = data("get", target, "-o", "json")
        (EVIDENCE / "canary-recovered.json").write_text(restored, encoding="utf-8")
        if json.loads(restored)["spec"]["template"]["spec"]["containers"][0]["image"] != ref or current_images() != before:
            raise RuntimeError("Canary rollback did not restore the pinned image and preserve the delivery")
    verify(origin)
    raise SystemExit("Controlled image pull failure reproduced; rollback and application smoke passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("render", "bootstrap", "deploy", "failure"))
    parser.add_argument("--origin", default="http://127.0.0.1:8081")
    args = parser.parse_args()
    resources = render()
    namespace = next(item for item in resources if item["kind"] == "Namespace")
    if namespace["metadata"]["name"] != NS or any(
        item["metadata"]["namespace"] != NS for item in resources if item is not namespace
    ):
        raise RuntimeError("Rendered resources escaped the Phase 4 namespace")
    if args.stage == "render":
        print(yaml.safe_dump_all(resources, sort_keys=False))
        return
    if args.stage == "bootstrap":
        state = next(item for item in resources if item["kind"] == "StatefulSet")
        bind_images([state])
        bootstrap(state, namespace)
    elif args.stage == "deploy":
        refs = bind_images(resources)
        deliver(resources, args.origin, refs)
    else:
        protect_real_gateway()
        deployments = [item for item in resources if item["metadata"]["name"] == "verdict"
                       and item["kind"] == "Deployment"]
        refs = bind_images(deployments)
        demonstrate_failure(resources, args.origin, refs["verdict"])


if __name__ == "__main__":
    main()
