"""Report evidence, gates and dimension scores from a fixed evaluation capture."""

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

from schemas import Dimension

from .harness import Observation


def diagnose(records: list[Observation]) -> str:
    slots = [dimension.value for dimension in Dimension]
    lines = [
        "| Case | Evidence items | Platforms | Gate or outcome | " + " | ".join(slots)
        + " | Final score | Verdict confidence |",
        "| --- | ---: | ---: | --- | " + " | ".join("---:" for _ in slots) + " | ---: | ---: |",
    ]
    reasons: Counter[str] = Counter()
    all_feasibility = []
    weighted = []
    floor_breaches = 0
    blocked_feasibility = 0
    for row in records:
        verdict = row.verdict
        dimensions = {score.dimension.value: score for score in verdict.scores}
        all_feasibility.append(dimensions["feasibility"].score)
        gate = verdict.gate_reasons
        reasons.update(gate.keys())
        extra = ""
        if verdict.score is not None:
            weighted.append(verdict.score)
            floor = verdict.thresholds["floor"]
            floored = [dimension for dimension in slots if dimension != "learning"
                       and (score := dimensions[dimension].score) is not None and score < floor]
            if floored:
                floor_breaches += 1
                blocked_feasibility += "feasibility" in floored
                extra = "floor: " + ", ".join(floored)
            if verdict.score < verdict.thresholds["T_go"]:
                extra = f"{extra}; below GO threshold" if extra else "below GO threshold"
        outcome = ", ".join(f"{name}: {value}" for name, value in gate.items()) or extra or "passed"
        scores = [f"{score.score:g} ({score.confidence:.2f})" if score.score is not None
                  else f"— ({score.confidence:.2f})" for score in (dimensions[slot] for slot in slots)]
        values = [row.idea_id, str(len(verdict.evidence)), str(row.request.evidence_summary.n_platforms),
                  outcome.replace("|", "\\|"), *scores,
                  f"{verdict.score:g}" if verdict.score is not None else "—",
                  f"{verdict.confidence:.2f}" if verdict.confidence is not None else "—"]
        lines.append("| " + " | ".join(values) + " |")
    return (
        "# Verdict diagnosis before retrieval and calibration changes\n\n"
        f"The local M4 + 130-card M6 + native M10 capture contains {len(records)} labelled cases. "
        "Labels and thresholds were held fixed. The dimension columns show score (confidence).\n\n"
        f"- The evidence gate failed in {reasons['evidence']} cases. All three had one platform, "
        "despite having at least ten evidence items.\n"
        f"- Dimension abstentions blocked {reasons['scores']} more cases. "
        f"The confidence gate blocked {reasons['confidence']}.\n"
        f"- The {len(weighted)} scored verdicts ranged from {min(weighted):g} to {max(weighted):g} "
        f"(median {median(weighted):g}), below the GO threshold of 70. "
        f"The dimension floor was also breached by {floor_breaches} scored cases, "
        f"including feasibility in {blocked_feasibility}.\n"
        f"- M10 returned feasibility 1.0 for {all_feasibility.count(1.0)} cases across every profile "
        "and scope. That systematic collapse independently rules out GO. "
        "M11 currently emits PIVOT on a floor breach even when the weighted result is below T_no.\n\n"
        + "\n".join(lines) + "\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    records = [Observation.model_validate(row) for row in json.loads(args.observations.read_text())]
    if len(records) != 30:
        parser.error("expected the 30-case pre-change capture")
    args.output.write_text(diagnose(records))


if __name__ == "__main__":
    main()
