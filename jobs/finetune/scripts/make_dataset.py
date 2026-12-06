"""360 transparent, synthetic evidence-backed dimension examples; idea-level splits."""

import argparse
import csv
import io
import json
import random
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
sys.path.insert(0, str(BASE))
from src.core import DIMS, messages_for, validate_prediction

DOMAINS = [
    "campus tools",
    "edtech",
    "health/fitness",
    "fintech/budgeting",
    "dev tools",
    "productivity",
    "social/community",
    "local business",
    "sustainability",
    "accessibility",
]
TITLES = [
    "Room finder",
    "Revision planner",
    "Walking diary",
    "Shared budget",
    "API tester",
    "Deadline planner",
    "Volunteer matcher",
    "Shop queue",
    "Repair exchange",
    "Route guide",
]
ANCHORS = {
    "demand_pain": [
        "no identifiable user problem",
        "one vague complaint",
        "occasional inconvenience",
        "recurring pain reported by several users",
        "frequent pain with active workarounds",
        "many independent sources show the same strong, recurring problem",
    ],
    "competition": [
        "dominant free identical alternatives",
        "many mature identical alternatives",
        "several strong substitutes",
        "some substitutes with unmet needs",
        "few direct alternatives for this niche",
        "few or weak direct competitors, so there is room to enter",
    ],
    "differentiation": [
        "exact copy with no advantage",
        "cosmetic changes only",
        "minor workflow improvement",
        "clear niche-specific workflow",
        "distinct validated useful capability",
        "a clear gap that existing products do not address",
    ],
    "feasibility": [
        "impossible within stated resources",
        "major hardware and expertise gaps",
        "scope exceeds available team-hours",
        "manageable scope with one unresolved dependency",
        "small scope using familiar tools",
        "fits the student’s hours, skills and compute with margin",
    ],
    "risk": [
        "unmitigated severe legal and safety exposure",
        "high sensitive-data and payment exposure",
        "several unresolved privacy risks",
        "moderate risks with concrete mitigations",
        "low exposure with anonymous data",
        "no legal, privacy, safety or platform-dependency concern",
    ],
    "learning": [
        "no relevant learning opportunity",
        "repeats an already mastered exercise",
        "limited practice of existing skills",
        "useful practice in testing and deployment",
        "one substantial new skill aligned to the goal",
        "teaches skills the student wants and shows well on a CV",
    ],
}
SOURCES = ["hackernews", "github", "reddit", "producthunt"]
URLS = {
    "hackernews": "https://news.ycombinator.com/",
    "github": "https://github.com/",
    "reddit": "https://www.reddit.com/",
    "producthunt": "https://www.producthunt.com/",
}


