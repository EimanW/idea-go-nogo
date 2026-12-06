"""Build a ranking-independent catalog or a blank human judgment file."""

import argparse
import hashlib
import json
from pathlib import Path

from jobs.ingestion.normalize import Snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--template", type=Path)
    parser.add_argument("--contains", default="", help="optional literal text filter for the catalog")
    args = parser.parse_args()
    payload = args.snapshot.read_bytes()
    snapshot = Snapshot.model_validate_json(payload)
    if args.catalog:
        with args.catalog.open("w", encoding="utf-8", newline="\n") as catalog:
            for entry in sorted(snapshot.groups, key=lambda item: (item.card.name.casefold(), item.card.id)):
                card = entry.card
                if args.contains.casefold() in f"{card.text} {' '.join(card.niche_tags)}".casefold():
                    catalog.write(f"{card.id} | {card.name} | {card.url}\n")
                    catalog.write(f"  {card.summary[:240]}\n")
    if args.template:
        template = {
            "status": "human-reviewed",
            "corpus_sha256": hashlib.sha256(payload).hexdigest(),
            "queries": [
                {"id": f"q{index:02}", "query": "", "filters": {}, "relevant": [],
                 "author": "", "reviewer": ""}
                for index in range(1, 21)
            ],
        }
        with args.template.open("x", encoding="utf-8", newline="\n") as output:
            output.write(json.dumps(template, indent=2) + "\n")


if __name__ == "__main__":
    main()
