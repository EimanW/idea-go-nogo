"""Build a small attributable evaluation export from the verified local corpus."""

import argparse
import re
from pathlib import Path

from schemas.acquisition import SourceRecord

from jobs.ingestion.normalize import NICHES, Snapshot, digest

PER_NICHE = 24
PII = re.compile(r"\b\S+@\S+\.\S+\b|\b(?:\+\d{1,3}[- ]?)?(?:\d[- ()]?){8,}\d\b")
CREDIT = "CC BY-SA 4.0"


def sample(snapshot: Snapshot) -> list[SourceRecord]:
    eligible: list[tuple[SourceRecord, list[str]]] = []
    for group in snapshot.groups:
        for record in group.sources:
            provenance = record.provenance
            if not (
                record.source.value == "stackexchange" and provenance.license_name == CREDIT
                and provenance.author and provenance.author_url
                and len(record.summary.split()) >= 16
                and not PII.search(f"{record.title} {record.summary}")
            ):
                continue
            eligible.append((record, group.card.niche_tags))
    chosen: dict[str, SourceRecord] = {}
    for niche in NICHES:
        ranked = sorted(
            (record for record, tags in eligible if niche in tags),
            key=lambda record: digest(f"m6-eval-v1:{record.card_id}"),
        )
        for record in ranked[:PER_NICHE]:
            # Shorten attributed contributions and retain the original ID and citation URL.
            excerpt = " ".join(record.summary.split()[:48])
            chosen[record.card_id] = record.model_copy(update={
                "summary": excerpt,
                "content_hash": digest(f"{record.title}\n{excerpt}"),
                "provenance": record.provenance.model_copy(update={
                    "changes": sorted(set(record.provenance.changes) | {"truncated"})
                }),
            })
    return [chosen[identity] for identity in sorted(chosen)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("full_snapshot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    snapshot = Snapshot.model_validate_json(args.full_snapshot.read_bytes())
    records = sample(snapshot)
    args.output.write_bytes("".join(record.model_dump_json() + "\n" for record in records).encode())
    print(f"{len(records)} licensed records")


if __name__ == "__main__":
    main()
