"""Shared scout and collection rules for normalized citation URLs."""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit

TRACKING = {"fbclid", "gclid", "ref", "source"}


def url_identity(value: str) -> str:
    url = urlsplit(value)
    host = (url.hostname or "").casefold().removeprefix("www.")
    path = url.path.rstrip("/")
    if host == "github.com" and len(path.split("/")) == 3:
        return f"{host}{path.removesuffix('.git').casefold()}"
    if host == "softwarerecs.stackexchange.com":
        match = re.match(r"/(?:questions|q)/(\d+)(?:/|$)", path)
        if match:
            return f"{host}/questions/{match[1]}"
    query = urlencode(sorted(
        (key, value) for key, value in parse_qsl(url.query, keep_blank_values=True)
        if key.casefold() not in TRACKING and not key.casefold().startswith("utm_")
    ))
    return f"{host}{path}" + (f"?{query}" if query else "")
