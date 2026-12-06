"""Drive the local Jenkins job and retain the server's actual results."""

import argparse
import base64
import http.cookiejar
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = "http://127.0.0.1:8080"
JOB = "/job/phase4-delivery"
REPORTS = Path("/phase4-records")
HISTORY = REPORTS / "jenkins-results.json"


def opener():
    password = Path("/phase4-credentials/admin").read_text().strip()
    token = base64.b64encode(f"phase4-local:{password}".encode()).decode()
    client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    client.addheaders = [("Authorization", f"Basic {token}")]
    return client


def wait_for(read, ready, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            value = read()
        except OSError as error:
            if isinstance(error, urllib.error.HTTPError) and error.code not in (404, 503):
                raise
        else:
            if ready(value):
                return value
        time.sleep(5)
    raise TimeoutError("Jenkins stage did not finish within its verification window")


def json_get(client, path):
    with client.open(ROOT + path, timeout=15) as response:
        return json.load(response)


def queue_build(client, mode):
    crumb = json_get(client, "/crumbIssuer/api/json")
    form = urllib.parse.urlencode({"MODE": mode}).encode()
    request = urllib.request.Request(
        ROOT + JOB + "/buildWithParameters", data=form,
        headers={crumb["crumbRequestField"]: crumb["crumb"]},
    )
    with client.open(request, timeout=15) as response:
        queue = urllib.parse.urlsplit(response.headers["Location"]).path
    entry = wait_for(lambda: json_get(client, queue + "api/json"), lambda item: item.get("executable"), 120)
    return entry["executable"]["number"]


def collect_build(client, mode, number):
    path = f"{JOB}/{number}"
    print(f"Jenkins build #{number}: {mode}", flush=True)
    build = wait_for(lambda: json_get(client, path + "/api/json"), lambda row: row["result"], 7950)
    for suffix, filename in (("/consoleText", "console.log"), ("/api/json", "build.json"), ("/wfapi/describe", "stages.json")):
        with client.open(ROOT + path + suffix, timeout=20) as response:
            (REPORTS / f"{number}-{filename}").write_bytes(response.read())
    preserve = {"images.json", "workloads.json", "canary-failure-pods.json", "canary-recovered.json"}
    for artifact in build.get("artifacts", []):
        filename = artifact["fileName"]
        if filename in preserve or filename.startswith(("scan-", "evaluation-", "behavior-")) or filename in {"revision", "snapshot", "tree"}:
            relative = urllib.parse.quote(artifact["relativePath"])
            with client.open(f"{ROOT}{path}/artifact/{relative}", timeout=25) as response:
                (REPORTS / f"{number}-{filename}").write_bytes(response.read())
    print(f"Jenkins build #{number} finished {build['result']}", flush=True)
    return build["result"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("delivery", "rollback", "verify", "evaluation", "behavior"), default="verify")
    parser.add_argument("--delivery-build", type=int, help="Collect an existing Jenkins delivery instead of scheduling it again")
    args = parser.parse_args()
    try:
        with socket.create_connection(("github.com", 443), timeout=4):
            raise RuntimeError("Jenkins can reach GitHub from its internal network")
    except OSError:
        print("Jenkins direct GitHub egress blocked", flush=True)

    client = opener()
    wait_for(lambda: json_get(client, JOB + "/api/json"), lambda row: row.get("buildable"), 150)
    previous = json.loads(HISTORY.read_text()) if HISTORY.is_file() else []
    expected_results = {"delivery": "SUCCESS", "rollback": "FAILURE", "evaluation": "SUCCESS", "behavior": "SUCCESS"}
    modes = ("delivery", "rollback") if args.mode == "verify" else (args.mode,)
    for mode in modes:
        expected = expected_results[mode]
        number = args.delivery_build if mode == "delivery" and args.delivery_build else queue_build(client, mode)
        result = collect_build(client, mode, number)
        previous.append({"mode": mode, "expected": expected, "actual": result, "build": number})
        HISTORY.write_text(json.dumps(previous, indent=2) + "\n")
        if result != expected:
            raise RuntimeError(f"Build #{number} finished {result}; expected {expected}")
        if mode == "rollback":
            console = (REPORTS / f"{number}-console.log").read_text()
            if "Controlled image pull failure reproduced; rollback and application smoke passed" not in console:
                raise RuntimeError("Failed build lacks the controlled rollout and recovery evidence")


if __name__ == "__main__":
    main()
