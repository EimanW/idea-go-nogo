"""Create v2 training/validation variants without using OOD cases or labels."""

import json
import random
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from scripts.make_dataset import write_if_changed
from src.core import DIMS, messages_for

WORDS = {
    "demand_pain": [
        "No participant could name a task that the current process makes harder",
        "A respondent vaguely recalls being frustrated once",
        "Some respondents mention a minor delay, only during occasional busy periods",
        "Several users report spending extra time on the same task every week",
        "People built their own fixes because the issue keeps interrupting their work",
        "Three unrelated groups report the same recurring costly problem and asked to trial a fix",
    ],
    "competition": [
        "A dominant free tool duplicates every proposed feature",
        "Users can pick from many reliable and mature equivalents",
        "Several existing options do the main job well",
        "A couple of popular substitutes work but leave a specific workflow awkward",
        "The survey found only one weak direct substitute",
        "A scan of direct products found no capable option for this audience",
    ],
    "differentiation": [
        "The mockup duplicates the incumbent screen for screen",
        "The only new thing is how the buttons are styled",
        "There is a slightly faster path to an existing action",
        "This version targets a specific workflow that broad tools handle poorly",
        "Testers found the new capability useful and could not reproduce it easily elsewhere",
        "Existing products omit the core capability that the study documented",
    ],
    "feasibility": [
        "Even the smallest version exceeds the available time, equipment and skills",
        "The team lacks the specialized equipment and training needed to get started",
        "The required build is bigger than the available schedule",
        "Most components fit the schedule, with one outside integration still unresolved",
        "A small first release can be built with familiar software",
        "The test build ran locally using familiar skills and took well below the time budget",
    ],
    "risk": [
        "The plan has serious unresolved safety, legal and privacy exposure and no mitigation",
        "The first release collects sensitive details and payments without a review plan",
        "Data retention and access policies are still undecided",
        "Remaining concerns have concrete safeguards although the review is incomplete",
        "Only anonymous records are retained and most dependencies can be replaced",
        "The design is local, uses nonsensitive public material, and has no cited legal or safety concerns",
    ],
    "learning": [
        "The tasks do not teach anything relevant to the student's stated goal",
        "The student has already completed this same exercise independently",
        "There is a little practice using tools they already know",
        "Testing and deployment would let them practice skills relevant to their goal",
        "The work adds a new skill the student wants to learn, with a manageable demo",
        "The work teaches the requested skill and yields an artifact the student can show in a portfolio",
    ],
}
LEADS = [
    "What stood out in our review: ",
    "Field notes from the first discussion — ",
    "The person who tested it said this: ",
    "",
    "One item from the pilot summary: ",
]
NOISE = [
    "The meeting happened on Tuesday.",
    "The presenter was using an old laptop.",
    "One participant had to leave early.",
    "The notes were filed with last week's agenda.",
]


def main():
    rng = random.Random(5143)
    for split in ("train", "valid"):
        rows = [
            json.loads(line)
            for line in (BASE / f"data/{split}.jsonl").read_text().splitlines()
        ]
        variants = []
        for row in rows:
            dimension = row["dimension"]
            label = dict(row["label"])
            cards = [dict(card) for card in row["evidence"]]
            for card in cards:
                clauses = []
                for clause in card["quote"].split("; "):
                    name, separator, _ = clause.partition(": ")
                    if not separator or name not in DIMS:
                        continue
                    # Derive every card's score from the same original idea/dimension row,
                    # so unrelated evidence remains realistic and internally consistent.
                    rating = lookup[(row["idea_id"], name)]["score"]
                    if rating is None:
                        continue
                    lower = int(rating)
                    sentence = WORDS[name][lower]
                    if rating % 1:
                        sentence += (
                            ". A different reviewer wrote: " + WORDS[name][lower + 1]
                        )
                    clauses.append(sentence)
                    if name == dimension and label["score"] is not None:
                        label["reason"] = sentence + "."
                rng.shuffle(clauses)
                clauses.insert(
                    rng.randrange(len(clauses) + 1), rng.choice(NOISE).rstrip(".")
                )
                card["quote"] = rng.choice(LEADS) + ". ".join(clauses) + "."
            rng.shuffle(cards)
            idea = dict(row["idea"])
            idea["description"] = rng.choice(
                [
                    "The team wants to test this concept on a single student cohort first.",
                    "For an initial trial, the group would invite one cohort to try a focused version.",
                    "Start with one cohort and a single workflow, then review what needs to change.",
                ]
            )
            messages = messages_for(idea, row["profile"], cards, dimension)
            messages.append({"role": "assistant", "content": json.dumps(label)})
            variants.append(
                {
                    **row,
                    "idea": idea,
                    "evidence": cards,
                    "label": label,
                    "messages": messages,
                }
            )
        rng.shuffle(variants)
        write_if_changed(
            BASE / f"data_v2/{split}.jsonl",
            "".join(json.dumps(row) + "\n" for row in variants),
        )
    print("Prepared diverse variants of training and validation only")


if __name__ == "__main__":
    lookup = {}
    for split_name in ("train", "valid"):
        for line in (BASE / f"data/{split_name}.jsonl").read_text().splitlines():
            row = json.loads(line)
            lookup[(row["idea_id"], row["dimension"])] = row["label"]
    main()
