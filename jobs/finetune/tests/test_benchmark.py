import json
import sys
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from scripts.make_dataset import build, label_rubric
from src.core import DIMS, extract_json, metrics, validate_prediction


def test_dataset():
    splits = build()
    assert splits == build()
    seen_ideas = set()
    all_rows = []
    for split, count in [("train", 258), ("valid", 30), ("test", 72)]:
        rows = [
            json.loads(s)
            for s in (BASE / f"data/{split}.jsonl").read_text().splitlines()
        ]
        assert len(rows) == count
        idea_ids = {r["idea_id"] for r in rows}
        assert not idea_ids & seen_ideas
        seen_ideas |= idea_ids
        all_rows += rows
        for row in rows:
            assert row["hand_checked"] is False
            assert 2 <= len(row["evidence"]) <= 5
            assert (
                row["messages"][0]["content"]
                == f"Score the idea on {row['dimension']} using rubric {row['dimension']}@v1. Reply with JSON only."
            )
            label = json.loads(row["messages"][2]["content"])
            assert (
                label
                == row["label"]
                == label_rubric(
                    row["idea"], row["profile"], row["evidence"], row["dimension"]
                )
            )
            validate_prediction(
                label, {e["evidence_id"] for e in row["evidence"]}, row["dimension"]
            )
    for dim in DIMS:
        assert {
            r["label"]["score"]
            for r in all_rows
            if r["dimension"] == dim and r["label"]["score"] is not None
        } == {i / 2 for i in range(11)}
    assert any(r["label"]["score"] is None for r in all_rows)


def test_extractor():
    obj = {
        "score": 0.0,
        "confidence": 0.7,
        "evidence_ids": ["card_0001#c0"],
        "reason": "contains } brace",
    }
    good = json.dumps(obj)
    assert extract_json("```json\n" + good + "\n```", {"card_0001#c0"}, "risk") == obj
    assert extract_json(good, set(), "risk") is None
    for bad in ["broken", "{}", good[:-1]]:
        assert extract_json(bad, {"card_0001#c0"}, "risk") is None
    obj.update(score=None, evidence_ids=[])
    assert extract_json(json.dumps(obj), set(), "risk") == obj


@pytest.mark.parametrize("value", [True, -1, 5.5, 3.2, float("nan")])
def test_invalid_score(value):
    obj = {"score": value, "confidence": 0.7, "evidence_ids": ["x"], "reason": "why"}
    assert extract_json(json.dumps(obj), {"x"}, "risk") is None


def test_metrics():
    rows = build()["test"][:2]
    for row in rows:
        row["label"]["score"] = 3.0
    good = {
        **rows[0]["label"],
        "score": 4.0,
        "evidence_ids": [rows[0]["evidence"][0]["evidence_id"]],
    }
    outputs = [
        {"text": json.dumps(good), "latency_seconds": 2, "cost_usd": 0},
        {"text": "invalid", "latency_seconds": 4, "cost_usd": 0},
    ]
    actual = metrics(rows, outputs)
    assert actual["overall_mae"] == 3.0
    assert actual["schema_valid_only_mae"] == 1.0
    assert actual["schema_valid_numeric_outputs"] == 1
    assert actual["within_1_accuracy"] == 0.5
    assert actual["json_valid_rate"] == 0.5
    assert actual["schema_valid_rate"] == 0.5
    assert actual["real_evidence_id_share"] == 1.0
    assert actual["mean_latency_seconds"] == 3.0
    assert actual["cost_per_score_usd"] == 0


def test_no_valid_only_mae():
    rows = build()["test"][:1]
    actual = metrics(rows, [{"text": "broken", "latency_seconds": 1, "cost_usd": 0}])
    assert actual["schema_valid_only_mae"] is None
    assert actual["schema_valid_numeric_outputs"] == 0


@pytest.mark.parametrize(("input_score", "expected_score"), [("1.5", 1.5), ("null", None), ("", None)])
def test_human_override(tmp_path, input_score, expected_score):
    import csv

    from scripts.eval import apply_labels

    rows = build()["test"][:1]
    path = tmp_path / "checked.csv"
    with path.open("w") as f:
        writer = csv.DictWriter(
            f, fieldnames=["id", "human_score", "human_reason", "checked"]
        )
        writer.writeheader()
        writer.writerow(
            {
                "id": rows[0]["id"],
                "human_score": input_score,
                "human_reason": "Reviewed",
                "checked": "true",
            }
        )
    updated, count = apply_labels(rows, path)
    assert count == 1 and updated[0]["label"]["score"] == expected_score
    assert updated[0]["hand_checked"] is True


def test_ood_has_new_domains_and_abstentions():
    from scripts.make_ood import build as build_ood

    rows = build_ood()
    assert len(rows) == 60
    assert len({row["idea_id"] for row in rows}) == 10
    assert {row["domain"].casefold() for row in rows}.isdisjoint(
        row["domain"].casefold() for split in build().values() for row in split
    )
    assert any(row["label"]["score"] is None for row in rows)
    assert any(row["label"]["score"] == 5 for row in rows)
    for row in rows:
        assert row["label"] == extract_json(
            row["messages"][2]["content"],
            {card["evidence_id"] for card in row["evidence"]},
            row["dimension"],
        )
