"""Normalize the shared acquisition export into deterministic card groups."""

import hashlib
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qsl, urlencode, urlsplit

from pydantic import BaseModel, ValidationError

from schemas.acquisition import Source, SourceRecord
from schemas.models import IdeaCard

VERSION = "m6-normalize-v1"
WORD = re.compile(r"[^\W_]+", re.UNICODE)
GENERAL = re.compile(
    r"\b(?:awesome list|curated list|collection of (?:links|resources|tools)"
    r"|list of (?:awesome|useful|resources|links|tools)|weekly roundup"
    r"|link dump|directory of (?:tools|resources)|startup directory)\b", re.I
)
INSTRUCTIONS = re.compile(
    r"<\s*(?:script|iframe)\b|\[/?INST\]|(?:ignore|disregard|override) "
    r"(?:all |the )?(?:previous|prior|system) instructions", re.I
)
HN_PREFIX = re.compile(r"^(?:show|ask|tell|launch) hn:\s*", re.I)
GENERIC_CODE = re.compile(r"^(?:awesome[-_]|curated[-_]|resources[-_]|bookmarks$|awesome$)", re.I)
TRACKING = frozenset({"fbclid", "gclid", "ref", "source", "pk_campaign", "pk_source"})
HOSTS = {
    Source.HACKERNEWS: "news.ycombinator.com",
    Source.GITHUB: "github.com",
    Source.STACKEXCHANGE: "softwarerecs.stackexchange.com",
}
SHARED_HOSTS = frozenset({
    "youtube.com", "youtu.be", "medium.com", "linkedin.com", "twitter.com", "x.com",
    "facebook.com", "reddit.com", "docs.google.com", "news.ycombinator.com",
    "producthunt.com", "notion.so", "play.google.com", "apps.apple.com", "t.me",
})
NICHES = {
    "project-management": r"project management|task manage|kanban|issue track|todo list",
    "time-tracking": r"time track|pomodoro|timesheet|time manag",
    "study-planning": r"study plan|student|flashcard|spaced repetition|coursework",
    "note-taking": r"note.tak|markdown editor|personal wiki",
    "developer-tools": r"developer tool|code review|version control|git client|debugg|devtools",
    "analytics": r"analytics|dashboard|data visuali|business intelligence",
    "personal-finance": r"budget|personal financ|expense track|spending",
    "habit-tracking": r"habit track|habit build|daily routine",
    "scheduling": r"calendar|appointment|schedul|booking",
}


class Group(BaseModel):
    card: IdeaCard
    sources: list[SourceRecord]
    first_citations: list[SourceRecord]
    identities: list[str]


class Excluded(BaseModel):
    record: SourceRecord
    reason: str


class Snapshot(BaseModel):
    version: str
    groups: list[Group]
    excluded: list[Excluded]


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def clean(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value)
    return " ".join("".join(
        " " if unicodedata.category(char).startswith("C") else char for char in normalized
    ).split())


def slug(text: str) -> str:
    return "-".join(WORD.findall(clean(text).casefold()))[:80]


def url_key(value: str, *, project: bool = False) -> str | None:
    try:
        url = urlsplit(value)
        host = (url.hostname or "").casefold().removeprefix("www.")
        if url.scheme not in {"http", "https"} or not host or url.username or url.password:
            return None
        if url.port not in {None, 80, 443}:
            return None
    except ValueError:
        return None
    path = url.path.rstrip("/")
    segments = path.strip("/").split("/")
    if host == "github.com":
        if len(segments) == 2 or (
            project and len(segments) > 2
            and segments[2] in {"tree", "blob", "releases", "issues", "discussions", "wiki"}
        ):
            return f"{host}/{segments[0].casefold()}/{segments[1].removesuffix('.git').casefold()}"
    if host == "softwarerecs.stackexchange.com":
        match = re.match(r"/(?:questions|q)/(\d+)(?:/|$)", path)
        if match:
            return f"{host}/questions/{match[1]}"
    query = urlencode(sorted(
        (key, item) for key, item in parse_qsl(url.query, keep_blank_values=True)
        if key.casefold() not in TRACKING and not key.casefold().startswith("utm_")
    ))
    if project and (
        (host in SHARED_HOSTS and not path) or host == "news.ycombinator.com"
        or (host in {"twitter.com", "x.com", "facebook.com", "linkedin.com", "t.me"})
        or (host == "github.com")
    ):
        return None
    return f"{host}{path}" + (f"?{query}" if query else "")