def signal(dimension, level):
    if level % 2 == 0:
        return ANCHORS[dimension][level // 2]
    return (
        ANCHORS[dimension][level // 2]
        + " but progressing toward "
        + ANCHORS[dimension][level // 2 + 1]
    )


def label_rubric(idea, profile, evidence, dimension):
    # Only explicit evidence clauses support a score; titles and capacity never fabricate evidence.
    del idea, profile
    for card in evidence:
        prefix = dimension + ": "
        for clause in card["quote"].split("; "):
            if clause.startswith(prefix):
                phrase = clause[len(prefix) :]
                for level in range(11):
                    if phrase == signal(dimension, level):
                        return {
                            "score": level / 2,
                            "confidence": 0.7,
                            "evidence_ids": [
                                e["evidence_id"]
                                for e in evidence
                                if clause in e["quote"].split("; ")
                            ],
                            "reason": phrase,
                        }
    return {
        "score": None,
        "confidence": 0.0,
        "evidence_ids": [],
        "reason": f"No supporting evidence for {dimension}.",
    }


def build(seed=4032):
    rng = random.Random(seed)
    test_ids = set(range(0, 60, 5))
    valid_ids = {1, 13, 26, 38, 49}
    splits = {s: [] for s in ("train", "valid", "test")}
    for i in range(60):
        domain = DOMAINS[i // 6]
        idea = {
            "title": f"{TITLES[i // 6]} variant {i % 6 + 1}",
            "description": f"A focused {domain} project for a student team, with a pilot for one campus cohort.",
        }
        profile = {
            "hours_per_week": rng.choice([4, 8, 12, 16, 20]),
            "weeks_available": rng.choice([4, 8, 12, 16]),
            "team_size": rng.randint(1, 4),
            "skills": rng.choice(
                [["Python", "SQL"], ["JavaScript"], ["Python", "React"]]
            ),
            "goal": rng.choice(["startup", "portfolio", "course_project"]),
        }
        evidence = []
        for card_index in range(3):
            clauses = []
            for di in range(6):
                if di // 2 != card_index and (i + di * 2) % 11 != 10:
                    continue
                if i % 7 == 0 and di == i % 6:
                    continue
                dimension = DIMS[di]
                clauses.append(dimension + ": " + signal(dimension, (i + di * 2) % 11))
            source = SOURCES[(i + card_index) % 4]
            evidence.append(
                {
                    "evidence_id": f"card_{i:04d}#c{card_index}",
                    "source": source,
                    "quote": "; ".join(clauses),
                    "url": URLS[source],
                    "synthetic": True,
                }
            )
        split = "test" if i in test_ids else "valid" if i in valid_ids else "train"
        for dimension in DIMS:
            label = label_rubric(idea, profile, evidence, dimension)
            validate_prediction(label, {e["evidence_id"] for e in evidence}, dimension)
            messages = messages_for(idea, profile, evidence, dimension)
            messages.append({"role": "assistant", "content": json.dumps(label)})
            splits[split].append(
                {
                    "id": f"idea_{i:04d}:{dimension}",
                    "idea_id": f"idea_{i:04d}",
                    "domain": domain,
                    "dimension": dimension,
                    "idea": idea,
                    "profile": profile,
                    "evidence": evidence,
                    "label": label,
                    "hand_checked": False,
                    "messages": messages,
                }
            )
    for rows in splits.values():
        rng.shuffle(rows)
    return splits


def write_if_changed(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text() != content:
        path.write_text(content)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--force", action="store_true")
    args = p.parse_args()
    splits = build()
    for split, rows in splits.items():
        write_if_changed(
            BASE / f"data/{split}.jsonl", "".join(json.dumps(r) + "\n" for r in rows)
        )
    for d in DIMS:
        text = (
            f"# {d}@v1\n\nVersion: v1. Higher is better. Synthetic drafting rubric.\n\n"
        )
        text += "Level 5 is the official Section 5.1 anchor supplied by the user. Levels 0–4 are a monotonic scale down from it.\n\n"
        text += "| Score | Meaning |\n|---|---|\n"
        text += "".join(f"| {i} | {phrase} |\n" for i, phrase in enumerate(ANCHORS[d]))
        text += "\nHalf steps interpolate adjacent anchors. Use only supporting evidence in the prompt. Without support, abstain with score null and evidence_ids []. Confidence 0.7 denotes a synthetic draft, not calibrated certainty. Profile capacity contextualizes feasibility; it never substitutes for evidence.\n"
        write_if_changed(ROOT / f"rubrics/{d}@v1.md", text)
    csv_path = ROOT / "eval/finetune_handcheck.csv"
    if args.force or not csv_path.exists():
        stream = io.StringIO()
        writer = csv.DictWriter(
            stream,
            lineterminator="\n",
            fieldnames=[
                "id",
                "idea",
                "dimension",
                "evidence",
                "draft_score",
                "draft_reason",
                "human_score",
                "human_reason",
                "checked",
            ],
        )
        writer.writeheader()
        for row in splits["test"]:
            writer.writerow(
                {
                    "id": row["id"],
                    "idea": row["idea"]["title"],
                    "dimension": row["dimension"],
                    "evidence": json.dumps(row["evidence"]),
                    "draft_score": row["label"]["score"],
                    "draft_reason": row["label"]["reason"],
                    "checked": "false",
                }
            )
        csv_path.write_text(stream.getvalue())
    stats = [
        "# Evidence-backed dataset",
        "",
        "60 ideas, 360 dimension examples. Seed 4032.",
        "48/12 idea train-pool/test split; 5/48 training-pool ideas reserved for validation.",
        "Every idea has three explicitly synthetic evidence cards. All hand_checked=false.",
        "",
    ]
    for split, rows in splits.items():
        stats += [
            f"## {split}: {len(rows)} rows / {len({r['idea_id'] for r in rows})} ideas",
            "",
        ]
        for d in DIMS:
            counts = Counter(
                str(r["label"]["score"]) for r in rows if r["dimension"] == d
            )
            stats.append(f"- {d}: {dict(sorted(counts.items()))}")
    write_if_changed(BASE / "data/stats.md", "\n".join(stats) + "\n")
    write_if_changed(
        BASE / "data/manifest.json",
        json.dumps(
            {s: sorted({r["idea_id"] for r in rows}) for s, rows in splits.items()},
            indent=2,
        ),
    )
    print({s: len(rows) for s, rows in splits.items()})


if __name__ == "__main__":
    main()
