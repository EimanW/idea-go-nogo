from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

REQUESTS = Counter(
    "gateway_requests_total",
    "HTTP requests served by the gateway",
    ("method", "route", "status"),
)
LATENCY = Histogram(
    "gateway_request_duration_seconds",
    "Gateway request latency by route",
    ("method", "route"),
)
CACHE_REQUESTS = Counter(
    "gateway_cache_requests_total", "Verdict and retrieval cache lookups"
)
CACHE_HITS = Counter("gateway_cache_hits_total", "Cache lookups served from cache")
CACHE_HIT_RATE = Gauge("gateway_cache_hit_rate", "Fraction of cache lookups served from cache")
APPROVALS = Counter("gateway_approvals_total", "Recorded run approval decisions")
_cache_hits = 0
_cache_requests = 0


def record_cache_lookup(cache_hit: bool) -> None:
    global _cache_hits, _cache_requests
    _cache_requests += 1
    CACHE_REQUESTS.inc()
    if cache_hit:
        _cache_hits += 1
        CACHE_HITS.inc()
    CACHE_HIT_RATE.set(_cache_hits / _cache_requests)


def record_approval() -> None:
    APPROVALS.inc()


def prometheus_payload() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
