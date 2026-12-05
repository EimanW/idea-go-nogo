from fastapi.testclient import TestClient

from services.verdict.src.main import app
from .conftest import build_request


def test_health_ready_and_verdict_endpoints() -> None:
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/ready").json() == {"status": "ready"}
        response = client.post("/verdict", json=build_request().model_dump(mode="json"))
        assert response.status_code == 200
        assert response.json()["score"] == 70.5


def test_whatif_updates_score_and_increments_version() -> None:
    payload = build_request().model_dump(mode="json")
    payload.update({"dimension": "competition", "new_score": 3.0})
    with TestClient(app) as client:
        response = client.post("/whatif", json=payload)
    assert response.status_code == 200
    assert response.json()["version"] == 2
    assert response.json()["score"] == 73.5


def test_invalid_request_is_rejected() -> None:
    payload = build_request().model_dump(mode="json")
    payload["scores"][0]["score"] = 3.25
    with TestClient(app) as client:
        response = client.post("/verdict", json=payload)
    assert response.status_code == 422


def test_whatif_rejects_invalid_score_step() -> None:
    payload = build_request().model_dump(mode="json")
    payload.update({"dimension": "competition", "new_score": 3.25})
    with TestClient(app) as client:
        response = client.post("/whatif", json=payload)
    assert response.status_code == 422
