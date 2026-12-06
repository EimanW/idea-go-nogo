"""Build and scan exact build inputs, then publish only to the Phase 4 registry."""

import argparse
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

REGISTRY = "localhost:5014"
METADATA = Path("phase4-evidence/images.json")
# Each reusable tag is from verified work. Include every tracked file in its build context.
IMAGES = {
    "gateway": ("ccc2789b0886cded26c35980b33e830a7a6bdd83", "services/gateway/Dockerfile", ".", ["services/gateway", "services/verdict", "shared/schemas", "services/__init__.py"]),
    "verdict": ("ccc2789b0886cded26c35980b33e830a7a6bdd83", "services/verdict/Dockerfile", ".", ["services/verdict", "shared/schemas"]),
    "ui": ("8eb6f25281e371e0ec7d039b39ed6c93493ab577", "services/ui/Dockerfile", "services/ui", ["services/ui"]),
    "tools": ("9a8cf81f22029cca93e02238f8560bdc8af05112", "services/tools/Dockerfile", ".", ["services/tools", "shared/schemas", "services/__init__.py"]),
    "scouts": ("9a8cf81f22029cca93e02238f8560bdc8af05112", "services/scouts/Dockerfile", ".", ["services/scouts", "shared/schemas", "services/__init__.py", "config/acquisition-daily.json"]),
    "kb": ("0d8fa26643b493dd0bed10cd32e37b5cca1828da", "services/kb/Dockerfile", ".", ["services/kb", "shared/schemas", "services/__init__.py", "jobs/ingestion"]),
    "postgres-vector": ("0d8fa26643b493dd0bed10cd32e37b5cca1828da", "platform/kb/postgres.Dockerfile", ".", ["platform/kb/postgres.Dockerfile", "platform/kb/postgres.Dockerfile.dockerignore"]),
    "orchestrator": (None, "services/orchestrator/Dockerfile", ".", []),
    "scorer": (None, "services/scorer/Dockerfile", ".", []),
}
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
DOCKER = ("docker", "--context", "desktop-linux") if os.name == "nt" else ("docker",)
MANIFEST_MEDIA_TYPE = (
    "application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, "
    "application/vnd.docker.distribution.manifest.list.v2+json, "
    "application/vnd.docker.distribution.manifest.v2+json"
)


def run(*command, timeout=600, **options):
    return subprocess.run(command, check=True, timeout=timeout, **options)


def output(*command):
    return run(*command, capture_output=True, text=True).stdout.strip()


def docker_has_image(tag):
    return subprocess.run(
        (*DOCKER, "image", "inspect", tag), capture_output=True, timeout=15
    ).returncode == 0


def build(revision, snapshot, images):
    if snapshot and not re.fullmatch(r"[0-9a-f]{64}", snapshot):
        raise RuntimeError("Candidate snapshot must be a SHA-256")
    dirty = run("git", "status", "--porcelain", capture_output=True, text=True).stdout
    if dirty and (not snapshot or any(line[1] != " " or line[:2] == "??" for line in dirty.splitlines())):
        raise RuntimeError("Use a clean commit or a verified, staged Jenkins snapshot")
    tag = f"{revision}-local-{snapshot[:16]}" if snapshot else revision
    records = {}
    for name, (known, dockerfile, context, paths) in images.items():
        cached = f"idea-{name}:{known}"
        target = f"idea-{name}:{tag}"
        reusable = known and not output("git", "diff", "--name-only", known, "--", *paths)
        source = known if reusable and docker_has_image(cached) else tag
        if source == known:
            run(*DOCKER, "tag", cached, target)
        else:
            args = () if name == "ui" else ("-f", dockerfile)
            # A cold CPU scorer build compiles llama.cpp on the operator's machine.
            timeout = 1800 if name == "scorer" else 600
            run(*DOCKER, "build", "--tag", target, *args, context, timeout=timeout)
        records[name] = {
            "revision": revision, "snapshot": snapshot, "tag": tag, "build_source": source, "local_tag": target,
            "image_id": output(*DOCKER, "image", "inspect", "--format", "{{.Id}}", target),
        }
    return records


