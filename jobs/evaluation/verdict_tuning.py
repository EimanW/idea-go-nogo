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
    parser.add_argument("--result", type=Path, default=ROOT / "eval/results/tuning.json")
    parser.add_argument("--report", type=Path, default=ROOT / "eval/labelled/tuning_results.md")
    args = parser.parse_args()
    references = {ref.idea.id: ref for ref in load_labels(args.labels)}
    records = [Observation.model_validate(item) for item in json.loads(args.observations.read_text())]
    if len(records) != len(references) or {row.idea_id for row in records} != references.keys():
        parser.error("observations must contain exactly one row for every labelled idea")
    baseline = load_config(args.baseline_config)
    candidate = VerdictConfig.model_validate({
        **baseline.model_dump(),
        "thresholds": {**baseline.thresholds.model_dump(), "T_go": args.candidate_t_go},
    })
    before = evaluate(records, references, baseline)
    trial = evaluate(records, references, candidate)
    # Require improvement on tune, followed by confirmation on the existing holdout.
    improves_tune = (
        trial["splits"]["tune"]["false_gos"] < before["splits"]["tune"]["false_gos"]
        and trial["splits"]["tune"]["agreement"] >= before["splits"]["tune"]["agreement"]
    )
    confirms_holdout = (
        trial["splits"]["holdout"]["false_gos"] <= before["splits"]["holdout"]["false_gos"]
        and trial["splits"]["holdout"]["agreement"] >= before["splits"]["holdout"]["agreement"]
    )
    apply = improves_tune and confirms_holdout
    after = trial if apply else before
    selected = candidate if apply else baseline
    write_json(args.result, {
        "before": before, "candidate": trial, "after": after,
        "initial_thresholds": baseline.thresholds.model_dump(mode="json"),
        "candidate_thresholds": candidate.thresholds.model_dump(mode="json"),
        "selected_thresholds": selected.thresholds.model_dump(mode="json"),
        "candidate_selected": apply,
    })
    reason = (
        "The candidate reduced false GOs on the tuning subset and passed the holdout checks."
        if apply else
        "The candidate did not meet the required combination of fewer tuning false GOs and stable agreement."
    )
    scored = sum("scorer" in row.tools_succeeded for row in records)
    args.report.write_text(f"""# Verdict tuning

M11 used one fixed M9 capture across both configurations. The evaluation includes {len(records)}
ideas, {before['draft_labels']} draft labels and {scored} ideas with at least one successful M10
response. False GOs count cases expected to be NO-GO that received GO.

## Before

{matrix_table(before)}

Accuracy {before['agreement']:.1%}. **False GOs: {before['false_gos']}**.

## After

{matrix_table(after)}

Accuracy {after['agreement']:.1%}. **False GOs: {after['false_gos']}**.

## Configuration decision

Tested a single change to `T_go` from {baseline.thresholds.T_go:g} to {candidate.thresholds.T_go:g}.
{reason}
The selected `T_go` is {selected.thresholds.T_go:g}. The candidate by itself reached
{trial['agreement']:.1%} agreement and {trial['false_gos']} false GOs. `T_no`, floor and weights
use the existing versioned configuration.

The fixed split has {before['splits']['tune']['cases']} tuning cases and
{before['splits']['holdout']['cases']} holdout cases. Coverage and draft labels limit what this
experiment can establish. Re-evaluate the predeclared candidate after independent labels and
better source coverage, then validate any change on another held-out set.
""")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
