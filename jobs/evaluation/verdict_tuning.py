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
    return {
        **summarize([(ref.expected, predicted) for ref, predicted in rated]),
        "draft_labels": sum(ref.label_source == "draft" for ref, _ in rated),
        "splits": {split: summarize([(ref.expected, predicted) for ref, predicted in rated
                                      if ref.idea.split == split]) for split in ("tune", "holdout")},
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
    base_false_gos, base_accuracy = measure(baseline, "tune")
    permitted = [(candidate, report) for candidate, report in trials
                 if measure(report, "tune")[0] <= base_false_gos
                 and measure(report, "tune")[1] >= base_accuracy]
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


def label_note(mode: str, used: int, unresolved: list[str], excluded: int) -> str:
    if mode == "draft":
        return ("LABEL SOURCE: DRAFT. No human labels are filled in labelling_sheet.csv yet, so every case "
                "uses its draft label. Treat these numbers as provisional. ")
    return (f"LABEL SOURCE: HUMAN. {used} cases use final_verdict or two agreeing reviewer verdicts. "
            f"{len(unresolved)} cases need resolution (reviewers disagree) and are excluded"
            + (f": {', '.join(unresolved)}" if unresolved else "")
            + f". {excluded - len(unresolved)} further cases have no human label yet and are excluded. ")


def report_section(title: str, result: dict[str, Any]) -> str:
    return f"## {title}\n\n{matrix_table(result)}\n\nAccuracy {result['agreement']:.1%}. **False GOs: {result['false_gos']}**.\n"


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
    label_list, unresolved, label_mode = label_status(args.labels)
    references = {ref.idea.id: ref for ref in label_list}
    captured = [Observation.model_validate(item) for item in json.loads(args.observations.read_text())]
    if not references.keys() <= {row.idea_id for row in captured}:
        parser.error("observations must contain a row for every labelled idea")
    records = [row for row in captured if row.idea_id in references]
    excluded = len(captured) - len(records)
    baseline = load_config(args.baseline_config)
    trials = [(candidate, evaluate(records, references, candidate.apply(baseline))) for candidate in grid()]
    reports = dict(trials)
    before = reports[BASELINE]
    proposed, selected = choose(before, trials)
    after = reports[selected]
    config = selected.apply(baseline)
    previous = json.loads(args.previous_report.read_text()) if args.previous_report else None
    control = evaluate(raw_capture(records, baseline), references, baseline)
    if previous:
        previous = {key: previous[key] for key in ("cases", "agreement", "false_gos", "confusion_matrix")}
    write_json(args.result, {
        "previous_pipeline": previous, "uncalibrated_full_corpus": control,
        "before": before, "after": after, "tune_candidate": proposed.details(),
        "selected": selected.details(),
        "selected_config": config.model_dump(mode="json"),
        "candidates": [{**candidate.details(), "tune": measure(row, "tune"),
                        "complexity": candidate.complexity} for candidate, row in trials],
    })
    if args.selected_config:
        args.selected_config.write_text(yaml.safe_dump(config.model_dump(mode="json"), sort_keys=False))
    sections = [
        report_section("Previous live pipeline", previous),
    ] if previous else []
    sections.extend([report_section("Full-corpus uncalibrated control", control),
                     report_section("Before tuning, updated pipeline", before),
                     report_section("After tuning", after)])
    fully_scored = sum(all(score.score is not None for score in row.request.scores) for row in records)
    decision = (
        "The selected trial improved the tuning split and passed both holdout checks."
        if selected != BASELINE else
        "The starting configuration was retained after ranking the tuning trials and checking the holdout."
    )
    args.report.write_text(
        "# Verdict tuning\n\n"
        f"Used {len(records)} fixed, live M9 captures ({before['draft_labels']} draft labels). "
        + label_note(label_mode, len(records), unresolved, excluded) +
        f"{fully_scored} cases had six dimension scores. False GOs count labelled NO-GO cases predicted GO. "
        "The uncalibrated full-corpus control restores each captured raw M10 score and holds the new evidence fixed.\n\n"
        + "\n".join(sections)
        + "\n## Configuration decision\n\n"
        f"Compared {len(trials)} configurations on the same captures. "
        "The grid moves either threshold by five, the floor by half a point, and optionally transfers "
        "five weight points per profile from competition to feasibility or from feasibility to risk. "
        "Trials can change up to two knobs. Selection uses the fixed 20-case tuning split, prioritizes "
        "fewer false GOs without lowering agreement, and breaks ties by fewer changes and smaller moves. "
        "The fixed 10-case holdout confirms the single tuned choice with the same two checks.\n\n"
        f"{decision}\n\n"
        f"Selected GO threshold {config.thresholds.T_go:g}, NO-GO threshold {config.thresholds.T_no:g}, "
        f"floor {config.thresholds.floor:g}, and weight move {selected.shift}. "
        f"Holdout accuracy {after['splits']['holdout']['agreement']:.1%}, "
        f"holdout false GOs {after['splits']['holdout']['false_gos']}.\n\n"
        "This is a small sample. The held-out check limits tuning bias, "
        "while a separate corpus is still needed to estimate generalization.\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
