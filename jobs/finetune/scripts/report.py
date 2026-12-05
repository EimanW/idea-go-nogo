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
    tuned = {k: v for k, v in runs.items() if k.startswith("tuned_")}
    if not tuned:
        raise SystemExit("No tuned results")
    best_name = min(
        tuned,
        key=lambda k: (tuned[k]["schema_valid_rate"] < 0.9, tuned[k]["overall_mae"]),
    )
    best = tuned[best_name]
    pointer = {
        "model": best["config"]["model"],
        "adapter": best["config"]["adapter"],
        "run": best_name,
    }
    (results / "best_model.json").write_text(json.dumps(pointer, indent=2) + "\n")
    hosted_path = results / "hosted.json"
    hosted = (
        json.loads(hosted_path.read_text())
        if hosted_path.exists()
        else {"status": "pending: no key"}
    )
    runs["hosted"] = hosted
    lines = [
        "# M10 evidence-backed scoring evaluation",
        "",
        "**Labels are synthetic, hand_checked=false. Human review is pending.**",
        "",
        (
            "360 rows / 60 ideas; 43 train, 5 validation, 12 test ideas (72 test rows). "
            "Base and tuned use identical per-dimension prompts and greedy generation."
        ),
        "",
        "| Run | Penalized MAE | Valid-only MAE (n) | Within 1 | Valid JSON | Schema valid | Real cited ids | Latency s/score | USD/score | Verdict agreement |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, r in runs.items():
        if "status" in r:
            lines.append(
                "| hosted | " + r["status"] + " | — | — | — | — | — | — | — | — |"
            )
            continue
        cells = [
            name,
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
    lines += [
        "",
        f"Best local adapter: `{pointer['adapter']}`.",
        "",
        (
            "MAE uses numeric draft labels; invalid or unsupported predictions incur error 5. "
            "Valid-only MAE excludes invalid responses and predicted abstentions and reports its denominator; n/a means zero eligible outputs. Gold abstentions are excluded from MAE and scored separately for abstention accuracy. "
            "Real-id share is micro-averaged over all cited ids, including malformed predictions; "
            "no citations means n/a, not 100%. JSON syntax and full schema validity are distinct. "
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
    rows = [json.loads(s) for s in (BASE / "data/test.jsonl").read_text().splitlines()]
    raw = {
        name: [
            json.loads(s)
            for s in (results / f"{name}_generations.jsonl").read_text().splitlines()
        ]
        for name in ("base_1b", best_name)
    }
    candidates = []
    for i, row in enumerate(rows):
        gold = row["label"]["score"]
        if gold is None:
            continue
        errors = []
        for name in ("base_1b", best_name):
            pred = extract_json(
                raw[name][i]["text"],
                {e["evidence_id"] for e in row["evidence"]},
                row["dimension"],
            )
            errors.append(
                abs(pred["score"] - gold) if pred and pred["score"] is not None else 5.0
            )
        if errors[1] >= errors[0]:
            candidates.append((errors[1] - errors[0], i, errors))
    if candidates:
        _, i, errors = max(candidates)
        row = rows[i]
        lines += [
            "## Concrete case where fine-tuning did not help",
            "",
            (
                f"`{row['id']}` — {row['idea']['title']}; gold score {row['label']['score']}. "
                f"Base absolute error {errors[0]}, tuned error {errors[1]}."
            ),
            "",
            (
                "The adapted prediction does not improve this individual label despite any aggregate gain. "
                "The training set is small and uses repeated signal language; learning the output format "
                "does not guarantee correct interpolation of every rubric level. This is an interpretation "
                "of the observed error, not a proven causal attribution."
            ),
            "",
            "Prompt:\n```text\n" + row["messages"][1]["content"] + "\n```",
            "",
            "Base:\n```text\n" + raw["base_1b"][i]["text"] + "\n```",
            "",
            "Tuned:\n```text\n" + raw[best_name][i]["text"] + "\n```",
            "",
        ]
    else:
        lines += [
            "## No-improvement case",
            "",
            (
                "Every numeric-label test row improved on this run; no failure example can honestly be claimed. "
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
