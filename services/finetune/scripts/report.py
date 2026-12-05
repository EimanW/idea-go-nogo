"""Generate a reproducible report and local best-model pointer from measured results."""

import argparse
import html
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from src.core import DIMS, VERDICTS


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--force", action="store_true")
    p.parse_args()
    paths = sorted((BASE / "results").glob("base_*.json")) + sorted(
        (BASE / "results").glob("tuned_*.json")
    )
    runs = {path.stem: json.loads(path.read_text()) for path in paths}
    tuned = {k: v for k, v in runs.items() if k.startswith("tuned_")}
    if not tuned:
        raise SystemExit("No measured tuned evaluation")
    # Prefer compliance with JSON threshold, then lowest error, then validity.
    best_name = min(
        tuned,
        key=lambda k: (
            tuned[k]["json_valid_rate"] < 0.9,
            tuned[k]["overall_mae"],
            -tuned[k]["json_valid_rate"],
        ),
    )
    best = tuned[best_name]
    baseline = next(
        v
        for k, v in runs.items()
        if k.startswith("base_") and v["config"]["model"] == best["config"]["model"]
    )
    improvement = (
        1 - best["overall_mae"] / baseline["overall_mae"]
        if baseline["overall_mae"]
        else 0
    )
    pointer = {
        "model": best["config"]["model"],
        "adapter": best["config"]["adapter"],
        "run": best_name,
    }
    (BASE / "results/best_model.json").write_text(json.dumps(pointer, indent=2) + "\n")
    lines = [
        "# M10 rubric imitation benchmark",
        "",
        f"Best: **{best_name}**, overall MAE reduction **{improvement:.1%}** relative to its base.",
        "",
        "160 synthetic examples; 120 train / 15 validation / 25 held-out test.",
        (
            "Temperature 0, maximum 400 generated tokens. Strict validity requires all six dimensions, "
            "finite half-step scores in [1,5], and nonempty reasons."
        ),
        "",
        "| Run | JSON valid % | Overall MAE | "
        + " | ".join(DIMS)
        + " | Within 0.5 % | Verdict agreement % |",
        "|---|" + "---:|" * 10,
    ]
    for name, result in runs.items():
        cells = [
            name,
            f"{result['json_valid_rate'] * 100:.1f}",
            f"{result['overall_mae']:.3f}",
        ]
        cells += [f"{result['mae_per_dimension'][d]:.3f}" for d in DIMS]
        cells += [
            f"{result['within_0_5_accuracy'] * 100:.1f}",
            f"{result['verdict_agreement'] * 100:.1f}",
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        (
            "Invalid outputs incur 4.0 error on every dimension, zero within-0.5 credit, and "
            "zero verdict-agreement credit. They have no predicted class and are listed separately "
            "from the 3×3 matrices. Derived verdict uses sum(score × portfolio weight) / 5, "
            "weights 15/15/15/25/10/20, GO ≥70, NO-GO <50, otherwise PIVOT."
        ),
        "",
    ]
    for name, result in runs.items():
        lines += [
            f"## {name}: confusion matrix",
            "",
            "Rows = gold, columns = predicted.",
            "",
            "| Gold / predicted | GO | PIVOT | NO-GO |",
            "|---|---:|---:|---:|",
        ]
        for label, row in zip(VERDICTS, result["confusion_matrix"]):
            lines.append("| " + label + " | " + " | ".join(map(str, row)) + " |")
        lines += [
            "",
            "Invalid predictions by gold: " + json.dumps(result["invalid_by_gold"]),
            "",
        ]
    for path in sorted((BASE / "results").glob("loss_*.png")):
        lines += [f"![Training and validation loss]({path.name})", ""]
    rows = [
        json.loads(line) for line in (BASE / "data/test.jsonl").read_text().splitlines()
    ]
    base_name = next(k for k, v in runs.items() if v is baseline)
    raw = {}
    for name in (base_name, best_name):
        raw[name] = [
            json.loads(line)["text"]
            for line in (BASE / "results" / f"{name}_generations.jsonl")
            .read_text()
            .splitlines()
        ]
    lines += [
        "## Fixed examples (test indices 0, 1, 2)",
        "",
        "These indices are fixed rather than chosen for successful outputs.",
        "",
    ]
    for i in range(3):
        inputs = json.loads(rows[i]["messages"][1]["content"])
        lines += [
            f"### {inputs['idea']['title']}",
            "",
            inputs["idea"]["description"],
            "",
            "Profile: `" + json.dumps(inputs["profile"]) + "`",
            "",
            "| Base | Tuned |",
            "|---|---|",
            "| "
            + " | ".join(
                "<pre>"
                + html.escape(raw[n][i]).replace("\n", "<br>").replace("|", "&#124;")
                + "</pre>"
                for n in (base_name, best_name)
            )
            + " |",
            "",
        ]
    lines += [
        "## Limitations",
        "",
        (
            "Labels are deterministic synthetic heuristics, not expert judgments or external evidence. "
            "All splits share signal templates, so the test measures template-family generalization, "
            "not real-world project quality. Unique cohort titles prevent identical prompts but do not "
            "create independent semantic families. Only 25 test cases means validity estimates are noisy. "
            "The prescribed one-round improvement policy consults test results and introduces selection bias; "
            "a new untouched real-idea test set is needed before deployment. Reasons are not separately scored. "
            "Derived verdict agreement is a diagnostic, not the production evidence-gated M11 verdict."
        ),
        "",
    ]
    output = "\n".join(lines)
    path = BASE / "results/eval.md"
    if not path.exists() or path.read_text() != output:
        path.write_text(output)
    print(best_name, f"MAE reduction {improvement:.1%}")


if __name__ == "__main__":
    main()
