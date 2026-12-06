"""Stable, source-scoped chunk identities and embedding inputs."""

from dataclasses import dataclass

from schemas.acquisition import SourceRecord

from .normalize import HN_PREFIX, clean, digest

CHUNK_WORDS = 120
OVERLAP = 24


@dataclass(frozen=True)
class Chunk:
    evidence_id: str
    provider_id: str
    text_hash: str
    text: str


def chunk_record(record: SourceRecord) -> list[Chunk]:
    title = HN_PREFIX.sub("", clean(record.title))
    body = clean(record.summary)
    if body.casefold() == title.casefold():
        body = ""
    words = body.split()
    chunks = {}
    for offset in range(0, max(1, len(words)), CHUNK_WORDS - OVERLAP):
        text = f"{title}\n{' '.join(words[offset:offset + CHUNK_WORDS])}".strip()
        checksum = digest(text)
        suffix = int(checksum[:16], 16) + 1
        chunks[checksum] = Chunk(f"{record.card_id}#c{suffix}", record.card_id, checksum, text)
        if offset + CHUNK_WORDS >= len(words):
            break
    return list(chunks.values())
