"""Report evidence, gates and dimension scores from a fixed evaluation capture."""

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

from schemas import Dimension
from services.verdict.src.config import load_config

from .harness import Observation
from .verdict_tuning import raw_capture


def diagnose(
    records: list[Observation], title: str = "Verdict diagnosis before retrieval and calibration changes",
    context: str = "The local M4 + 130-card M6 + native M10 capture",
) -> str:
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
    score_range = (f"ranged from {min(weighted):g} to {max(weighted):g} (median {median(weighted):g})"
                   if weighted else "were unavailable")
    result = (
        f"# {title}\n\n"
        f"{context} contains {len(records)} labelled cases. "
        "Labels and thresholds were held fixed. The dimension columns show score (confidence).\n\n"
        f"- The evidence gate failed in {reasons['evidence']} cases. See the platform counts in the table.\n"
        f"- Dimension abstentions blocked {reasons['scores']} more cases. "
        f"The confidence gate blocked {reasons['confidence']}.\n"
        f"- The {len(weighted)} scored verdicts {score_range}. "
        f"The dimension floor was breached by {floor_breaches} scored cases, "
        f"including feasibility in {blocked_feasibility}.\n"
        f"- M10 returned feasibility 1.0 for {all_feasibility.count(1.0)} cases. "
        "The M11 engine emits PIVOT on a dimension floor breach even below T_no.\n\n"
    )
    if all_feasibility.count(1.0) == len(records) and not title.startswith("Full"):
        result += ("In this baseline every scored verdict was below the GO threshold of 70. "
                   "The repeated feasibility score independently ruled out GO across profiles and scopes.\n\n")
    return result + "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--full-observations", type=Path)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    records = [Observation.model_validate(row) for row in json.loads(args.observations.read_text(encoding="utf-8"))]
    if len(records) != 30:
        parser.error("expected the 30-case pre-change capture")
    report = diagnose(records)
    if args.full_observations:
        full = [Observation.model_validate(row) for row in json.loads(args.full_observations.read_text(encoding="utf-8"))]
        if {row.idea_id for row in full} != {row.idea_id for row in records} or len(full) != len(records):
            parser.error("full observations must cover the same 30 cases")
        report += "\n" + diagnose(
            raw_capture(full, load_config(args.config)), "Full-corpus uncalibrated control",
            "The second capture uses the regenerated full M6 corpus and updated retrieval. "
            "Each row restores the raw M10 feasibility score on its captured evidence. The control",
        ).replace("# Full-corpus uncalibrated control", "## Full-corpus uncalibrated control", 1)
    args.output.write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