def validate(record: SourceRecord) -> None:
    expected_id = "card_" + digest(f"{record.source}:{record.source_id}")[:24]
    expected_hash = digest(f"{record.title}\n{record.summary}")
    if record.card_id != expected_id or record.content_hash != expected_hash:
        raise ValueError("provider identity or content hash mismatch")
    key = url_key(record.canonical_url)
    host = HOSTS[record.source]
    identity = record.source_id
    if record.source == Source.STACKEXCHANGE:
        if not re.fullmatch(r"softwarerecs:[1-9]\d*", identity):
            raise ValueError("invalid Stack Exchange provider ID")
        expected = f"{host}/questions/{identity.split(':')[1]}"
    else:
        if not re.fullmatch(r"[1-9]\d*", identity):
            raise ValueError("invalid numeric provider ID")
        expected = f"{host}/item?id={identity}"
    if record.source == Source.GITHUB:
        if not key or not re.fullmatch(r"github\.com/[\w.-]+/[\w.-]+", key):
            raise ValueError("invalid GitHub repository URL")
    elif key != expected:
        raise ValueError("canonical URL does not match the provider ID")
    if any("\x00" in text for text in (record.title, record.summary)):
        raise ValueError("NUL in source text")


def exclusion(record: SourceRecord) -> str | None:
    title = HN_PREFIX.sub("", clean(record.title))
    summary = clean(record.summary)
    if INSTRUCTIONS.search(f"{title} {summary}"):
        return "embedded_instructions"
    if GENERAL.search(f"{title} {summary[:160]}"):
        return "directory_or_link_collection"
    if record.source == Source.GITHUB and GENERIC_CODE.search(title.split("/")[-1]):
        return "directory_or_link_collection"
    title_words = WORD.findall(title)
    summary_words = WORD.findall(summary)
    if record.source == Source.GITHUB:
        if len(summary_words) < 3 and not (len(slug(title.split("/")[-1]).split("-")) >= 3):
            return "insufficient_repository_description"
    elif record.source == Source.HACKERNEWS:
        if "show_hn" not in record.tags and not record.provenance.related_url and (
            "ask_hn" not in record.tags
            or not re.search(r"\b(tool|app|software|product|platform|system|service|build|tracker|manage)"
                             r"\w*\b", title, re.I)
        ):
            return "general_discussion"
        if len(title_words) < 3 and len(summary_words) < 8:
            return "insufficient_product_description"
    elif len(title_words) < 2 or len(summary_words) < 9:
        return "insufficient_problem_description"
    return None


def product_keys(record: SourceRecord) -> set[str]:
    canonical = url_key(record.canonical_url)
    result = {f"url:{canonical}"} if canonical else set()
    if record.source in {Source.GITHUB, Source.HACKERNEWS} and record.provenance.related_url:
        related = url_key(record.provenance.related_url, project=True)
        if related:
            result.add(f"url:{related}")
    # Identical nontrivial product descriptions can survive URL migrations.
    description = clean(record.summary).casefold()
    if len(WORD.findall(description)) >= 12:
        kind = "problem" if record.source == Source.STACKEXCHANGE else "example"
        name = slug(HN_PREFIX.sub("", record.title).split("/")[-1])
        result.add(f"text:{kind}:{digest(f'{name}:{description}')}")
    return result


def as_card(records: list[SourceRecord]) -> IdeaCard:
    primary = min(records, key=lambda item: (
        item.source is Source.STACKEXCHANGE, -len(clean(item.summary)), item.card_id
    ))
    name = HN_PREFIX.sub("", clean(primary.title))
    summary = clean(primary.summary)
    tags = {slug(tag) for record in records for tag in record.tags}
    for record in records:
        description = f"{clean(record.title)} {clean(record.summary)}".casefold()
        tags.update(niche for niche, pattern in NICHES.items() if re.search(pattern, description))
    tags.difference_update({"", "show-hn", "ask-hn", "tell-hn"})
    return IdeaCard(
        id=min(record.card_id for record in records), name=name, summary=summary or "unknown",
        problem=summary if primary.source is Source.STACKEXCHANGE and summary else "unknown",
        customer="unknown", niche_tags=sorted(tags), stage="unknown", funding_usd=None,
        source=primary.source.value, url=primary.canonical_url, published_at=primary.published_at,
        fetched_at=max(record.fetched_at for record in records),
        text=f"{name}\n{summary}".strip(),
    )


