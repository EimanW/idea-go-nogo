"""Exercise the deployed starter from the same URL used by the browser."""

import argparse
import json
import secrets
from urllib.request import Request, urlopen


def smoke(origin: str, ingress_host: str = "") -> None:
    api = origin.rstrip("/") + "/api"
    ingress_headers = {"Host": ingress_host} if ingress_host else {}

    def send(path: str, body: dict | None = None, token: str = "", method: str = "GET"):
        headers = {**ingress_headers, "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = None if body is None else json.dumps(body).encode()
        return urlopen(Request(api + path, data=data, headers=headers, method=method), timeout=15)

    def result(path: str, body: dict | None = None, token: str = "", method: str = "GET"):
        with send(path, body, token, method) as response:
            return json.load(response)

    def require(condition: bool, detail: str) -> None:
        if not condition:
            raise RuntimeError(detail)

    with urlopen(Request(origin, headers=ingress_headers), timeout=10) as response:
        require(b'id="root"' in response.read(), "React document unavailable")
    config_request = Request(origin.rstrip("/") + "/config.js", headers=ingress_headers)
    with urlopen(config_request, timeout=10) as response:
        require(b'API_BASE_URL: "/api"' in response.read(), "UI runtime configuration unavailable")
    require(result("/ready") == {"status": "ready", "database": "ready", "redis": "ready"},
            "Gateway dependencies unavailable")
    credentials = {"email": f"smoke-{secrets.token_hex(8)}@example.test",
                   "password": secrets.token_urlsafe(24)}
    result("/auth/register", credentials, method="POST")
    token = result("/auth/login", credentials, method="POST")["access_token"]
    user_id = result("/auth/whoami", token=token)["user_id"]
    profile = {
        "user_id": user_id, "skills": ["python"], "hours_per_week": 10, "weeks_available": 12,
        "team_size": 2, "compute": "laptop", "goal": "portfolio", "interests": ["education"],
    }
    result("/profile", profile, token, "PUT")
    require(result("/profile", token=token)["profile"] == profile, "Profile did not round-trip")
    run = result("/discover", {"query": "education tools"}, token, "POST")
    run_path = f"/runs/{run['run_id']}"
    with send(run_path + "/events", token=token) as stream:
        require(stream.headers.get_content_type() == "text/event-stream", "Missing SSE content type")
        event_types = []
        for line in stream:
            if not line.startswith(b"data: "):
                continue
            event_type = json.loads(line[6:])["type"]
            event_types.append(event_type)
            if event_type == "approval_needed":
                result(run_path + "/approve", {"approve": True}, token, "POST")
            if event_type in {"done", "error"}:
                break
    require("agent_started" in event_types and "approval_needed" in event_types
            and event_types[-1] == "done", f"Unexpected SSE states: {event_types}")
    ideas = result(run_path, token=token)["result"]["ideas"]
    require(len(ideas) == 4, "Expected four simulated ideas")
    print(f"PASS UI, database, Redis, registration, login and stored profile at {origin}")
    print(f"PASS fake-mode Discover: {len(ideas)} simulated ideas; streamed {', '.join(event_types)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", help="UI origin (for example http://localhost:8080)")
    parser.add_argument("--ingress-host", default="", help="Host header for a local Ingress rule")
    args = parser.parse_args()
    smoke(args.origin, args.ingress_host)
