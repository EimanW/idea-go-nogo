"""Set up local-only secrets without writing Kubernetes Secret manifests."""

import argparse
import re
import secrets
import subprocess
from pathlib import Path


def local_configuration(env_path: Path) -> dict[str, str]:
    if not env_path.exists():
        content = Path(".env.example").read_text(encoding="utf-8")
        content = content.replace("change-me-locally", secrets.token_hex(24))
        content = content.replace("replace-with-a-long-random-secret", secrets.token_hex(32))
        with env_path.open("x", encoding="utf-8") as stream:
            stream.write(content)
    values = {}
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        clean = line.strip()
        if clean and not clean.startswith("#") and "=" in clean:
            key, value = clean.split("=", 1)
            values[key] = value
    return values


def create_cluster_secrets(kubeconfig: Path, values: dict[str, str]) -> None:
    user = values["POSTGRES_USER"]
    db = values["POSTGRES_DB"]
    password = values["POSTGRES_PASSWORD"]
    jwt = values["JWT_SECRET"]
    if not all(re.fullmatch(r"[a-zA-Z0-9_]+", value) for value in (user, db, password)):
        raise ValueError("Use URL-safe local Postgres identifiers and a generated hex password")
    if len(jwt) < 32 or jwt == "replace-with-a-long-random-secret":
        raise ValueError("Generate a private development JWT secret")
    if password == "change-me-locally":
        raise ValueError("Generate a private development database password")
    kube = ["kubectl", "--kubeconfig", str(kubeconfig), "--context", "kind-idea-validator"]
    nodes = subprocess.check_output(kube + ["get", "nodes", "-o", "name"], text=True).split()
    if nodes != ["node/idea-validator-control-plane"]:
        raise RuntimeError("Unexpected cluster identity")
    subprocess.run(kube + ["apply", "-f", "k8s/namespace.yaml"], check=True)
    kube += ["-n", "idea-validator"]
    # Pass secret data through stdin so credentials stay out of the process arguments.
    import base64
    import json

    def create(name: str, values: dict[str, str]) -> None:
        found = subprocess.check_output(
            kube + ["get", "secret", name, "--ignore-not-found", "-o", "name"]
        )
        if found.strip():
            print(f"Preserved existing {name}")
            return
        data = {key: base64.b64encode(value.encode()).decode() for key, value in values.items()}
        payload = {"apiVersion": "v1", "kind": "Secret", "metadata": {"name": name}, "data": data}
        subprocess.run(kube + ["create", "-f", "-"], input=json.dumps(payload).encode(), check=True)

    create("postgres-auth", {"POSTGRES_USER": user, "POSTGRES_DB": db, "POSTGRES_PASSWORD": password})
    create("gateway-auth", {
        "DATABASE_URL": f"postgresql+psycopg://{user}:{password}@postgres:5432/{db}",
        "JWT_SECRET": jwt,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", default=Path(".env"), type=Path)
    parser.add_argument("--kubeconfig", type=Path)
    args = parser.parse_args()
    values = local_configuration(args.env_file)
    if args.kubeconfig:
        create_cluster_secrets(args.kubeconfig.resolve(), values)
