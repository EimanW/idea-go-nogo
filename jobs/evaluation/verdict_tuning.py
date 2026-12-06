"""Compare M11 configurations against one fixed capture of M9 inputs."""

import argparse
import json
from pathlib import Path
from typing import Any

from services.verdict.src.config import VerdictConfig, load_config
from services.verdict.src.engine import calculate_verdict

from .harness import LABELS, ROOT, Observation, Reference, load_labels, summarize, write_json


def evaluate(
    records: list[Observation], references: dict[str, Reference], config: VerdictConfig,
) -> dict[str, Any]:
    rated = [
        (references[row.idea_id], calculate_verdict(
            row.request, config, include_what_would_make_go=False,
        ).verdict)
        for row in records
    ]
    result = summarize([(ref.expected, predicted) for ref, predicted in rated])
    return {
        **result,
        "draft_labels": sum(ref.label_source == "draft" for ref, _ in rated),
        "splits": {
            split: summarize([(ref.expected, predicted) for ref, predicted in rated
                              if ref.idea.split == split])
            for split in ("tune", "holdout")
        },
    }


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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("--labels", type=Path, default=ROOT / "eval/labelled")
    parser.add_argument("--baseline-config", type=Path)
    parser.add_argument("--candidate-t-go", type=float, default=72)
    parser.add_argument("--candidate-t-no", type=float, default=52)
    parser.add_argument("--result", type=Path, default=ROOT / "eval/results/tuning.json")
    parser.add_argument("--report", type=Path, default=ROOT / "eval/labelled/tuning_results.md")
    args = parser.parse_args()
    references = {ref.idea.id: ref for ref in load_labels(args.labels)}
    records = [Observation.model_validate(item) for item in json.loads(args.observations.read_text())]
    if len(records) != len(references) or {row.idea_id for row in records} != references.keys():
        parser.error("observations must contain exactly one row for every labelled idea")
    baseline = load_config(args.baseline_config)
    before = evaluate(records, references, baseline)
    trials = []
    for name, threshold in (("T_go", args.candidate_t_go), ("T_no", args.candidate_t_no)):
        config = VerdictConfig.model_validate({
            **baseline.model_dump(),
            "thresholds": {**baseline.thresholds.model_dump(), name: threshold},
        })
        trials.append((name, threshold, config, evaluate(records, references, config)))

    def quality(report: dict[str, Any], split: str) -> tuple[int, float]:
        subset = report["splits"][split]
        return -int(subset["false_gos"]), float(subset["agreement"])

    def no_regression(report: dict[str, Any], split: str) -> bool:
        candidate_quality = quality(report, split)
        original_quality = quality(before, split)
        return all(new >= old for new, old in zip(candidate_quality, original_quality, strict=True))

    # Pick using the tuning split only, then confirm the single candidate on the holdout.
    eligible = [trial for trial in trials if no_regression(trial[3], "tune")
                and quality(trial[3], "tune") > quality(before, "tune")]
    best = max(eligible, key=lambda trial: quality(trial[3], "tune"), default=None)
    accepted = best if best is not None and no_regression(best[3], "holdout") else None
    selected = accepted[2] if accepted else baseline
    after = accepted[3] if accepted else before
    descriptions = "\n".join(
        f"- `{name}` {getattr(baseline.thresholds, name):g} → {threshold:g}: "
        f"{trial['agreement']:.1%} overall agreement, {trial['false_gos']} false GOs."
        for name, threshold, _, trial in trials
    )
    write_json(args.result, {
        "before": before, "after": after,
        "candidates": {name: {"threshold": threshold, "report": trial}
                       for name, threshold, _, trial in trials},
        "initial_thresholds": baseline.thresholds.model_dump(mode="json"),
        "selected_thresholds": selected.thresholds.model_dump(mode="json"),
        "candidate_selected": accepted[0] if accepted else None,
    })
    if accepted:
        reason = f"The {accepted[0]} candidate improved tuning results and passed the holdout checks."
    elif best:
        reason = "The candidate selected on the tuning subset did not pass the holdout checks."
    else:
        reason = "Neither candidate improved the tuning subset without a regression in agreement or false GOs."
    scored = sum("scorer" in row.tools_succeeded for row in records)
    fully_scored = sum(len(row.verdict.scores) == 6 and
                       all(score.score is not None for score in row.verdict.scores) for row in records)
    assignment = {label: sum(after["confusion_matrix"][actual][label] for actual in LABELS) for label in LABELS}
    args.report.write_text(f"""# Verdict tuning

M11 used one fixed M9 capture across all configurations. The evaluation includes {len(records)}
ideas, {before['draft_labels']} draft labels and {scored} ideas with at least one successful M10
response. {fully_scored} ideas received scores in all six dimensions. False GOs count cases
expected to be NO-GO that received GO.

## Before

{matrix_table(before)}

Accuracy {before['agreement']:.1%}. **False GOs: {before['false_gos']}**.

## After

{matrix_table(after)}

Accuracy {after['agreement']:.1%}. **False GOs: {after['false_gos']}**.

## Configuration decision

Tested two separate, two-point threshold changes.

{descriptions}

{reason}
Selected `T_go={selected.thresholds.T_go:g}` and `T_no={selected.thresholds.T_no:g}`.
The floor and weights use the existing versioned configuration.

The selected configuration produced {assignment['GO']} GO, {assignment['PIVOT']} PIVOT,
{assignment['NO-GO']} NO-GO and {assignment['INSUFFICIENT_EVIDENCE']} INSUFFICIENT_EVIDENCE.
The distribution is part of the result when interpreting the false-GO count.

The fixed split has {before['splits']['tune']['cases']} tuning cases and
{before['splits']['holdout']['cases']} holdout cases. Coverage and draft labels limit what this
experiment can establish. Re-evaluate the same candidates after independent labels and
better source coverage, then validate any change on another held-out set.
""")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
