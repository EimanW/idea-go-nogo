"""Search a small M11 configuration grid with a simplicity bias and fixed holdout."""

import argparse
from dataclasses import dataclass
from itertools import product
import json
from pathlib import Path
from typing import Any

import yaml

from schemas import Dimension
from services.verdict.src.config import VerdictConfig, load_config
from services.verdict.src.engine import calculate_verdict

from .harness import LABELS, ROOT, Observation, Reference, label_status, summarize, write_json


@dataclass(frozen=True)
class Candidate:
    go_delta: float
    no_delta: float
    floor_delta: float
    shift: str

    @property
    def complexity(self) -> int:
        return sum((self.go_delta != 0, self.no_delta != 0, self.floor_delta != 0, self.shift != "none"))

    @property
    def distance(self) -> float:
        return abs(self.go_delta) / 5 + abs(self.no_delta) / 5 + abs(self.floor_delta) * 2 + (self.shift != "none")

    def apply(self, config: VerdictConfig) -> VerdictConfig:
        weights = {key: dict(row) for key, row in config.weights.items()}
        if self.shift != "none":
            move = Dimension.FEASIBILITY if self.shift == "toward_feasibility" else Dimension.RISK
            origin = Dimension.COMPETITION if self.shift == "toward_feasibility" else Dimension.FEASIBILITY
            for row in weights.values():
                row[origin] -= 5
                row[move] += 5
        ts = config.thresholds
        return VerdictConfig.model_validate({
            **config.model_dump(), "weights": weights,
            "weights_version": "w2" if self.shift != "none" else config.weights_version,
            "thresholds": {**ts.model_dump(), "T_go": ts.T_go + self.go_delta,
                           "T_no": ts.T_no + self.no_delta, "floor": ts.floor + self.floor_delta},
        })

    def details(self) -> dict[str, str | float]:
        return {"T_go_delta": self.go_delta, "T_no_delta": self.no_delta,
                "floor_delta": self.floor_delta, "weight_shift": self.shift}


BASELINE = Candidate(0, 0, 0, "none")


def grid() -> list[Candidate]:
    # One small weight transfer per goal. At most two knobs may differ at once.
    candidates = [Candidate(go, no, floor, shift) for go, no, floor, shift in product(
        (-5, 0, 5), (-5, 0, 5), (-0.5, 0, 0.5),
        ("none", "toward_feasibility", "toward_risk"),
    )]
    return [candidate for candidate in candidates if candidate.complexity <= 2]


def evaluate(
    records: list[Observation], references: dict[str, Reference], config: VerdictConfig,
) -> dict[str, Any]:
    rated = [(references[row.idea_id], calculate_verdict(
        row.request, config, include_what_would_make_go=False,
    ).verdict) for row in records]
    splits = {
        split: summarize([(ref.expected, predicted) for ref, predicted in rated if ref.idea.split == split])
        for split in ("tune", "holdout")
    }
    for split in ("tune", "holdout"):
        if splits[split]["cases"] <= 0:
            raise ValueError(f"Evaluation partition '{split}' cannot be empty")
    return {
        **summarize([(ref.expected, predicted) for ref, predicted in rated]),
        "draft_labels": sum(ref.label_source == "draft" for ref, _ in rated),
        "final_labels": sum(ref.label_source == "final" for ref, _ in rated),
        "splits": splits,
    }


def raw_capture(records: list[Observation], config: VerdictConfig) -> list[Observation]:
    """Remove only the feasibility blend while keeping the observed tool and M10 inputs fixed."""
    raw = []
    for row in records:
        scores = [
            score.model_copy(update={"score": score.features["raw_model_score"]})
            if "raw_model_score" in score.features else score for score in row.request.scores
        ]
        request = row.request.model_copy(update={"scores": scores})
        verdict = calculate_verdict(request, config, include_what_would_make_go=False)
        verdict = verdict.model_copy(update={"evidence": row.verdict.evidence})
        raw.append(row.model_copy(update={"request": request, "verdict": verdict}))
    return raw


def measure(report: dict[str, Any], split: str) -> tuple[int, float]:
    subset = report["splits"][split]
    return int(subset["false_gos"]), float(subset["agreement"])


