"""Translate the three approved search APIs into versioned acquisition records."""

import hashlib
import re
from datetime import UTC, datetime
from typing import Any

from schemas.acquisition import Provenance, SearchRequest, SearchResponse, Source, SourceRecord

from .security import ENDPOINTS, Changes, public_link, sanitize


def search_params(request: SearchRequest) -> dict[str, str | int]:
    after, before = request.published_after, request.published_before
    if request.source == Source.HACKERNEWS:
        filters = []
        if after:
            filters.append(f"created_at_i>={int(after.timestamp())}")
        if before:
            filters.append(f"created_at_i<{int(before.timestamp())}")
        return {
            "query": request.query, "page": request.page - 1, "hitsPerPage": request.limit,
            "tags": {"all": "story", "ask": "story,ask_hn", "show": "story,show_hn"}[request.mode],
            "numericFilters": ",".join(filters),
        }
    if request.source == Source.GITHUB:
        # Only words enter GitHub's query language; the server owns all qualifiers.
        query = " ".join(re.findall(r"[^\W_]+", request.query.casefold())[:12])
        if not query:
            raise ValueError("empty GitHub query")
        query += " is:public archived:false fork:false in:name,description,topics"
        if after:
            query += f" created:>={after.astimezone(UTC).isoformat(timespec='seconds')}"
        if before:
            query += f" created:<{before.astimezone(UTC).isoformat(timespec='seconds')}"
        return {"q": query, "page": request.page, "per_page": request.limit}
    params: dict[str, str | int] = {
        "q": request.query, "page": request.page, "pagesize": request.limit,
        "site": "softwarerecs", "order": "desc", "sort": "relevance",
        "closed": "false", "filter": "withbody",
    }
    if after:
        params["fromdate"] = int(after.timestamp())
    if before:
        params["todate"] = int(before.timestamp()) - 1
    return params


