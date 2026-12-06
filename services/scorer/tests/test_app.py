import importlib.util
import json
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

spec = importlib.util.spec_from_file_location(
    "scorer_app", Path(__file__).parents[1] / "app.py"
)
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


def request():
    return app.ScoreRequest(
        rubric="risk@v1",
        dimension="risk",
        idea={"title": "Demo", "description": "A test idea"},
        profile={
            "hours_per_week": 8,
            "weeks_available": 8,
            "team_size": 1,
            "skills": ["Python"],
            "goal": "portfolio",
        },
        evidence=[
            {
                "evidence_id": "card_0001#c0",
                "quote": "Public data only",
                "source": "github",
                "url": "https://github.com/",
            }
        ],
    )


def output(value=4):
    return {
        "score": value,
        "confidence": 0.7,
        "evidence_ids": ["card_0001#c0"],
        "reason": "Public data only",
    }


def test_retry_and_success(monkeypatch):
    responses = iter(["broken", json.dumps(output())])
    calls = []

    def fake(messages):
        calls.append(list(messages))
        return next(responses)

    monkeypatch.setattr(app, "generate", fake)
    result = app.score(request())
    assert result == {
        **output(),
        "rubric_version": "risk@v1",
        "model": "scorer-lora@v1",
    }
    assert len(calls) == 2
    assert (
        calls[0][0]["content"]
        == "Score the idea on risk using rubric risk@v1. Reply with JSON only."
    )


@pytest.mark.parametrize("value", [-1, 5.5, 3.25, True])
def test_invalid_scores_abstain(monkeypatch, value, caplog):
    monkeypatch.setattr(app, "generate", lambda messages: json.dumps(output(value)))
    monkeypatch.setattr(app, "provider", lambda: None)
    result = app.score(request())
    assert result["score"] is None and result["evidence_ids"] == []
    assert "fallback=abstain" in caplog.text


def test_hallucinated_ids(monkeypatch):
    fake = {**output(), "evidence_ids": ["card_fake#c0"]}
    monkeypatch.setattr(app, "generate", lambda messages: json.dumps(fake))
    monkeypatch.setattr(app, "provider", lambda: None)
    assert app.score(request())["score"] is None


def test_hosted_fallback(monkeypatch, caplog):
    monkeypatch.setattr(app, "generate", lambda messages: "bad")
    monkeypatch.setattr(app, "provider", lambda: "openai")
    monkeypatch.setattr(
        app,
        "hosted_generate",
        lambda messages, **kwargs: {"text": json.dumps(output())},
    )
    assert app.score(request())["score"] == 4
    assert "fallback=hosted" in caplog.text


def test_ready_means_loaded(monkeypatch):
    monkeypatch.setattr(app, "_MODEL", None)
    with pytest.raises(HTTPException) as exc:
        app.ready()
    assert exc.value.status_code == 503
    monkeypatch.setattr(app, "_MODEL", object())
    assert app.ready()["status"] == "ready"


def test_rubric_mismatch():
    data = request().model_dump()
    data["rubric"] = "learning@v1"
    with pytest.raises(ValidationError):
        app.ScoreRequest(**data)