def choose(
    baseline: dict[str, Any], trials: list[tuple[Candidate, dict[str, Any]]],
) -> tuple[Candidate, Candidate]:
    for split in ("tune", "holdout"):
        if int(baseline["splits"][split].get("cases", 0)) <= 0:
            raise ValueError(f"Cannot select configuration with an empty '{split}' partition")
    base_false_gos, base_accuracy = measure(baseline, "tune")
    for _, report in trials:
        for split in ("tune", "holdout"):
            if int(report["splits"][split].get("cases", 0)) <= 0:
                raise ValueError(f"Trial has an empty '{split}' partition")
    permitted = [(candidate, report) for candidate, report in trials
                 if measure(report, "tune")[0] <= base_false_gos
                 and measure(report, "tune")[1] >= base_accuracy]
    if not permitted:
        raise ValueError("No tuning candidate met the baseline tuning floor")
    best, result = min(permitted, key=lambda trial: (
        measure(trial[1], "tune")[0], -measure(trial[1], "tune")[1],
        trial[0].complexity, trial[0].distance,
    ))
    holdout_false, holdout_accuracy = measure(result, "holdout")
    base_holdout_false, base_holdout_accuracy = measure(baseline, "holdout")
    passed = holdout_false <= base_holdout_false and holdout_accuracy >= base_holdout_accuracy
    return best, best if passed else BASELINE


def matrix_table(report: dict[str, Any]) -> str:
    matrix = report["confusion_matrix"]
    lines = [
        "| Expected ↓ / predicted → | " + " | ".join(LABELS) + " |",
        "| --- | " + " | ".join("---:" for _ in LABELS) + " |",
    ]
    lines.extend(
        f"| {label} | " + " | ".join(str(matrix[label][found]) for found in LABELS) + " |"
        for label in LABELS
    )
    return "\n".join(lines)


def previous_summary(
    previous_path: Path, references: dict[str, Reference], label_mode: str,
) -> dict[str, Any]:
    raw = json.loads(previous_path.read_text(encoding="utf-8"))
    if "rows" in raw:
        rows = raw["rows"]
        prev_ids = [row["id"] for row in rows]
        if len(prev_ids) != len(set(prev_ids)):
            raise ValueError("Previous report contains duplicate evaluation IDs")
        if set(prev_ids) != set(references):
            raise ValueError("Previous report cohort does not match current evaluation cohort")
        prev_sources = {row.get("label_source") for row in rows}
        if label_mode == "final" and prev_sources != {"final"}:
            recomputed = summarize([(references[row["id"]].expected, row["received"]) for row in rows])
            return {
                **recomputed,
                "label_mode": "final_human",
                "recomputed_from_draft_report": True,
                "original_label_counts": raw.get("label_counts"),
            }
        if label_mode == "draft" and prev_sources != {"draft"}:
            raise ValueError("Previous report label provenance does not match draft evaluation mode")
        return {
            **{key: raw[key] for key in ("cases", "agreement", "false_gos", "confusion_matrix")},
            "label_mode": "final_human" if label_mode == "final" else "provisional_draft",
            "recomputed_from_draft_report": False,
        }
    if label_mode == "final":
        raise ValueError("Previous report lacks per-row predictions required to verify final-label provenance")
    if int(raw.get("cases", -1)) != len(references):
        raise ValueError("Previous report case count does not match current evaluation cohort")
    return {
        **{key: raw[key] for key in ("cases", "agreement", "false_gos", "confusion_matrix")},
        "label_mode": "provisional_draft",
        "recomputed_from_draft_report": False,
    }


def label_note(mode: str, used: int, promotion_allowed: bool) -> str:
    if mode == "draft":
        return (
            "LABEL SOURCE: PROVISIONAL DRAFT. No human labels are filled in labelling_sheet.csv yet, "
            "so every case uses its draft label. Treat these numbers as provisional; configuration "
            "promotion is blocked until finalized human labels are supplied. "
        )
    status = "Promotion permitted." if promotion_allowed else "Promotion blocked."
    return (
        f"LABEL SOURCE: FINAL HUMAN. All {used} cases use final_verdict or two agreeing independent "
        f"reviewer verdicts. {status} "
    )