def normalize(paths: Iterable[Path]) -> tuple[Snapshot, dict[str, object]]:
    versions: dict[str, list[SourceRecord]] = defaultdict(list)
    invalid: list[dict[str, object]] = []
    input_count = 0
    for path in paths:
        with path.open("rb") as lines:
            for number, line in enumerate(lines, 1):
                input_count += 1
                try:
                    record = SourceRecord.model_validate_json(line)
                    validate(record)
                except ValidationError as error:
                    problems = ", ".join(
                        ".".join(map(str, detail["loc"])) + ":" + detail["type"]
                        for detail in error.errors(include_input=False, include_context=False)
                    )
                    invalid.append({"file": str(path), "line": number, "reason": problems})
                except ValueError as error:
                    invalid.append({"file": str(path), "line": number, "reason": str(error)})
                else:
                    versions[record.card_id].append(record)
    first: dict[str, SourceRecord] = {}
    latest: dict[str, SourceRecord] = {}
    excluded: list[Excluded] = []
    roots: dict[str, str] = {}
    owner: dict[str, str] = {}
    keys_by_id: dict[str, set[str]] = {}

    def root(card_id: str) -> str:
        while roots[card_id] != card_id:
            roots[card_id] = roots[roots[card_id]]
            card_id = roots[card_id]
        return card_id

    url_duplicates = 0
    product_duplicates = 0
    for card_id, history in sorted(versions.items()):
        history.sort(key=lambda record: (record.fetched_at, record.content_hash, record.model_dump_json()))
        first[card_id], record = history[0], history[-1]
        reason = exclusion(record)
        if reason:
            excluded.append(Excluded(record=first[card_id], reason=reason))
            continue
        latest[card_id] = record
        roots[card_id] = card_id
        canonical = f"url:{url_key(record.canonical_url)}"
        keys_by_id[card_id] = product_keys(record)
        for key in sorted(keys_by_id[card_id], key=lambda key: (key != canonical, key)):
            other = owner.setdefault(key, card_id)
            left, right = sorted([root(other), root(card_id)])
            if left == right:
                continue
            roots[right] = left
            if key == canonical and key == f"url:{url_key(latest[other].canonical_url)}":
                url_duplicates += 1
            else:
                product_duplicates += 1

    members: dict[str, list[SourceRecord]] = defaultdict(list)
    for card_id, record in latest.items():
        members[root(card_id)].append(record)
    groups = [
        Group(
            card=as_card(records), sources=records,
            first_citations=[first[record.card_id] for record in records],
            identities=sorted(set().union(*(keys_by_id[record.card_id] for record in records))),
        )
        for _, records in sorted(members.items())
    ]
    cards_by_source: Counter[str] = Counter()
    multi_source = 0
    for group in groups:
        sources = {record.source.value for record in group.sources}
        cards_by_source.update(sources)
        multi_source += len(sources) > 1
    report: dict[str, object] = {
        "normalization_version": VERSION,
        "input_records": input_count,
        "invalid_records": len(invalid),
        "invalid_details": invalid,
        "provider_id_duplicates": input_count - len(invalid) - len(versions),
        "excluded_records": len(excluded),
        "exclusions_by_reason": dict(sorted(Counter(item.reason for item in excluded).items())),
        "excluded_ids": {item.record.card_id: item.reason for item in excluded},
        "canonical_url_duplicates": url_duplicates,
        "product_duplicates": product_duplicates,
        "cross_source_product_duplicates": sum(
            len({record.source for record in group.sources}) - 1 for group in groups
        ),
        "accepted_source_records": len(latest),
        "accepted_cards": len(groups),
        "cards_by_source": dict(sorted(cards_by_source.items())),
        "accepted_records_by_source": dict(sorted(Counter(
            record.source.value for record in latest.values()
        ).items())),
        "cards_with_multiple_sources": multi_source,
    }
    return Snapshot(version=VERSION, groups=groups, excluded=excluded), report
