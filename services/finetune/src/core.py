"""Pure benchmark contract, parsing and metrics; no model imports."""

import json
import math
import sys
from pathlib import Path
from typing import Any, TypedDict, cast

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "shared/schemas"))
from schemas.models import Dimension

DIMS = tuple(d.value for d in Dimension)
WEIGHTS = (15, 15, 15, 25, 10, 20)
VERDICTS = ("GO", "PIVOT", "NO-GO")
SYSTEM = (
    "Score this student project. Return ONLY a JSON object with exactly these keys: "
    + ", ".join(DIMS)
    + ". Each value has score (1 to 5 in 0.5 steps, higher is "
    "better) and reason (one short sentence). High competition means weak competition; "
    "high risk means low risk. Consider demand evidence, competitors, niche, scope, "
    "capacity, sensitive data, and learning opportunities."
)


class ScoreReason(TypedDict):
    score: float
    reason: str


Scores = dict[str, ScoreReason]


def validate_scores(obj: Any) -> Scores:
    if not isinstance(obj, dict) or set(obj) != set(DIMS):
        raise ValueError("Expected exactly six dimensions")
    for value in obj.values():
        if not isinstance(value, dict) or set(value) != {"score", "reason"}:
            raise ValueError("Expected score and reason")
        score = value["score"]
        if (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not math.isfinite(score)
            or not 1 <= score <= 5
            or score * 2 % 1
        ):
            raise ValueError("Invalid score")
        if not isinstance(value["reason"], str) or not value["reason"].strip():
            raise ValueError("Missing reason")
    return cast(Scores, obj)


def extract_json(text: str) -> Scores | None:
    """Decode the first object, respecting nesting and braces inside strings."""
    try:
        start = text.index("{")
        obj, _ = json.JSONDecoder().raw_decode(text[start:])
        return validate_scores(obj)
    except (ValueError, TypeError):
        return None


def verdict(scores: Scores) -> str:
    total = sum(scores[d]["score"] * w for d, w in zip(DIMS, WEIGHTS)) / 5
    return "GO" if total >= 70 else "NO-GO" if total < 50 else "PIVOT"


def metrics(golds: list[Scores], predictions: list[Scores | None]) -> dict[str, Any]:
    if not golds or len(golds) != len(predictions):
        raise ValueError("Need equal nonempty lists")
    errors: dict[str, list[float]] = {d: [] for d in DIMS}
    matrix = [[0] * 3 for _ in range(3)]
    invalid_by_gold = {v: 0 for v in VERDICTS}
    valid = correct = within = 0
    for gold, pred in zip(golds, predictions):
        validate_scores(gold)
        if pred is not None:
            validate_scores(pred)
            valid += 1
            gv, pv = verdict(gold), verdict(pred)
            matrix[VERDICTS.index(gv)][VERDICTS.index(pv)] += 1
            correct += gv == pv
        else:
            invalid_by_gold[verdict(gold)] += 1
        for d in DIMS:
            error = 4.0 if pred is None else abs(gold[d]["score"] - pred[d]["score"])
            errors[d].append(error)
            within += error <= 0.5
    n = len(golds)
    mae = {d: sum(e) / n for d, e in errors.items()}
    return {
        "n": n,
        "json_valid_rate": valid / n,
        "mae_per_dimension": mae,
        "overall_mae": sum(mae.values()) / 6,
        "within_0_5_accuracy": within / (n * 6),
        "verdict_agreement": correct / n,
        "confusion_matrix": matrix,
        "confusion_labels": list(VERDICTS),
        "invalid_by_gold": invalid_by_gold,
    }