def report_section(title: str, result: dict[str, Any]) -> str:
    provenance = ""
    if result.get("recomputed_from_draft_report"):
        provenance = "\n_Recomputed against the current finalized human-labelled cohort._\n"
    elif result.get("label_mode") == "provisional_draft":
        provenance = "\n_Label source: provisional draft._\n"
    return (
        f"## {title}\n{provenance}\n{matrix_table(result)}\n\n"
        f"Accuracy {result['agreement']:.1%}. **False GOs: {result['false_gos']}**.\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("--labels", type=Path, default=ROOT / "eval/labelled")
    parser.add_argument("--baseline-config", type=Path)
    parser.add_argument("--previous-report", type=Path)
    parser.add_argument("--selected-config", type=Path)
    parser.add_argument("--result", type=Path, default=ROOT / "eval/results/tuning.json")
    parser.add_argument("--report", type=Path, default=ROOT / "eval/labelled/tuning_results.md")
    args = parser.parse_args()
    label_list, unresolved, label_mode = label_status(args.labels, require_complete=True)
    references = {ref.idea.id: ref for ref in label_list}
    captured = [
        Observation.model_validate(item)
        for item in json.loads(args.observations.read_text(encoding="utf-8"))
    ]
    captured_ids = [row.idea_id for row in captured]
    if len(captured_ids) != len(set(captured_ids)):
        raise ValueError("Duplicate idea_id in observations")
    if set(captured_ids) != set(references):
        raise ValueError("Observations and labelled cohort must contain the exact same idea IDs")
    records = [row for row in captured if row.idea_id in references]
    baseline = load_config(args.baseline_config)
    trials = [(candidate, evaluate(records, references, candidate.apply(baseline))) for candidate in grid()]
    reports = dict(trials)
    before = reports[BASELINE]
    proposed, holdout_checked = choose(before, trials)
    promotion_allowed = label_mode == "final" and not unresolved and len(records) == len(references)
    selected = holdout_checked if promotion_allowed else BASELINE
    promotion_blocked_reason = (
        None if promotion_allowed
        else "Provisional draft labels cannot promote a changed verdict configuration"
    )
    after = reports[selected]
    config = selected.apply(baseline)
    previous = (
        previous_summary(args.previous_report, references, label_mode)
        if args.previous_report else None
    )
    control = evaluate(raw_capture(records, baseline), references, baseline)
    write_json(args.result, {
        "label_mode": "final_human" if label_mode == "final" else "provisional_draft",
        "provisional": not promotion_allowed,
        "promotion_allowed": promotion_allowed,
        "promotion_blocked_reason": promotion_blocked_reason,
        "cohort_cases": len(records),
        "tune_cases": before["splits"]["tune"]["cases"],
        "holdout_cases": before["splits"]["holdout"]["cases"],
        "previous_pipeline": previous,
        "uncalibrated_full_corpus": control,
        "before": before,
        "after": after,
        "tune_candidate": proposed.details(),
        "holdout_candidate": holdout_checked.details(),
        "selected": selected.details(),
        "selected_config": config.model_dump(mode="json"),
        "candidates": [{**candidate.details(), "tune": measure(row, "tune"),
                        "complexity": candidate.complexity} for candidate, row in trials],
    })
    if args.selected_config:
        args.selected_config.write_text(
            yaml.safe_dump(config.model_dump(mode="json"), sort_keys=False), encoding="utf-8"
        )
    sections = [
        report_section("Previous live pipeline", previous),
    ] if previous else []
    sections.extend([report_section("Full-corpus uncalibrated control", control),
                     report_section("Before tuning, updated pipeline", before),
                     report_section("After tuning", after)])
    fully_scored = sum(all(score.score is not None for score in row.request.scores) for row in records)
    if not promotion_allowed:
        banner = "**PROVISIONAL DRAFT EVALUATION — CONFIGURATION PROMOTION DISABLED.**\n\n"
        decision = (
            f"Provisional grid search inspected candidate {proposed.details()} "
            f"(holdout-checked {holdout_checked.details()}), but configuration promotion is blocked "
            "because the cohort uses draft labels. Baseline configuration was retained."
        )
    elif selected != BASELINE:
        banner = "**FINAL HUMAN-LABELLED EVALUATION.**\n\n"
        decision = "The selected trial improved the tuning split and passed both holdout checks."
    else:
        banner = "**FINAL HUMAN-LABELLED EVALUATION.**\n\n"
        decision = "The starting configuration was retained after ranking the tuning trials and checking the holdout."
    args.report.write_text(
        "# Verdict tuning\n\n"
        + banner
        + f"Used {len(records)} fixed, live M9 captures ({before['draft_labels']} draft labels, "
        + f"{before['final_labels']} final labels). "
        + label_note(label_mode, len(records), promotion_allowed)
        + f"{fully_scored} cases had six dimension scores. False GOs count labelled NO-GO cases predicted GO. "
        "The uncalibrated full-corpus control restores each captured raw M10 score and holds the new evidence fixed.\n\n"
        + "\n".join(sections)
        + "\n## Configuration decision\n\n"
        f"Compared {len(trials)} configurations on the same captures. "
        "The grid moves either threshold by five, the floor by half a point, and optionally transfers "
        "five weight points per profile from competition to feasibility or from feasibility to risk. "
        "Trials can change up to two knobs. Selection uses the fixed tuning split, prioritizes "
        "fewer false GOs without lowering agreement, and breaks ties by fewer changes and smaller moves. "
        "The fixed holdout confirms the single tuned choice with the same two checks.\n\n"
        f"{decision}\n\n"
        f"Selected GO threshold {config.thresholds.T_go:g}, NO-GO threshold {config.thresholds.T_no:g}, "
        f"floor {config.thresholds.floor:g}, and weight move {selected.shift}. "
        f"Holdout accuracy {after['splits']['holdout']['agreement']:.1%}, "
        f"holdout false GOs {after['splits']['holdout']['false_gos']}.\n\n"
        "This is a small sample split from cases previously inspected during diagnosis, so even a "
        "holdout check is not a blind generalization estimate; a separate untouched corpus is required "
        "to estimate out-of-sample generalization.\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
