"""Collect bounded public search pages into an atomic, resumable JSONL export."""

import argparse
import asyncio
import hashlib
import json
import os
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from pydantic import TypeAdapter

from schemas.acquisition import SearchRequest, SearchResponse, Source

from .client import SearchClient, ToolClient, internal_client, tools_url
from .identity import url_identity
from .scout import terms

QUERY_LIST = TypeAdapter(list[SearchRequest])


class Bounds(NamedTuple):
    pages: int
    records: int
    requests_per_source: int
    minimum_matches: int = 0
    records_per_source: int = 10_000


def request_key(request: SearchRequest, cycle: str) -> str:
    return hashlib.sha256(f"{cycle}:{request.model_dump_json()}".encode()).hexdigest()


def emit(**event: object) -> None:
    print(json.dumps(event, sort_keys=True), flush=True)


@contextmanager
def open_checkpoint(path: Path) -> Iterator[sqlite3.Connection]:
    # A separate SQLite write lock prevents two local collectors sharing an output directory.
    with (
        closing(sqlite3.connect(path / "collector-lock.sqlite3", timeout=0)) as lock,
        closing(sqlite3.connect(path / "checkpoint.sqlite3")) as db,
    ):
        lock.execute("BEGIN IMMEDIATE")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS page_cursor (
                key TEXT PRIMARY KEY, source TEXT NOT NULL, page INTEGER NOT NULL,
                complete INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS records (
                card_id TEXT PRIMARY KEY, source TEXT NOT NULL, url TEXT UNIQUE NOT NULL,
                payload TEXT NOT NULL
            );
        """)
        try:
            yield db
        finally:
            lock.rollback()


def stats(db: sqlite3.Connection) -> dict[str, int]:
    return dict(db.execute("SELECT source, COUNT(*) FROM records GROUP BY source ORDER BY source"))


def cursor(db: sqlite3.Connection, key: str) -> tuple[int, bool]:
    row = db.execute("SELECT page, complete FROM page_cursor WHERE key = ?", (key,)).fetchone()
    return (int(row[0]), bool(row[1])) if row else (1, False)


def save_page(
    db: sqlite3.Connection, key: str, request: SearchRequest, result: SearchResponse,
    bounds: Bounds,
) -> tuple[int, int, bool]:
    totals = stats(db)
    count = sum(totals.values())
    source_count = totals.get(request.source.value, 0)
    inserted = 0
    filtered = 0
    exhausted = result.next_page is None
    query_terms = set(terms(request.query))
    with db:
        for record in result.records:
            if len(query_terms & set(terms(" ".join(
                [record.title, record.summary, *record.tags]
            )))) < min(bounds.minimum_matches, len(query_terms)):
                filtered += 1
                continue
            if (
                count + inserted >= bounds.records
                or source_count + inserted >= bounds.records_per_source
            ):
                # Reprocess this page if the limit is raised. Existing rows are ignored.
                return inserted, filtered, False
            written = db.execute(
                "INSERT OR IGNORE INTO records VALUES (?, ?, ?, ?)",
                (record.card_id, record.source.value, url_identity(record.canonical_url),
                 record.model_dump_json()),
            ).rowcount
            inserted += written
        db.execute(
            "INSERT OR REPLACE INTO page_cursor VALUES (?, ?, ?, ?)",
            (key, request.source.value, result.next_page or request.page, int(exhausted)),
        )
    return inserted, filtered, exhausted or request.page >= bounds.pages


def export(db: sqlite3.Connection, path: Path) -> None:
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as stream:
        for (payload,) in db.execute("SELECT payload FROM records ORDER BY card_id"):
            stream.write(payload + "\n")
    os.replace(temp, path)


async def collect(
    client: SearchClient, queries: list[SearchRequest], output: Path, bounds: Bounds,
    cycle: str = "fixed",
) -> bool:
    output.mkdir(parents=True, exist_ok=True)
    grouped = defaultdict(list)
    for query in queries:
        grouped[query.source].append(query)
    with open_checkpoint(output) as db:
        failures: Counter[str] = Counter()
        successes: Counter[str] = Counter()

        async def source_batch(source: Source, batch: list[SearchRequest]) -> None:
            calls = 0
            consecutive_errors = 0
            for base in batch:
                key = request_key(base, cycle)
                page, complete = cursor(db, key)
                while not complete and page <= bounds.pages:
                    totals = stats(db)
                    if (
                        calls >= bounds.requests_per_source
                        or sum(totals.values()) >= bounds.records
                        or totals.get(source.value, 0) >= bounds.records_per_source
                    ):
                        return
                    request = base.model_copy(update={"page": page})
                    result = await client.search(request)
                    calls += 1
                    details = {
                        "event": "collection_page", "source": source.value, "query": base.query,
                        "page": page, "status": result.status, "cache_hit": result.cache_hit,
                        "attempts": result.attempts, "quota_remaining": result.quota_remaining,
                        "retry_after_seconds": result.retry_after_seconds, "raw": len(result.records),
                        "next_page": result.next_page, "dropped": result.dropped,
                        "truncated": result.truncated,
                    }
                    if result.status not in {"ok", "empty"}:
                        failures[source.value] += 1
                        consecutive_errors += 1
                        emit(**details, inserted=0, complete=False, counts=stats(db))
                        if consecutive_errors >= 2 or result.status in {"rate_limited", "blocked", "rejected"}:
                            return
                        break
                    successes[source.value] += 1
                    consecutive_errors = 0
                    inserted, filtered, complete = save_page(db, key, request, result, bounds)
                    emit(**details, inserted=inserted, filtered=filtered, complete=complete, counts=stats(db))
                    if result.retry_after_seconds:
                        return
                    if result.next_page is None:
                        break
                    page = result.next_page

        try:
            await asyncio.gather(*(source_batch(source, batch) for source, batch in grouped.items()))
        finally:
            export(db, output / "records.jsonl")
            completed = dict(db.execute(
                "SELECT source, COUNT(*) FROM page_cursor WHERE complete=1 GROUP BY source",
            ))
            summary = {
                "cycle": cycle, "records": stats(db), "successful_pages": dict(successes),
                "failed_pages": dict(failures), "completed_queries_in_checkpoint": completed,
                "output": str(output / "records.jsonl"),
            }
            temp = output / "statistics.tmp"
            temp.write_text(json.dumps(summary, indent=2), encoding="utf-8")
            os.replace(temp, output / "statistics.json")
            emit(event="collection_summary", **summary)
    return not failures


def bounded_number(minimum: int, maximum: int) -> Callable[[str], int]:
    def parse(value: str) -> int:
        result = int(value)
        if not minimum <= result <= maximum:
            raise argparse.ArgumentTypeError(f"expected {minimum}–{maximum}")
        return result
    return parse


async def run(args: argparse.Namespace) -> int:
    query_file = Path(args.queries)
    raw = json.loads(query_file.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, list) or not 1 <= len(raw) <= 250 or not all(isinstance(row, dict) for row in raw):
        raise ValueError("expected an array of 1 to 250 query objects")
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    window = {
        "published_after": midnight - timedelta(days=3),
        "published_before": midnight,
    } if args.daily else {}
    queries = QUERY_LIST.validate_python([
        {**window, **row, "page": 1, "limit": args.page_size} for row in raw
    ])
    if any(q.source == Source.GITHUB for q in queries) and args.pages * args.page_size > 1000:
        raise ValueError("GitHub pagination must remain within 1000 results per query")
    cycle = midnight.date().isoformat() if args.daily else "fixed"
    async with internal_client(tools_url()) as client:
        okay = await collect(
            ToolClient(client), queries, Path(args.output),
            Bounds(
                args.pages, args.max_records, args.max_requests_per_source,
                args.minimum_matches, args.max_records_per_source,
            ),
            cycle,
        )
    return 0 if okay else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queries", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--pages", type=bounded_number(1, 25), default=3)
    parser.add_argument("--page-size", type=bounded_number(1, 40), default=20)
    parser.add_argument("--max-records", type=bounded_number(1, 10_000), default=500)
    parser.add_argument("--max-records-per-source", type=bounded_number(1, 10_000), default=10_000)
    parser.add_argument("--max-requests-per-source", type=bounded_number(1, 200), default=20)
    parser.add_argument("--minimum-matches", type=bounded_number(0, 4), default=1)
    parser.add_argument("--daily", action="store_true")
    args = parser.parse_args()
    try:
        return asyncio.run(run(args))
    except (OSError, ValueError, sqlite3.Error) as exc:
        emit(event="collection_error", error_type=type(exc).__name__)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
