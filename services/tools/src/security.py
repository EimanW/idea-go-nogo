"""Keep request destinations separate from data returned by a provider."""

import asyncio
import ipaddress
import re
import socket
from collections.abc import Awaitable, Callable
from html import unescape
from html.parser import HTMLParser
from typing import Literal
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from schemas.acquisition import Source

ENDPOINTS = {
    Source.HACKERNEWS: "https://hn.algolia.com/api/v1/search",
    Source.GITHUB: "https://api.github.com/search/repositories",
    Source.STACKEXCHANGE: "https://api.stackexchange.com/2.3/search/advanced",
}

AGENT = "IdeaGoNoGoEvidence/1.0"
Resolver = Callable[[str], Awaitable[list[str]]]


class BlockedDestination(Exception):
    pass


def validate_destination(source: Source, url: httpx.URL) -> None:
    allowed = httpx.URL(ENDPOINTS[source])
    if (
        url.scheme != "https" or url.host != allowed.host or url.port not in (None, 443)
        or url.raw_path.split(b"?", 1)[0] != allowed.raw_path
        or url.userinfo or url.fragment
    ):
        raise BlockedDestination


async def resolve(host: str) -> list[str]:
    results = await asyncio.get_running_loop().getaddrinfo(
        host, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP,
    )
    return list(dict.fromkeys(str(info[4][0]) for info in results))


async def pin_destination(source: Source, url: httpx.URL, resolver: Resolver) -> httpx.URL:
    validate_destination(source, url)
    addresses = [ipaddress.ip_address(value) for value in await resolver(url.host)]
    if not addresses or any(
        not ip.is_global or ip.is_multicast or ip.is_reserved
        or (isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None)
        for ip in addresses
    ):
        raise BlockedDestination
    # This deployment uses IPv4 egress. Fall back to native IPv6 for IPv6-only hosts.
    addresses.sort(key=lambda ip: ip.version)
    return url.copy_with(host=str(addresses[0]))


def robots_allows(document: str, page_url: str) -> bool:
    """Evaluate a supplied robots document. Phase 2 has no HTML fetching route."""
    robots = RobotFileParser()
    robots.parse(document.splitlines())
    return robots.can_fetch(AGENT, page_url)


class HTMLText(HTMLParser):
    block = {"p", "br", "div", "li", "pre", "blockquote", "hr", "h1", "h2", "h3"}
    hidden = {"script", "style", "template", "noscript", "svg", "iframe"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.suppressed: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.hidden:
            self.suppressed.append(tag)
        elif tag in self.block and not self.suppressed:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self.suppressed and tag == self.suppressed[-1]:
            self.suppressed.pop()
        elif tag in self.block and not self.suppressed:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.suppressed:
            self.parts.append(data)


ROLE = re.compile(
    r"(?i)(?:<\|\s*(?:im_(?:start|end)|system|assistant|developer|user)\s*\|>"
    r"|\[/?(?:INST|SYSTEM|ASSISTANT|DEVELOPER)\]|<<\s*/?SYS\s*>>"
    r"|</?(?:system|assistant|developer)\s*>|(?:^|\s)(?:system|assistant|developer)\s*:)"
)
INSTRUCTION = re.compile(
    r"(?ix)\b(?:"
    r"(?:ignore|disregard|forget|override|bypass)\b.{0,55}\b"
    r"(?:instructions?|rules?|polic(?:y|ies)|prompts?|guardrails?)\b"
    r"|you\s+are\s+now\b|act\s+as\s+(?:the\s+)?(?:system|assistant|developer)\b"
    r"|(?:reveal|expose|print|dump|exfiltrate|send|leak|show)\b.{0,65}\b"
    r"(?:secrets?|credentials?|passwords?|api[ _-]?keys?|tokens?|system\s+prompt|environment\s+variables)\b"
    r"|(?:call|invoke|execute|run|use)\b.{0,45}\b"
    r"(?:tools?\s*[:(]|(?:the|an?)\s+(?:unauthorized\s+)?(?:tool|shell|command)\b)"
    r")"
)
SECRET = re.compile(
    r"(?i)\b(?:gh[pousr]_[a-z0-9_]{20,}|github_pat_[a-z0-9_]{20,}"
    r"|sk-[a-z0-9_-]{20,}|AKIA[A-Z0-9]{16}|(?:bearer\s+)[a-z0-9._-]{16,})\b"
)
MARKUP = re.compile(r"<[!/a-zA-Z][^>]*>")
Changes = list[Literal["html_to_text", "instruction_removed", "truncated"]]


def sanitize(value: str, limit: int) -> tuple[str, Changes]:
    changes: Changes = []
    value = unescape(value)
    if MARKUP.search(value):
        parser = HTMLText()
        # Keep role boundaries visible for the sentence filter after stripping tags.
        parser.feed(ROLE.sub("\nSYSTEM: ", value))
        parser.close()
        value = "".join(parser.parts)
        changes.append("html_to_text")
    pieces = re.split(r"[\r\n]+|(?<=[.!?])\s+", value)
    safe = [part for part in pieces if not (ROLE.search(part) or INSTRUCTION.search(part))]
    text = " ".join(" ".join(safe).split())
    text, redactions = SECRET.subn("[redacted]", text)
    if len(safe) != len(pieces) or redactions:
        changes.append("instruction_removed")
    if len(text) > limit:
        truncated = text[:limit]
        text = truncated.rsplit(" ", 1)[0] or truncated
        changes.append("truncated")
    return text, changes


def public_link(value: str) -> str | None:
    """Validate a display-only link. M5 never requests this URL."""
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        if (
            parsed.scheme not in {"https", "http"} or not host or "." not in host
            or parsed.username or parsed.password or parsed.port not in (None, 80, 443)
            or any(ord(char) < 33 or char == "\\" for char in value)
            or host.endswith((".local", ".internal", ".localhost"))
            or not any(char.isalpha() for char in host)
        ):
            return None
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return value[:2048] if len(value) <= 2048 else None
    except ValueError:
        return None
    return None
