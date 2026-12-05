"""Evidence-backed M10 contract and prompt shared by training and serving."""

import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "shared/schemas"))
from schemas.models import Dimension, DimensionScore

DIMS = tuple(d.value for d in Dimension)
WEIGHTS = (15, 15, 15, 25, 10, 20)
VERDICTS = ("GO", "PIVOT", "NO-GO")


def messages_for(
    idea: dict, profile: dict, evidence: list[dict], dimension: str
) -> list[dict]:
    if dimension not in DIMS:
        raise ValueError("Unknown dimension")
    system = f"Score the idea on {dimension} using rubric {dimension}@v1. Reply with JSON only."
    profile_text = (
        f"hours={profile['hours_per_week']}, weeks={profile['weeks_available']}, "
        f"team={profile['team_size']}, skills={','.join(profile['skills'])}, goal={profile['goal']}"
    )
    cards = " ".join(
        f"[{e['evidence_id']}] {e['quote']} ({e['source']})" for e in evidence
    )
    user = f"IDEA: {idea['title']}: {idea['description']}\nPROFILE: {profile_text}\nEVIDENCE: {cards}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def first_object(text: str) -> dict | None:
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[text.index("{") :])
        return obj if isinstance(obj, dict) else None
    except (ValueError, TypeError, AttributeError):
        return None


def validate_prediction(obj: Any, allowed_ids: set[str], dimension: str) -> dict:
    if not isinstance(obj, dict) or set(obj) != {
        "score",
        "confidence",
        "evidence_ids",
        "reason",
    }:
        raise ValueError("Expected score, confidence, evidence_ids, reason")
    score, confidence = obj["score"], obj["confidence"]
    if score is not None and (
        isinstance(score, bool)
        or not isinstance(score, (float, int))
        or not math.isfinite(score)
        or not 0 <= score <= 5
        or score * 2 % 1
    ):
        raise ValueError("Score must be null or a 0–5 half step")
    if (
        isinstance(confidence, bool)
        or not isinstance(confidence, (int, float))
        or not math.isfinite(confidence)
        or not 0 <= confidence <= 1
    ):
        raise ValueError("Invalid confidence")
    ids = obj["evidence_ids"]
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        raise ValueError("Invalid evidence list")
    if len(ids) != len(set(ids)) or not set(ids) <= allowed_ids:
        raise ValueError("Unknown or duplicate evidence id")
    if (score is None and ids) or (score is not None and not ids):
        raise ValueError("Unsupported score or nonempty abstention ids")
    if not isinstance(obj["reason"], str) or not obj["reason"].strip():
        raise ValueError("Missing reason")
    DimensionScore(
        dimension=dimension,
        score=score,
        confidence=confidence,
        evidence_ids=ids,
        reason=obj["reason"],
        rubric_version=f"{dimension}@v1",
        model="scorer-lora@v1",
    )
    return obj


def extract_json(text: str, allowed_ids: set[str], dimension: str) -> dict | None:
    try:
        return validate_prediction(first_object(text), allowed_ids, dimension)
    except (ValueError, TypeError):
        return None


def abstain(reason="No valid evidence-backed model response.") -> dict:
    return {"score": None, "confidence": 0.0, "evidence_ids": [], "reason": reason}


def verdict(scores: dict[str, float]) -> str:
    total = sum(scores[d] * w for d, w in zip(DIMS, WEIGHTS)) / 5
    return "GO" if total >= 70 else "NO-GO" if total < 50 else "PIVOT"


def metrics(rows: list[dict], outputs: list[dict]) -> dict:
    if not rows or len(rows) != len(outputs):
        raise ValueError("Need equal nonempty lists")
    errors, by_dim = [], {d: [] for d in DIMS}
    valid_errors = []
    valid_by_dim = {d: [] for d in DIMS}
    valid = syntax = within = real_ids = cited_ids = abstention_correct = (
        abstention_total
    ) = 0
    grouped: dict[str, dict] = {}
    for row, output in zip(rows, outputs):
        gold = row["label"]
        allowed = {e["evidence_id"] for e in row["evidence"]}
        raw = first_object(output["text"])
        syntax += raw is not None
        pred = extract_json(output["text"], allowed, row["dimension"])
        valid += pred is not None
        if raw and isinstance(raw.get("evidence_ids"), list):
            cited_ids += len(raw["evidence_ids"])
            real_ids += sum(
                isinstance(i, str) and i in allowed for i in raw["evidence_ids"]
            )
        if gold["score"] is not None:
            error = (
                5.0
                if pred is None or pred["score"] is None
                else abs(pred["score"] - gold["score"])
            )
            if pred is not None and pred["score"] is not None:
                valid_errors.append(error)
                valid_by_dim[row["dimension"]].append(error)
            errors.append(error)
            by_dim[row["dimension"]].append(error)
            within += error <= 1
        else:
            abstention_total += 1
            abstention_correct += pred is not None and pred["score"] is None
        group = grouped.setdefault(row["idea_id"], {"gold": {}, "pred": {}})
        group["gold"][row["dimension"]] = gold["score"]
        group["pred"][row["dimension"]] = pred["score"] if pred else None
    matrix = [[0] * 3 for _ in range(3)]
    eligible = agreement = invalid_verdicts = 0
    for group in grouped.values():
        if set(group["gold"]) != set(DIMS) or any(
            v is None for v in group["gold"].values()
        ):
            continue
        eligible += 1
        if any(v is None for v in group["pred"].values()):
            invalid_verdicts += 1
            continue
        gv, pv = verdict(group["gold"]), verdict(group["pred"])
        matrix[VERDICTS.index(gv)][VERDICTS.index(pv)] += 1
        agreement += gv == pv
    return {
        "n": len(rows),
        "scored_labels": len(errors),
        "schema_valid_numeric_outputs": len(valid_errors),
        "schema_valid_only_mae": sum(valid_errors) / len(valid_errors)
        if valid_errors
        else None,
        "schema_valid_only_mae_per_dimension": {
            d: sum(v) / len(v) if v else None for d, v in valid_by_dim.items()
        },
        "json_valid_rate": syntax / len(rows),
        "schema_valid_rate": valid / len(rows),
        "overall_mae": sum(errors) / len(errors) if errors else None,
        "mae_per_dimension": {
            d: sum(v) / len(v) if v else None for d, v in by_dim.items()
        },
        "within_1_accuracy": within / len(errors) if errors else None,
        "real_evidence_id_share": real_ids / cited_ids if cited_ids else None,
        "real_evidence_ids": real_ids,
        "cited_evidence_ids": cited_ids,
        "mean_latency_seconds": sum(o["latency_seconds"] for o in outputs)
        / len(outputs),
        "cost_per_score_usd": sum(o.get("cost_usd", 0.0) for o in outputs)
        / len(outputs),
        "abstention_accuracy": abstention_correct / abstention_total
        if abstention_total
        else None,
        "verdict_agreement": agreement / eligible if eligible else None,
        "verdict_eligible_ideas": eligible,
        "invalid_verdicts": invalid_verdicts,
        "confusion_labels": list(VERDICTS),
        "confusion_matrix": matrix,
    }