def scan_one(name, row):
    scan_args = (
        "--cache-backend", "memory",
        "--skip-db-update", "--offline-scan", "--skip-version-check", "--no-progress",
        "--scanners", "vuln,secret", "--severity", "HIGH,CRITICAL", "--exit-code", "1",
    )
    report = METADATA.parent / f"scan-{name}.json"
    if os.name == "nt":
        cache = Path(os.environ["PHASE4_TRIVY_CACHE"]).resolve(strict=True)
        archive = METADATA.parent / f"{name}.tar"
        try:
            run(*DOCKER, "save", "--output", str(archive), row["local_tag"])
            run(
                *DOCKER, "run", "--rm", "--network", "none",
                "--mount", f"type=bind,source={cache},target=/db,readonly",
                "--mount", f"type=bind,source={METADATA.parent.resolve()},target=/scan",
                "aquasec/trivy:0.69.3@sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c",
                "image", "--cache-dir", "/db", *scan_args, "--input", f"/scan/{archive.name}",
                "--format", "json", "--output", f"/scan/{report.name}",
            )
        finally:
            archive.unlink(missing_ok=True)
    else:
        run(
            "trivy", "image", "--image-src", "docker", *scan_args,
            "--format", "json", "--output", str(report), row["local_tag"],
        )


def scan(records):
    blocked = []
    for name, row in records.items():
        try:
            scan_one(name, row)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            row["scan"] = "failed"
            blocked.append(name)
        else:
            row["scan"] = "passed"
    return blocked


def registry_request(name, target):
    registry_api = "127.0.0.1:5014" if os.name == "nt" else "idea-phase4-registry:5000"
    request = urllib.request.Request(
        f"http://{registry_api}/v2/idea-{name}/manifests/{target}",
        headers={"Accept": MANIFEST_MEDIA_TYPE},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.headers.get("Docker-Content-Digest", ""), json.load(response)


def publish(records):
    for name, row in records.items():
        if row.get("scan") != "passed":
            raise RuntimeError(f"Image scan required for {name}")
        if output(*DOCKER, "image", "inspect", "--format", "{{.Id}}", row["local_tag"]) != row["image_id"]:
            raise RuntimeError(f"Local image changed after scan: {name}")
        try:
            digest, body = registry_request(name, row["tag"])
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            local_ref = f"{REGISTRY}/{row['local_tag']}"
            run(*DOCKER, "tag", row["local_tag"], local_ref)
            run(*DOCKER, "push", local_ref)
            digest, body = registry_request(name, row["tag"])
        if not DIGEST.fullmatch(digest):
            raise RuntimeError(f"Invalid digest for {name}")
        image_digests = {digest, body.get("config", {}).get("digest")}
        for child in body.get("manifests", []):
            if child.get("platform", {}).get("os") == "linux":
                child_digest, manifest = registry_request(name, child["digest"])
                image_digests.update((child_digest, manifest.get("config", {}).get("digest")))
        # Docker's image ID can identify the manifest, index or config depending on its image store.
        if row["image_id"] not in image_digests:
            raise RuntimeError(f"Immutable tag already points at different content: {name}")
        row["manifest_digest"] = digest
        row["deployment_ref"] = f"{REGISTRY}/idea-{name}@{digest}"
        print(f"{name} {row['revision']} {row['build_source']} {digest}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("build", "scan", "publish"))
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--scorer", action="store_const", const="scorer", dest="image",
                       help="Work only on the independent M10 image")
    scope.add_argument("--orchestrator", action="store_const", const="orchestrator", dest="image",
                       help="Work only on the orchestrator/evaluation image")
    args = parser.parse_args()
    if args.image:
        images = {args.image: IMAGES[args.image]}
        metadata = METADATA.with_name(f"{args.image}-images.json")
    else:
        images = {name: source for name, source in IMAGES.items() if name != "scorer"}
        metadata = METADATA
    metadata.parent.mkdir(exist_ok=True)
    blocked = []
    if args.stage == "build":
        revision = output("git", "rev-parse", "HEAD")
        records = build(revision, os.environ.get("PHASE4_SNAPSHOT"), images)
    else:
        records = json.loads(metadata.read_text(encoding="utf-8"))
        if records.keys() != images.keys():
            raise SystemExit("Image receipt scope differs from this command. Run the matching build first.")
        if args.stage == "scan":
            blocked = scan(records)
        else:
            publish(records)
    metadata.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    if blocked:
        raise SystemExit(f"Required image scan failed: {', '.join(blocked)}")


if __name__ == "__main__":
    main()
