"""HTTP request and response models using the common card and evidence schemas."""

import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from schemas.acquisition import Source
from schemas.models import EvidenceItem, IdeaCard

Mode = Literal["lexical", "vector", "hybrid"]
CardID = Annotated[str, StringConstraints(pattern=r"^card_[0-9a-f]{24}$")]
EvidenceID = Annotated[str, StringConstraints(pattern=r"^card_[0-9a-f]{24}#c[0-9]{1,20}$")]


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sources: list[Source] = Field(default_factory=list, max_length=3)
    niches: list[Annotated[str, StringConstraints(pattern=r"^[\w-]{1,80}$")]] = Field(
        default_factory=list, max_length=12
    )
    published_after: AwareDatetime | None = None
    published_before: AwareDatetime | None = None

    @model_validator(mode="after")
    def dates(self) -> "Filters":
        if self.published_after and self.published_before:
            if self.published_after >= self.published_before:
                raise ValueError("published_after must precede published_before")
        return self


class SearchRequest(Filters):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]
    k: int = Field(default=5, ge=1, le=20)
    mode: Mode = "hybrid"

    @model_validator(mode="after")
    def meaningful(self) -> "SearchRequest":
        if not re.search(r"[^\W_]", self.query):
            raise ValueError("query must contain a letter or number")
        return self


class CardQuery(Filters):
    after: CardID | None = None
    limit: int = Field(default=50, ge=1, le=100)


class SearchResponse(BaseModel):
    evidence: list[EvidenceItem]


class SourceReference(BaseModel):
    provider_id: CardID
    source: Source
    source_id: str
    url: str
    published_at: datetime | None
    fetched_at: datetime
    tags: list[str]
    author: str | None
    author_url: str | None
    license_name: str | None
    related_url: str | None


class CardDetails(BaseModel):
    card: IdeaCard
    sources: list[SourceReference]


class CardPage(BaseModel):
    items: list[CardDetails]
    next_after: CardID | None


class EvidenceDetails(BaseModel):
    evidence: EvidenceItem
    resolved_card_id: CardID | None
    active: bool
    exclusion: str | None = None


class SourceCoverage(BaseModel):
    source: Source
    cards: int
    records: int
    latest_published_at: datetime | None
    latest_fetched_at: datetime
    stale_records: int


class Coverage(BaseModel):
    cards: int
    sources: list[SourceCoverage]
    niches: dict[str, int]
    stale_after_days: int
    ingestion_runs: dict[str, int]
    new_cards: int
    updated_cards: int
    active_chunks: int
    model_key: str
