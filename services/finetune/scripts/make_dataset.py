"""Generate deterministic, domain/quality stratified synthetic chat examples."""

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from src.core import DIMS, SYSTEM, validate_scores

DOMAINS = {
    "campus tools": ("study-room booking", "lost-property finder"),
    "edtech": ("revision planner", "peer tutoring matcher"),
    "health/fitness": ("walking habit tracker", "workout diary"),
    "fintech/budgeting": ("shared expense tracker", "student budget planner"),
    "dev tools": ("API sandbox", "pull request checklist"),
    "productivity": ("deadline organizer", "focus session planner"),
    "social/community": ("volunteer matcher", "club event finder"),
    "local business": ("shop inventory helper", "appointment queue"),
    "sustainability": ("food surplus board", "repair exchange"),
    "accessibility": ("accessible route guide", "caption organizer"),
}
SIGNALS = {
    "demand": [
        "no users have been interviewed",
        "students complained in Reddit threads",
        "twelve students requested a pilot",
    ],
    "competition": [
        "already 10 apps do this",
        "three established alternatives exist",
        "no direct campus alternative was found",
    ],
    "niche": [
        "copies a generic workflow",
        "focuses on a specific campus niche",
        "offers a unique offline accessibility workflow",
    ],
    "scope": [
        "huge all-in-one platform that needs hardware",
        "three features using a familiar web stack",
        "one feature uses only a public API",
    ],
    "risk": [
        "handles payments and stores health records",
        "stores student contact details",
        "uses anonymous public data only",
    ],
    "learning": [
        "repeats an existing class exercise",
        "practices testing and deployment",
        "adds one new skill with a guided tutorial",
    ],
}


def label_rubric(idea, profile):
    text = idea["description"]
    levels = {}
    for key, options in SIGNALS.items():
        matches = [i for i, phrase in enumerate(options) if phrase in text]
        if len(matches) != 1:
            raise ValueError(f"Expected one {key} signal")
        levels[key] = matches[0]
    capacity = (
        profile["hours_per_week"] * profile["weeks_available"] * profile["team_size"]
    )
    bonus = 0.5 if capacity >= 480 else -0.5 if capacity < 120 else 0
    skill_bonus = 0.5 if "Python" in profile["skills"] else 0
    raw = [
        1.5 + 1.5 * levels["demand"],
        1.5 + 1.5 * levels["competition"],
        1.5 + 1.5 * levels["niche"],
        1.5 + 1.25 * levels["scope"] + bonus + skill_bonus,
        1.5 + 1.5 * levels["risk"],
        2 + levels["learning"] + (0.5 if profile["goal"] == "portfolio" else 0),
    ]
    result = {}
    for d, key, score in zip(DIMS, SIGNALS, raw):
        reason = SIGNALS[key][levels[key]]
        if d == "feasibility":
            reason += f"; {capacity} team-hours, " + (
                "Python skills" if skill_bonus else "no Python"
            )
        if d == "learning":
            reason += "; " + profile["goal"] + " goal"
        result[d] = {
            "score": min(5.0, max(1.0, int(score * 2 + 0.5) / 2)),
            "reason": reason,
        }
    return result


def build(seed=4032):
    rng = random.Random(seed)
    splits = {s: [] for s in ("train", "valid", "test")}
    manifest = []
    for di, (domain, titles) in enumerate(DOMAINS.items()):
        records = []
        for i in range(16):
            # Include low/middle/high anchors in every domain; other records mix signals.
            levels = [i % 3] * 6 if i < 6 else [rng.randrange(3) for _ in SIGNALS]
            profile = {
                "skills": rng.choice(
                    [
                        ["Python", "SQL"],
                        ["JavaScript", "CSS"],
                        ["Python", "React"],
                        ["HTML"],
                    ]
                ),
                "hours_per_week": rng.choice([4, 8, 12, 16, 20]),
                "weeks_available": rng.choice([4, 8, 12, 16]),
                "team_size": rng.randint(1, 4),
                "goal": rng.choice(["startup", "portfolio", "course"]),
            }
            idea = {
                "title": f"{titles[i % 2].title()} for cohort {di + 1}-{i + 1}",
                "description": f"A {domain} project for students: "
                + "; ".join(SIGNALS[k][level] for k, level in zip(SIGNALS, levels))
                + ".",
            }
            records.append((idea, profile, label_rubric(idea, profile)))
        # Every split receives an anchor; rotate quality by domain.
        valid_indices = [di % 3] + ([6] if di < 5 else [])
        test_indices = [(di + 1) % 3, 3 + (di + 2) % 3] + ([7] if di >= 5 else [])
        for i, (idea, profile, scores) in enumerate(records):
            split = (
                "valid"
                if i in valid_indices
                else "test"
                if i in test_indices
                else "train"
            )
            user = json.dumps({"idea": idea, "profile": profile}, sort_keys=True)
            row = {
                "messages": [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": json.dumps(scores)},
                ]
            }
            splits[split].append(row)
            manifest.append(
                {
                    "id": hashlib.sha256(user.encode()).hexdigest(),
                    "domain": domain,
                    "split": split,
                }
            )
    for rows in splits.values():
        rng.shuffle(rows)
    return splits, manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    splits, manifest = build()
    outputs = {
        BASE / "data" / f"{s}.jsonl": "".join(json.dumps(r) + "\n" for r in rows)
        for s, rows in splits.items()
    }
    outputs[BASE / "data/manifest.json"] = json.dumps(manifest, indent=2) + "\n"
    stats = [
        "# Dataset statistics",
        "",
        "Seed: 4032; 160 unique inputs; 120/15/25 split.",
        "",
    ]
    for split, rows in splits.items():
        stats += [
            f"## {split}: {len(rows)}",
            "",
            "Domains: "
            + str(dict(Counter(m["domain"] for m in manifest if m["split"] == split))),
            "",
        ]
        for d in DIMS:
            counts = Counter(
                validate_scores(json.loads(r["messages"][2]["content"]))[d]["score"]
                for r in rows
            )
            stats.append(f"- {d}: {dict(sorted(counts.items()))}")
        stats.append("")
    outputs[BASE / "data/stats.md"] = "\n".join(stats)
    for path, content in outputs.items():
        if not args.force and path.exists() and path.read_text() == content:
            continue
        path.write_text(content)
    print({s: len(rows) for s, rows in splits.items()})


if __name__ == "__main__":
    main()