def unsigned(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def provider_id(value: object) -> str:
    identity = str(value)
    if not re.fullmatch(r"[1-9][0-9]{0,19}", identity):
        raise ValueError("invalid provider ID")
    return identity


def optional_text(value: object) -> str:
    return value if isinstance(value, str) else ""


def string_list(values: object) -> list[str]:
    return [value for value in values if isinstance(value, str)] if isinstance(values, list) else []


def timestamp(value: object) -> datetime | None:
    try:
        if isinstance(value, str):
            parsed = datetime.fromisoformat(value)
            return parsed.astimezone(UTC) if parsed.tzinfo is not None else None
        if type(value) is int:
            return datetime.fromtimestamp(value, UTC)
    except (ValueError, OSError, OverflowError):
        pass
    return None


def normalize(source: Source, row: dict[str, Any], fetched_at: datetime) -> SourceRecord:
    tags: list[str] = []
    author = author_url = license_name = related_url = None
    if source == Source.HACKERNEWS:
        source_id = provider_id(row.get("objectID"))
        url = f"https://news.ycombinator.com/item?id={source_id}"
        title, summary = row.get("title"), row.get("story_text")
        published = timestamp(row.get("created_at_i")) or timestamp(row.get("created_at"))
        author = optional_text(row.get("author"))
        related_url = public_link(optional_text(row.get("url")))
        tags = [tag for tag in string_list(row.get("_tags")) if tag in {"ask_hn", "show_hn"}]
        if author and re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", author):
            author_url = f"https://news.ycombinator.com/user?id={author}"
    elif source == Source.GITHUB:
        source_id = provider_id(row.get("id"))
        full_name = optional_text(row.get("full_name"))
        if (
            row.get("private") is not False or row.get("visibility", "public") != "public"
            or not re.fullmatch(r"[\w.-]+/[\w.-]+", full_name, flags=re.ASCII)
            or any(segment in {".", ".."} for segment in full_name.split("/"))
        ):
            raise ValueError("non-public or invalid repository")
        url = f"https://github.com/{full_name}"
        title, summary = full_name, row.get("description")
        published = timestamp(row.get("created_at"))
        tags = string_list(row.get("topics"))
        language = optional_text(row.get("language"))
        if language:
            tags.append(language)
        license_data = row.get("license")
        if isinstance(license_data, dict):
            license_name = optional_text(license_data.get("spdx_id"))
        author = full_name.split("/")[0]
        author_url = f"https://github.com/{author}"
        related_url = public_link(optional_text(row.get("homepage")))
    else:
        identity = provider_id(row.get("question_id"))
        source_id = f"softwarerecs:{identity}"
        url = f"https://softwarerecs.stackexchange.com/questions/{identity}"
        title, summary = row.get("title"), row.get("body")
        published = timestamp(row.get("creation_date"))
        tags = string_list(row.get("tags"))
        license_name = optional_text(row.get("content_license"))
        owner = row.get("owner")
        if isinstance(owner, dict):
            author = optional_text(owner.get("display_name"))
            link = optional_text(owner.get("link"))
            if link.startswith("https://softwarerecs.stackexchange.com/users/"):
                author_url = public_link(link)

    clean_title, title_changes = sanitize(optional_text(title), 240)
    clean_summary, summary_changes = sanitize(optional_text(summary), 800)
    if not clean_title:
        raise ValueError("no usable title")
    clean_tags: list[str] = []
    changes: Changes = title_changes + summary_changes
    for tag in tags[:20]:
        clean_tag, tag_changes = sanitize(tag, 60)
        changes.extend(tag_changes)
        if clean_tag and clean_tag not in clean_tags:
            clean_tags.append(clean_tag)
    clean_author, author_changes = sanitize(author or "", 100)
    clean_license, license_changes = sanitize(license_name or "", 80)
    changes.extend(author_changes + license_changes)
    if not clean_author:
        author_url = None

    return SourceRecord(
        card_id="card_" + hashlib.sha256(f"{source.value}:{source_id}".encode()).hexdigest()[:24],
        source=source, source_id=source_id, canonical_url=url, title=clean_title,
        summary=clean_summary, tags=clean_tags, published_at=published, fetched_at=fetched_at,
        content_hash=hashlib.sha256(f"{clean_title}\n{clean_summary}".encode()).hexdigest(),
        provenance=Provenance(
            endpoint=ENDPOINTS[source], author=clean_author or None, author_url=author_url,
            license_name=clean_license or None, related_url=related_url,
            changes=list(dict.fromkeys(changes)),
        ),
    )


def parse_page(request: SearchRequest, payload: dict[str, Any]) -> SearchResponse:
    source = request.source
    quota_remaining = unsigned(payload.get("quota_remaining"))
    rows = payload.get("hits" if source == Source.HACKERNEWS else "items")
    if not isinstance(rows, list) or len(rows) > request.limit:
        raise ValueError("invalid page")
    if source == Source.HACKERNEWS:
        pages = unsigned(payload.get("nbPages"))
        if pages is None:
            raise ValueError("missing page count")
        more = pages > request.page
    elif source == Source.GITHUB:
        total = unsigned(payload.get("total_count"))
        if total is None:
            raise ValueError("missing result count")
        more = min(total, 1000) > request.page * request.limit
    else:
        has_more = payload.get("has_more")
        if not isinstance(has_more, bool):
            raise ValueError("missing pagination flag")
        more = has_more

    fetched_at = datetime.now(UTC)
    records = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            records.append(normalize(source, row, fetched_at))
        except ValueError:
            continue
    next_page = request.page + 1
    within_bounds = next_page <= 25 and (
        source != Source.GITHUB or next_page * request.limit <= 1000
    )
    return SearchResponse(
        source=source, status="ok" if records else ("malformed" if rows else "empty"),
        records=records, next_page=next_page if more and within_bounds else None,
        dropped=len(rows) - len(records), quota_remaining=quota_remaining,
        truncated=(more and not within_bounds) or payload.get("incomplete_results") is True,
    )
