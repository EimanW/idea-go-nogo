"""Additive contracts for the internal evidence acquisition APIs and JSONL export."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .models import EvidenceItem


class Source(StrEnum):
    HACKERNEWS = "hackernews"
    GITHUB = "github"
    STACKEXCHANGE = "stackexchange"


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


Query = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]


class SearchRequest(Contract):
    source: Source
    query: Query
    page: int = Field(default=1, ge=1, le=25)
    limit: int = Field(default=10, ge=1, le=40)
    mode: Literal["all", "show", "ask"] = "all"
    published_after: AwareDatetime | None = None
    published_before: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_filters(self) -> "SearchRequest":
        if self.mode != "all" and self.source != Source.HACKERNEWS:
            raise ValueError("mode applies to Hacker News")
        if (
            self.published_after is not None and self.published_before is not None
            and self.published_after >= self.published_before
        ):
            raise ValueError("published_after must precede published_before")
        if self.source == Source.GITHUB and self.page * self.limit > 1000:
            raise ValueError("GitHub query exceeds the first 1000 results")
        return self


class Provenance(Contract):
    endpoint: str
    author: str | None = None
    author_url: str | None = None
    license_name: str | None = None
    related_url: str | None = None
    changes: list[Literal["html_to_text", "instruction_removed", "truncated"]] = Field(
        default_factory=list
    )
    untrusted: Literal[True] = True


class SourceRecord(Contract):
    schema_version: Literal[1] = 1
    card_id: str
    source: Source
    source_id: str
    canonical_url: str
    title: str
    summary: str
    published_at: AwareDatetime | None
    fetched_at: AwareDatetime
    tags: list[str]
    content_hash: str
    provenance: Provenance

    def as_evidence(self) -> EvidenceItem:
        quote = self.title
        if self.summary and self.summary.casefold() != self.title.casefold():
            quote = f"{self.title} — {self.summary}"
        return EvidenceItem(
            evidence_id=f"{self.card_id}#c0",
            card_id=self.card_id,
            quote=quote[:800],
            source=self.source.value,
            url=self.canonical_url,
            retrieved_at=self.fetched_at,
        )


SearchStatus = Literal[
    "ok", "empty", "timeout", "rate_limited", "unavailable", "rejected",
    "malformed", "blocked",
]


class SearchResponse(Contract):
    source: Source
    status: SearchStatus
    records: list[SourceRecord] = Field(default_factory=list)
    next_page: int | None = Field(default=None, ge=2, le=25)
    cache_hit: bool = False
    attempts: int = Field(default=0, ge=0)
    dropped: int = Field(default=0, ge=0)
    retry_after_seconds: int | None = Field(default=None, ge=0)
    quota_remaining: int | None = Field(default=None, ge=0)
    truncated: bool = False


class ScoutRequest(Contract):
    idea_title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
    description: str = Field(max_length=4000)


class SourceMetrics(Contract):
    requests: int = 0
    successful: int = 0
    empty: int = 0
    failed: int = 0
    cache_hits: int = 0
    candidates: int = 0


class ScoutResponse(Contract):
    evidence: list[EvidenceItem] = Field(max_length=10)
    sufficient: bool
    status: Literal["ok", "partial", "insufficient", "unavailable"]
    sources: dict[Source, SourceMetrics]


class CollectionQuery(Contract):
    source: Source
    query: Query
    mode: Literal["all", "ask", "show"] = "all"
    published_after: datetime | None = None
    published_before: datetime | None = None
