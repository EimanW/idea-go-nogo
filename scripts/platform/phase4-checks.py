"""Check real service contracts, default-deny, scheduled Jobs and resource use."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from phase4_deploy import EVIDENCE, NS, apply, data, kube, pg

CONNECTIVITY = """
import json, socket, sys
host, port, allow = sys.argv[1:]
try:
    with socket.create_connection((host, int(port)), timeout=4):
        reachable = True
except OSError:
    reachable = False
print(json.dumps({"host": host, "port": port, "allowed": reachable}))
if reachable != (allow == "True"):
    raise SystemExit("Unexpected network result")
"""
CONTRACT = """
import json, sys
from urllib.parse import quote
from urllib.request import Request, urlopen

def get(url, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    request = Request("http://" + url, data=body, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=45) as response:
        return json.load(response)

scout = get("scouts:8000/scout", {
    "idea_title": "Open source task scheduling",
    "description": "A student project to schedule work, deadlines and collaborative team tasks."
})
assert scout["evidence"] and any(row["successful"] for row in scout["sources"].values()), scout["sources"]
print(json.dumps({"scout_status": scout["status"], "scout_sources": scout["sources"]}), flush=True)

coverage = get("kb:8000/coverage")
assert coverage["cards"] >= 2401 and len(coverage["sources"]) == 3
assert coverage["niches"] and all(row["latest_fetched_at"] for row in coverage["sources"])
print(json.dumps({"cards": coverage["cards"], "active_chunks": coverage["active_chunks"],
                  "sources": coverage["sources"]}), flush=True)

cards = get("kb:8000/cards?sources=github&limit=1")
assert cards["next_after"] and any(row["source"] == "github" for row in cards["items"][0]["sources"])
other = get("kb:8000/cards?sources=github&limit=1&after=" + cards["next_after"])
assert cards["items"][0]["card"]["id"] != other["items"][0]["card"]["id"]
rows = get("kb:8000/search", {"query": "task scheduling and teamwork", "k": 4, "sources": ["github"]})
assert rows["evidence"] and all(row["source"] == "github" for row in rows["evidence"])
for row in rows["evidence"]:
    resolved = get("kb:8000/evidence/" + quote(row["evidence_id"], safe=""))
    assert resolved["evidence"]["url"] == row["url"] and resolved["active"]
historical = get("kb:8000/evidence/" + quote(sys.argv[1], safe=""))
assert historical["active"] and historical["resolved_card_id"]
print(json.dumps({"current_citations": [row["evidence_id"] for row in rows["evidence"]],
                  "historical_citation": historical["evidence"]["evidence_id"],
                  "historical_card": historical["resolved_card_id"]}), flush=True)
"""
TOOLS = """
import json
from urllib.request import Request, urlopen

queries = {"hackernews": "workflow automation", "github": "study planner", "stackexchange": "python"}
for source, query in queries.items():
    data = json.dumps({"source": source, "query": query, "limit": 2}).encode()
    request = Request("http://127.0.0.1:8000/search", data=data, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=26) as response:
        result = json.load(response)
    print(json.dumps({"source": source, "status": result["status"],
                      "records": len(result["records"]), "cache_hit": result["cache_hit"]}), flush=True)
    if result["status"] not in {"ok", "empty"} or result["cache_hit"]:
        raise SystemExit("The direct request did not reach the provider successfully")
"""


def check_network(probe):
    cases = [
        ("deploy/tools", "1.1.1.1", 443, True),
        ("deploy/tools", "redis", 6379, True),
        ("deploy/scouts", "tools", 8000, True),
        ("deploy/gateway", "postgres", 5432, True),
        ("deploy/gateway", "redis", 6379, True),
        ("deploy/kb", "postgres", 5432, True),
        ("deploy/gateway", "orchestrator", 8000, True),
        ("deploy/orchestrator", "kb", 8000, True),
        ("deploy/orchestrator", "scouts", 8000, True),
        ("deploy/orchestrator", "verdict", 8000, True),
        ("deploy/gateway", "1.1.1.1", 443, False),
        ("deploy/scouts", "1.1.1.1", 443, False),
        ("deploy/kb", "1.1.1.1", 443, False),
        ("deploy/orchestrator", "1.1.1.1", 443, False),
        (f"pod/{probe}", "postgres", 5432, False),
        (f"pod/{probe}", "redis", 6379, False),
    ]

    def probe_connection(item):
        target, host, port, allow = item
        try:
            response = data("exec", target, "--", "python", "-c", CONNECTIVITY, host, str(port), str(allow))
        except subprocess.CalledProcessError as error:
            return {"target": target, "host": host, "port": port, "expected": allow, "passed": False,
                    "response": error.stdout, "error": error.stderr}
        return {"target": target, **json.loads(response), "expected": allow, "passed": True}

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(probe_connection, cases))
    (EVIDENCE / "policy.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results), flush=True)
    if not all(item["passed"] for item in results):
        raise RuntimeError("A real network probe did not match the expected policy")


def probe_pod(name, image):
    apply({
        "apiVersion": "v1", "kind": "Pod",
        "metadata": {"name": name, "namespace": NS, "labels": {
            "app": "orchestrator", "purpose": "phase4-contract-client",
        }},
        "spec": {
            "activeDeadlineSeconds": 600, "restartPolicy": "Never", "automountServiceAccountToken": False,
            "securityContext": {"runAsNonRoot": True, "runAsUser": 10001, "runAsGroup": 10001},
            "containers": [{"name": "client", "image": image,
                            "command": ["python", "-c", "import time; time.sleep(540)"],
                            "volumeMounts": [{"name": "acquisition", "mountPath": "/data", "readOnly": True}],
                            "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}}}],
            "volumes": [{"name": "acquisition", "persistentVolumeClaim": {"claimName": "scout-acquisition"}}],
        },
    })
    kube("wait", "--for=condition=ready", f"pod/{name}", "--timeout=85s")


def scheduled_jobs(run_id, probe):
    name = f"phase4-scout-{run_id}"
    output = f"/data/phase4-scheduled-{run_id}"
    collection = json.loads(data(
        "create", "job", name, "--from=cronjob/scout-collection", "--dry-run=client", "-o", "json",
    ))
    collection["spec"]["activeDeadlineSeconds"] = 180
    collection["spec"]["template"]["spec"]["containers"][0]["args"] = [
        "--queries", "/app/config/acquisition-daily.json", "--output", output, "--pages", "1",
        "--page-size", "4", "--max-records", "12", "--max-requests-per-source", "1",
        "--minimum-matches", "0",
    ]
    apply(collection)
    kube("wait", "--for=condition=complete", f"job/{name}", "--timeout=190s")
    collection_log = data("logs", f"job/{name}")
    (EVIDENCE / "scheduled-scout.log").write_text(collection_log, encoding="utf-8")
    print(collection_log, flush=True)
    summary = json.loads(collection_log.splitlines()[-1])
    assert summary["event"] == "collection_summary"
    assert not summary["failed_pages"] and 1 <= sum(summary["records"].values()) <= 12

    # Keep the accepted full KB unchanged. The full replay already exercises the verified Job template.
    before = pg("SELECT count(*) FROM kb.cards;").strip()
    replay_name = f"phase4-collection-replay-{run_id}"
    replay = json.loads(json.dumps(collection))
    replay["metadata"]["name"] = replay_name
    apply(replay)
    kube("wait", "--for=condition=complete", f"job/{replay_name}", "--timeout=190s")
    replay_log = data("logs", f"job/{replay_name}")
    (EVIDENCE / "scheduled-scout-replay.log").write_text(replay_log, encoding="utf-8")
    print(replay_log, flush=True)
    replay_summary = json.loads(replay_log.splitlines()[-1])
    export_check = """
import json, sys
from pathlib import Path
rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
identities = {(row["source"], row["source_id"]) for row in rows}
assert len(identities) == len(rows) == int(sys.argv[2])
print(f"{len(rows)} unique records from the checkpointed PVC export")
"""
    total = sum(replay_summary["records"].values())
    assert not replay_summary["failed_pages"] and 1 <= total <= 12
    print(data("exec", f"pod/{probe}", "--", "python", "-c", export_check,
               f"{output}/records.jsonl", str(total)), flush=True)
    assert pg("SELECT count(*) FROM kb.cards;").strip() == before


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--stage", choices=("all", "policy", "contracts", "schedules", "metrics"), default="all")
    args = parser.parse_args()
    images = json.loads((EVIDENCE / "images.json").read_text(encoding="utf-8"))
    probe = f"phase4-contract-client-{args.run_id}"
    if args.stage != "metrics":
        probe_pod(probe, images["scouts"]["deployment_ref"])
    if args.stage in ("all", "policy"):
        check_network(probe)
        ingestion = json.loads(data("create", "job", f"phase4-ingestion-policy-{args.run_id}",
                                    "--from=cronjob/kb-ingestion", "--dry-run=client", "-o", "json"))
        ingestion["spec"]["activeDeadlineSeconds"] = 80
        ingestion["spec"]["template"]["spec"]["containers"][0]["command"] = [
            "python", "-c", CONNECTIVITY, "1.1.1.1", "443", "False",
        ]
        apply(ingestion)
        target = "job/" + ingestion["metadata"]["name"]
        kube("wait", "--for=condition=complete", target, "--timeout=90s")
        (EVIDENCE / "ingestion-policy.log").write_text(data("logs", target), encoding="utf-8")
    if args.stage in ("all", "contracts"):
        verify_contracts(probe)
    if args.stage in ("all", "schedules"):
        scheduled_jobs(args.run_id, probe)
    if args.stage in ("all", "metrics"):
        capture_metrics()


def verify_contracts(probe):
    historical = pg("SELECT evidence_id FROM kb.citations WHERE exclusion IS NULL ORDER BY evidence_id LIMIT 1;").strip()
    for filename, program, target, values in (
        ("contracts.log", CONTRACT, f"pod/{probe}", (historical,)),
        ("sources.log", TOOLS, "deploy/tools", ()),
    ):
        with (EVIDENCE / filename).open("w", encoding="utf-8") as stream:
            kube("exec", target, "--", "python", "-c", program, *values, stdout=stream, text=True)
        print((EVIDENCE / filename).read_text(encoding="utf-8"), flush=True)


def capture_metrics():
    for filename, command in (
        ("top-pods.txt", ("top", "pods", "--containers")),
        ("top-nodes.txt", ("top", "nodes")),
        ("scaling-schedules.txt", ("get", "hpa,cronjob,pvc")),
    ):
        result = data(*command)
        (EVIDENCE / filename).write_text(result, encoding="utf-8")
        print(result, flush=True)


if __name__ == "__main__":
    main()
