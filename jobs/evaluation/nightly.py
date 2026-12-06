"""Kubernetes evaluation entry point for a shell-free runtime."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from .check_report import check
from .harness import LABELS, ROOT, load_labels, summarize


def final_labels(sheet: Path, ids: set[str]) -> dict[str, str]:
    labels: dict[str, str] = {}
    with sheet.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            identifier = row.get("id") or ""
            label = (row.get("final_verdict") or "").strip().upper()
            if identifier not in ids or identifier in labels or label not in LABELS:
                raise ValueError("Final label sheet has an unknown or duplicate ID or an invalid verdict")
            labels[identifier] = label
    if not ids or labels.keys() != ids:
        raise ValueError("Final label sheet must cover the complete packaged cohort")
    return labels


def write_labels(path: Path, labels: dict[str, str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(("id", "final_verdict"))
        writer.writerows(sorted(labels.items()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--behavior-only", action="store_true")
    mode.add_argument("--prepare-labels", nargs=2, type=Path, metavar=("REVIEWED_CSV", "OUTPUT_CSV"))
    args = parser.parse_args()
    ideas = ROOT / "eval/labelled"
    ids = {reference.idea.id for reference in load_labels(ideas)}
    if args.prepare_labels:
        sheet, destination = args.prepare_labels
        labels = final_labels(sheet, ids)
        if destination.exists():
            raise SystemExit("Choose a new path for the sanitized label sheet")
        destination.parent.mkdir(parents=True, exist_ok=True)
        write_labels(destination, labels)
        print(f"Prepared {len(labels)} final labels for the packaged cohort")
        return 0

    output = Path("/tmp/eval/latest.json")
    baseline_path = ROOT / "eval/results/behavior.json"
    harness_args = ["--behavior-only"]
    if not args.behavior_only:
        source = os.environ.get("EVAL_FINAL_LABEL_SHEET")
        if not source or not Path(source).is_file():
            raise SystemExit("Mount the independently reviewed final evaluation label sheet before a live run")
        labels = final_labels(Path(source), ids)
        reference = json.loads((ROOT / "eval/results/baseline.json").read_text())
        previous = {row["id"]: row["received"] for row in reference["rows"]}
        if previous.keys() != ids or len(reference["rows"]) != len(ids):
            raise SystemExit("The saved baseline and reviewed evaluation cohorts differ")
        # Compare the old predictions and new run on the same final judgments.
        reference.update(summarize([(label, previous[identifier]) for identifier, label in labels.items()]))
        reference["label_counts"] = {"draft": 0, "final": len(labels)}
        directory = output.parent / "labels"
        directory.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ideas / "ideas.jsonl", directory / "ideas.jsonl")
        sheet = directory / "labelling_sheet.csv"
        write_labels(sheet, labels)
        baseline_path = output.parent / "baseline-final-labels.json"
        baseline_path.write_text(json.dumps(reference, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "final_label_sha256": hashlib.sha256(sheet.read_bytes()).hexdigest(),
            "baseline_agreement": reference["agreement"], "baseline_false_gos": reference["false_gos"],
            "baseline_confusion_matrix": reference["confusion_matrix"],
        }), flush=True)
        harness_args = ["--labels", str(directory)]
    completed = subprocess.run(
        [sys.executable, "-m", "jobs.evaluation.harness", "--output", str(output), *harness_args], check=False,
    )
    if output.exists():
        print(output.read_text(), flush=True)
    if completed.returncode:
        return completed.returncode
    return check(baseline_path, output)


if __name__ == "__main__":
    raise SystemExit(main())
