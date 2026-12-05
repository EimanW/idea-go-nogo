"""One comparison table, honest limitations, and a concrete no-improvement case."""

import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from src.core import extract_json


def number(value, percent=False):
    return (
        "n/a" if value is None else f"{value * 100:.1f}%" if percent else f"{value:.3f}"
    )


def main():
    results = BASE / "results"
    paths = sorted(results.glob("base_*.json")) + sorted(results.glob("tuned_*.json"))
    runs = {p.stem: json.loads(p.read_text()) for p in paths}
    tuned = {
        k.removesuffix("_ood"): v
        for k, v in runs.items()
        if k.startswith("tuned_")
        and k.endswith("_ood")
        and k.removesuffix("_ood") in runs
    }
    if not tuned or "base_1b_ood" not in runs:
        raise SystemExit("Missing base or tuned OOD results")
    best_name = min(
        tuned,
        key=lambda name: (
            tuned[name]["overall_mae"],
            -tuned[name]["schema_valid_rate"],
            -(tuned[name]["abstention_accuracy"] or 0),
        ),
    )
    ood_name = best_name + "_ood"
    ood = tuned[best_name]
    best = runs[best_name]
    pointer = {
        "model": best["config"]["model"],
        "adapter": best["config"]["adapter"],
        "run": best_name,
        "selection_metric": "OOD penalized MAE",
    }
    (results / "best_model.json").write_text(json.dumps(pointer, indent=2) + "\n")
    hosted_path = results / "hosted.json"
    hosted = (
        json.loads(hosted_path.read_text())
        if hosted_path.exists()
        else {"status": "pending: no key"}
    )
    runs["hosted"] = hosted
    reviewed = {
        name: run["hand_checked_labels"]
        for name, run in runs.items()
        if run.get("hand_checked_labels")
    }
    annotation = (
        "Human-reviewed labels per run: " + json.dumps(reviewed)
        if reviewed
        else "**Labels are synthetic, hand_checked=false. Human review is pending.**"
    )
    lines = [
        "# M10 evidence-backed scoring evaluation",
        "",
        annotation,
        "",
        (
            "360 rows / 60 ideas; 43 train, 5 validation, 12 test ideas (72 test rows). "
            "Base and tuned use identical per-dimension prompts and greedy generation."
        ),
        "",
        "| Set | Run | Penalized MAE | Valid-only MAE (n) | Within 1 | Valid JSON | Schema valid | Real cited ids | Latency s/score | USD/score | Verdict agreement |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, r in runs.items():
        if "status" in r:
            lines.append(
                "| In-distribution | hosted | "
                + r["status"]
                + " | — | — | — | — | — | — | — | — |"
            )
            continue
        cells = [
            "OOD" if name.endswith("_ood") else "In-distribution",
            name.removesuffix("_ood"),
            number(r["overall_mae"]),
            number(r["schema_valid_only_mae"])
            + f" ({r['schema_valid_numeric_outputs']})",
            number(r["within_1_accuracy"], True),
            number(r["json_valid_rate"], True),
            number(r["schema_valid_rate"], True),
            number(r["real_evidence_id_share"], True),
            number(r["mean_latency_seconds"]),
            f"{r['cost_per_score_usd']:.8f}",
            number(r["verdict_agreement"], True),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    v1_id = runs["tuned_1b"]
    v1_ood = runs["tuned_1b_ood"]
    checkpoint = json.loads((results / "v1_checkpoint.json").read_text())
    lines += [
        "",
        f"V1 checkpoint {checkpoint['iteration']} had validation loss {checkpoint['validation_loss']:.3f}. "
        + f"The first loss ≤{checkpoint['threshold']} was at iteration {checkpoint['first_near_zero_iteration']}.",
        "",
        f"Best local adapter by OOD penalized MAE: `{pointer['adapter']}`.",
        "",
        (
            f"The selected adapter's penalized MAE is {best['overall_mae']:.3f} in-distribution and "
            f"{ood['overall_mae']:.3f} OOD. Its valid-only MAE is "
            f"{number(best['schema_valid_only_mae'])} in-distribution and "
            f"{number(ood['schema_valid_only_mae'])} OOD. OOD has 60 rows across ten unseen domains "
            "with paraphrased and conflicting evidence and unsupported dimensions."
        ),
        "",
        (
            f"V1 penalized MAE changes from {v1_id['overall_mae']:.3f} in-distribution to "
            f"{v1_ood['overall_mae']:.3f} OOD. V1 OOD schema validity is "
            f"{number(v1_ood['schema_valid_rate'], True)}, and abstention accuracy is "
            f"{number(v1_ood['abstention_accuracy'], True)}."
        ),
        "",
        (
            "The near-zero v1 validation loss reflects repeated evidence patterns in the synthetic "
            "generator even across the idea split. V2 uses paraphrases, shuffled evidence and distractors "
            "on the original training and validation ideas. OOD rows are excluded from training. "
            "The OOD set is also used for model selection, so its numbers are descriptive."
        ),
        "",
        (
            "MAE uses numeric draft labels; invalid or unsupported predictions incur error 5. "
            "Valid-only MAE excludes invalid responses and predicted abstentions and reports its denominator; n/a means zero eligible outputs. Gold abstentions are excluded from MAE and scored separately for abstention accuracy. "
            "Real-id share is micro-averaged over all cited ids, including malformed predictions; "
            "No citations means n/a. JSON validity checks whether a JSON object can be extracted. Full schema validity adds score range, half steps and evidence rules. "
            "Latency excludes model loading. Local API cost is zero; this excludes electricity/hardware."
        ),
        "",
        (
            "Verdicts group all six rows per idea, with portfolio weights 15/15/15/25/10/20 and "
            "weighted sum / 5; GO ≥70, NO-GO <50. Gold groups with null scores are ineligible; "
            "invalid/abstaining predictions on eligible groups count as disagreement."
        ),
        "",
    ]
    for name, r in runs.items():
        if "status" in r:
            continue
        lines += [
            f"## {name}",
            "",
            "Per-dimension MAE: " + json.dumps(r["mae_per_dimension"]),
            "",
            (
                f"Abstention accuracy: {number(r['abstention_accuracy'], True)}; eligible verdict ideas: "
                f"{r['verdict_eligible_ideas']}; invalid predicted verdicts: {r['invalid_verdicts']}."
            ),
            "",
            "| Gold / predicted | GO | PIVOT | NO-GO |",
            "|---|---:|---:|---:|",
        ]
        for label, counts in zip(r["confusion_labels"], r["confusion_matrix"]):
            lines.append("| " + label + " | " + " | ".join(map(str, counts)) + " |")
        lines.append("")
    for p in sorted(results.glob("loss_*.png")):
        lines += [f"![Training and validation loss]({p.name})", ""]
    rows = [
        json.loads(s)
        for s in (BASE.parents[1] / "eval/finetune_ood.jsonl").read_text().splitlines()
    ]
    raw = {
        name: [
            json.loads(s)
            for s in (results / f"{name}_generations.jsonl").read_text().splitlines()
        ]
        for name in ("base_1b_ood", ood_name)
    }
    candidates = []
    scored_examples = []
    for i, row in enumerate(rows):
        gold = row["label"]["score"]
        errors = []
        for name in ("base_1b_ood", ood_name):
            pred = extract_json(
                raw[name][i]["text"],
                {e["evidence_id"] for e in row["evidence"]},
                row["dimension"],
            )
            value = 5.0
            if gold is None:
                value = 0.0 if pred and pred["score"] is None else 5.0
            elif pred and pred["score"] is not None:
                value = abs(pred["score"] - gold)
            errors.append(value)
        scored_examples.append((errors[1], i, errors))
        if errors[1] >= errors[0] and errors[1] > 0:
            candidates.append((errors[1] - errors[0], i, errors))
    if not candidates and scored_examples and max(scored_examples)[0] > 0:
        candidates.append(max(scored_examples))
    if candidates:
        _, i, errors = max(candidates)
        row = rows[i]
        allowed = {e["evidence_id"] for e in row["evidence"]}
        prediction = extract_json(raw[ood_name][i]["text"], allowed, row["dimension"])
        explanation = "The output failed the response or evidence schema."
        if (
            prediction
            and row["label"]["score"] is None
            and prediction["score"] is not None
        ):
            explanation = (
                f"The model scored {prediction['score']} using {', '.join(prediction['evidence_ids'])}. "
                f"The draft abstains because the prompt has no evidence supporting the {row['dimension']} score."
            )
        elif prediction and prediction["score"] is None:
            explanation = "The model abstained even though the draft identifies supporting evidence."
        elif prediction:
            explanation = (
                f"The model scored {prediction['score']}. The draft's reason is "
                f"`{row['label']['reason']}`."
            )
        lines += [
            "## Concrete OOD failure or non-improvement case",
            "",
            (
                f"`{row['id']}` — {row['idea']['title']}; gold score {row['label']['score']}. "
                f"Base error {errors[0]}, tuned error {errors[1]} (abstentions use 0/5 for this illustration)."
            ),
            "",
            (
                "This case illustrates an OOD error or a tie in which fine-tuning provided no scoring improvement. "
                "The training set is small and uses repeated signal language; learning the output format "
                "does not guarantee correct interpolation of every rubric level. This is an interpretation "
                "of the observed error, not a proven causal attribution."
            ),
            "",
            explanation,
            "",
            "Prompt:\n```text\n" + row["messages"][1]["content"] + "\n```",
            "",
            "Base:\n```text\n" + raw["base_1b_ood"][i]["text"] + "\n```",
            "",
            "Tuned:\n```text\n" + raw[ood_name][i]["text"] + "\n```",
            "",
        ]
    else:
        lines += [
            "## No-improvement case",
            "",
            (
                "Every OOD prediction matched its draft and improved on the base model under this comparison. "
                "Inspect abstention errors and latency before extending the benchmark."
            ),
            "",
        ]
    lines += [
        "## Human relabeling and limitations",
        "",
        (
            "Fill eval/finetune_handcheck.csv human_score/human_reason and checked=true. Use explicit null "
            "for abstention. Re-run eval.py with --labels; cached generations are rescored without GPU use. "
            "Unchecked rows retain drafts and the report records the count of reviewed labels."
        ),
        "",
        (
            "Evidence and source URLs are synthetic fixtures, not verified facts. Official Section 5.1 level-5 anchors "
            "were supplied by the user and are implemented in the versioned rubrics. Shared signal families "
            "make this a rubric-imitation test, not a real-world validity claim. Model-selection feedback "
            "on the small test set introduces selection bias. Production M11 still owns final verdicts."
        ),
        "",
    ]
    (results / "eval.md").write_text("\n".join(lines))
    print("Best adapter:", pointer["adapter"])


if __name__ == "__main__":
    main()
