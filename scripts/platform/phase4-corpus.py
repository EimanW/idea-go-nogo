"""Copy and replay the existing verified corpus in the isolated Phase 4 namespace."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from phase4_deploy import EVIDENCE, NS, apply, data, kube, pg

MANIFEST = Path("docs/kb-corpus-manifest.json")
SNAPSHOT = ".cache/sulaim/m6/corpus.json"
MODEL = ".cache/sulaim/m6/model"
COUNTS = """
    SELECT (SELECT count(*) FROM kb.cards),
           (SELECT count(*) FROM kb.sources),
           (SELECT count(*) FROM kb.chunks WHERE active),
           (SELECT count(*) FROM kb.embedding_cache),
           (SELECT count(*) FROM kb.sources WHERE record->'provenance' IS NOT NULL),
           (SELECT count(DISTINCT source) FROM kb.sources),
           (SELECT count(*) FROM pg_indexes WHERE schemaname='kb' AND indexdef LIKE '%USING hnsw%');
"""


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_inputs(source, manifest):
    full = manifest["full_snapshot"]
    paths = {item["path"]: item["sha256"] for item in manifest["inputs"]}
    paths[SNAPSHOT] = full["sha256"]
    model = manifest["model"]
    paths[f"{MODEL}/{model['artifact']}"] = model["weights_sha256"]
    paths[f"{MODEL}/tokenizer.json"] = model["tokenizer_sha256"]
    for relative, expected in paths.items():
        if sha(source / relative) != expected:
            raise RuntimeError(f"Artifact hash mismatch: {relative}")
        print(f"Verified {expected} {relative}", flush=True)


def verify_counts(result, manifest):
    full = manifest["full_snapshot"]
    expected = [
        full["cards"], full["source_records"], full["active_chunks"], full["cached_embeddings"],
        full["source_records"], len(full["cards_by_source"]), 1,
    ]
    actual = [int(value) for value in result.strip().split("|")]
    if actual != expected:
        raise RuntimeError(f"Unexpected corpus counts {actual}; expected {expected}")
    print(f"Verified corpus, attribution and HNSW index: {actual}", flush=True)


def seed(manifest):
    docker = ("docker", "--context", "desktop-linux", "exec", "idea-kb-postgres")
    source = ("-U", "postgres", "-d", "idea_kb_full")
    query = ("psql", "-X", *source, "-Atq", "-v", "ON_ERROR_STOP=1", "-c")
    original = subprocess.check_output((*docker, *query, COUNTS), timeout=30, text=True)
    verify_counts(original, manifest)
    existed = pg("SELECT to_regclass('kb.cards') IS NOT NULL;").strip() == "t"
    if not existed:
        # Read-only export from the verified local store. Transfer directly to the isolated PVC.
        dump = subprocess.check_output(
            (*docker, "pg_dump", *source, "--format=custom", "--no-owner", "--no-acl", "--schema=kb"),
            timeout=150,
        )
        kube("exec", "-i", "postgres-0", "--", "pg_restore", "-U", "postgres", "-d", "idea_go_nogo",
             "--role=kb_writer", "--no-owner", "--no-acl", "--exit-on-error", "--single-transaction", input=dump)
    verify_counts(pg(COUNTS), manifest)
    pg("GRANT USAGE ON SCHEMA kb TO kb_reader; GRANT SELECT ON ALL TABLES IN SCHEMA kb TO kb_reader;")
    evidence = pg("""
        SELECT json_build_object('extension', (SELECT extversion FROM pg_extension WHERE extname='vector'),
                                 'by_source', (SELECT json_object_agg(source, n) FROM
                                   (SELECT source, count(*) AS n FROM kb.sources GROUP BY source) s),
                                 'kb_database_bytes', pg_database_size(current_database()),
                                 'historical_citation', (SELECT evidence_id FROM kb.citations
                                   WHERE exclusion IS NULL ORDER BY evidence_id LIMIT 1));
    """)
    (EVIDENCE / "corpus-storage.json").write_text(evidence, encoding="utf-8")


def replay(source, manifest, run_id):
    images = json.loads((EVIDENCE / "images.json").read_text(encoding="utf-8"))
    stage = f"phase4-corpus-stage-{run_id}"
    pod = {
        "apiVersion": "v1", "kind": "Pod", "metadata": {"name": stage, "namespace": NS},
        "spec": {
            "activeDeadlineSeconds": 300, "restartPolicy": "Never", "automountServiceAccountToken": False,
            "securityContext": {"runAsNonRoot": True, "runAsUser": 10001, "runAsGroup": 10001, "fsGroup": 10001},
            "containers": [{
                "name": "stager", "image": images["scouts"]["deployment_ref"],
                "command": ["python", "-c", "import time; time.sleep(240)"],
                "volumeMounts": [{"name": "data", "mountPath": "/data"}],
                "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}},
            }],
            "volumes": [{"name": "data", "persistentVolumeClaim": {"claimName": "scout-acquisition"}}],
        },
    }
    apply(pod)
    kube("wait", "--for=condition=ready", f"pod/{stage}", "--timeout=90s")
    with (source / SNAPSHOT).open("rb") as payload:
        kube("exec", "-i", stage, "--", "python", "-c",
             "import os, pathlib, shutil, sys; "
             "p = pathlib.Path('/data/phase4-full.json.tmp'); "
             "shutil.copyfileobj(sys.stdin.buffer, p.open('wb')); "
             "os.replace(p, '/data/phase4-full.json')", stdin=payload)
    job_name = f"phase4-corpus-replay-{run_id}"
    raw = data("create", "job", job_name, "--from=cronjob/kb-ingestion", "--dry-run=client", "-o", "json")
    job = json.loads(raw)
    job["spec"]["template"]["spec"]["containers"][0]["command"] = [
        "python", "-m", "jobs.ingestion", "apply", "/data/phase4-full.json",
        "--sha256", manifest["full_snapshot"]["sha256"],
    ]
    apply(job)
    kube("wait", "--for=condition=complete", f"job/{job_name}", "--timeout=205s")
    logs = data("logs", f"job/{job_name}")
    (EVIDENCE / "corpus-replay.log").write_text(logs, encoding="utf-8")
    final = json.loads(logs.splitlines()[-1])
    if any(final[key] != 0 for key in ("new_embeddings", "new_cards", "updated_cards")):
        raise RuntimeError("Full replay changed existing cards or recomputed embeddings")
    verify_counts(pg(COUNTS), manifest)
    print(logs.splitlines()[-1], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("seed", "replay"))
    parser.add_argument("source", type=Path)
    parser.add_argument("--run-id", default="01")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    verify_inputs(args.source, manifest)
    if args.stage == "seed":
        seed(manifest)
    else:
        replay(args.source, manifest, args.run_id)


if __name__ == "__main__":
    main()
