"""KB's independent PostgreSQL migration history and connection settings."""

import hashlib
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import psycopg
from psycopg.rows import DictRow, dict_row

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"
MIGRATION_LOCK = 684914001
INGESTION_LOCK = 684914002


@contextmanager
def connect(dsn: str | None = None) -> Iterator[psycopg.Connection[DictRow]]:
    url = dsn or os.environ.get("KB_DATABASE_URL")
    if not url:
        raise RuntimeError("KB_DATABASE_URL is required")
    with psycopg.connect(url, row_factory=dict_row, connect_timeout=4, autocommit=True) as connection:
        yield connection


def migrate(connection: psycopg.Connection[DictRow]) -> None:
    with connection.transaction():
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK,))
        connection.execute("CREATE SCHEMA IF NOT EXISTS kb")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS kb.schema_migrations (
                version text PRIMARY KEY, sha256 text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT clock_timestamp()
            )
        """)
        applied = {
            row["version"]: row["sha256"] for row in
            connection.execute("SELECT version, sha256 FROM kb.schema_migrations").fetchall()
        }
        for path in sorted(MIGRATIONS.glob("[0-9]*.sql")):
            payload = path.read_bytes().replace(b"\r\n", b"\n")
            checksum = hashlib.sha256(payload).hexdigest()
            if path.name in applied:
                if applied[path.name] != checksum:
                    raise RuntimeError(f"migration checksum changed: {path.name}")
                continue
            connection.execute(payload.decode("utf-8"))
            connection.execute(
                "INSERT INTO kb.schema_migrations (version, sha256) VALUES (%s, %s)",
                (path.name, checksum),
            )


def vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(str(value) for value in vector) + "]"


if __name__ == "__main__":
    with connect() as db:
        migrate(db)
    print("KB migrations applied")
