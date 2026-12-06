"""Normalize acquisition exports and ingest a verified local snapshot."""

import argparse
import hashlib
import json
from pathlib import Path

from services.kb.src.db import connect, migrate

from .normalize import VERSION, Snapshot, normalize


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(data)
    temp.replace(path)


def file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("snapshot", help="normalize one or more acquisitions into a local snapshot")
    build.add_argument("inputs", nargs="+", type=Path)
    build.add_argument("--output", type=Path, required=True)
    build.add_argument("--report", type=Path, required=True)
    apply = sub.add_parser("apply", help="embed and persist a checksum-verified snapshot")
    apply.add_argument("snapshot", type=Path)
    apply.add_argument("--sha256", required=True)
    apply.add_argument("--result", type=Path)
    auto = sub.add_parser("collect-export", help="normalize and ingest a finalized acquisition export")
    auto.add_argument("input", type=Path)
    args = parser.parse_args()
    if args.command == "snapshot":
        snapshot, report = normalize(args.inputs)
        data = (snapshot.model_dump_json() + "\n").encode("utf-8")
        checksum = hashlib.sha256(data).hexdigest()
        report["snapshot_sha256"] = checksum
        report["inputs"] = [
            {"path": str(path), "sha256": file_hash(path)} for path in args.inputs
        ]
        write_atomic(args.output, data)
        write_atomic(args.report, (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        print(f"snapshot={checksum} cards={len(snapshot.groups)}", flush=True)
        return

    from services.kb.src.model import MiniLM, model_directory

    from .store import emit, ingest

    if args.command == "apply":
        data = args.snapshot.read_bytes()
        checksum = hashlib.sha256(data).hexdigest()
        if checksum != args.sha256.lower():
            parser.error("snapshot checksum mismatch")
        snapshot = Snapshot.model_validate_json(data)
    else:
        # The collector publishes its JSONL export by atomic rename on the PVC.
        snapshot, report = normalize([args.input])
        checksum = hashlib.sha256((snapshot.model_dump_json() + "\n").encode("utf-8")).hexdigest()
        emit({key: value for key, value in report.items() if key not in {"excluded_ids", "invalid_details"}})
    if snapshot.version != VERSION:
        parser.error("unsupported snapshot normalization version")
    if not snapshot.groups:
        parser.error("snapshot contains no accepted cards")
    model = MiniLM(model_directory())
    with connect() as db:
        migrate(db)
        def progress(data: dict[str, object]) -> None:
            if args.command == "apply" and args.result:
                encoded = json.dumps(data, indent=2, default=str, sort_keys=True) + "\n"
                write_atomic(args.result, encoded.encode("utf-8"))
            emit(data)

        ingest(db, snapshot, checksum, model, progress=progress)


if __name__ == "__main__":
    main()
