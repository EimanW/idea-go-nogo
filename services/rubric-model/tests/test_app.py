import importlib.util
import json
from pathlib import Path

import pytest
from fastapi import HTTPException

spec = importlib.util.spec_from_file_location(
    "rubric_app", Path(__file__).parents[1] / "app.py"
)
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


def payload(score):
    return {d: {"score": score, "reason": " signal "} for d in app.DIMS}


@pytest.mark.parametrize(
    ("value", "expected"), [(-8, 1), (9, 5), (3.24, 3), (3.25, 3.5)]
)
def test_normalize(value, expected):
    result = app.normalize("```json\n" + json.dumps(payload(value)) + "\n```")
    assert all(v == {"score": expected, "reason": "signal"} for v in result.values())


@pytest.mark.parametrize("value", [True, "3", None, float("nan"), float("inf")])
def test_invalid(value):
    assert app.normalize(json.dumps(payload(value))) is None


def test_broken():
    for text in [None, "no json", "{}", "{broken", "[]"]:
        assert app.normalize(text) is None


def test_retry(monkeypatch):
    responses = iter(["bad", json.dumps(payload(4))])
    calls = []

    def fake(messages):
        calls.append(list(messages))
        return next(responses)

    monkeypatch.setattr(app, "generate", fake)
    assert app.score(
        app.ScoreRequest(title="test", description="idea", profile={})
    ) == app.normalize(json.dumps(payload(4)))
    assert len(calls) == 2
    assert calls[0][0]["content"] == app.SYSTEM
    assert len(calls[1]) == 4


def test_failed_retry(monkeypatch):
    monkeypatch.setattr(app, "generate", lambda messages: "bad")
    with pytest.raises(HTTPException) as exc:
        app.score(app.ScoreRequest(title="test", description="idea", profile={}))
    assert exc.value.status_code == 422
