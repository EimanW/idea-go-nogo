import json
import sys
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from scripts.make_dataset import DOMAINS, build, label_rubric
from src.core import DIMS, extract_json, metrics, validate_scores, verdict


def scores(value):
    return {d: {"score": value, "reason": "signal"} for d in DIMS}


def test_dataset():
    splits, manifest = build()
    assert splits == build()[0]
    seen = set()
    for split, n in [("train", 120), ("valid", 15), ("test", 25)]:
        disk = [
            json.loads(s)
            for s in (BASE / f"data/{split}.jsonl").read_text().splitlines()
        ]
        assert disk == splits[split]
        assert len(disk) == n
        assert {m["domain"] for m in manifest if m["split"] == split} == set(DOMAINS)
        for row in disk:
            messages = row["messages"]
            assert [m["role"] for m in messages] == ["system", "user", "assistant"]
            text = messages[1]["content"]
            assert text not in seen
            seen.add(text)
            inputs = json.loads(text)
            gold = validate_scores(json.loads(messages[2]["content"]))
            assert gold == label_rubric(**inputs) == label_rubric(**inputs)
    assert len(seen) == 160


def test_extractor():
    good = scores(3.5)
    good["risk"]["reason"] = "literal } brace and { opening"
    encoded = json.dumps(good)
    assert extract_json(encoded) == good
    assert extract_json("Here:\n```json\n" + encoded + "\n``` extra") == good
    for bad in ["broken", '{"a": 3}', encoded[:-1], "[]", "{} " + encoded]:
        assert extract_json(bad) is None


@pytest.mark.parametrize("bad", [True, 0, 5.5, 3.1, float("nan"), "3"])
def test_bad_score(bad):
    assert extract_json(json.dumps(scores(bad))) is None


def test_metrics():
    actual = metrics([scores(3), scores(4), scores(1)], [scores(3.5), scores(4), None])
    assert actual["overall_mae"] == 1.5
    assert actual["json_valid_rate"] == pytest.approx(2 / 3)
    assert actual["within_0_5_accuracy"] == pytest.approx(2 / 3)
    assert actual["verdict_agreement"] == pytest.approx(1 / 3)
    assert actual["confusion_matrix"] == [[1, 0, 0], [1, 0, 0], [0, 0, 0]]
    assert actual["invalid_by_gold"] == {"GO": 0, "PIVOT": 0, "NO-GO": 1}
    assert verdict(scores(3.5)) == "GO"
    assert verdict(scores(2.5)) == "PIVOT"
    assert verdict(scores(2)) == "NO-GO"


def test_missing_adapter(monkeypatch, tmp_path):
    from src.scorer import score_idea

    monkeypatch.setenv("M10_ADAPTER_PATH", str(tmp_path / "missing"))
    assert score_idea("Example", "Description", {}) is None
