# ADR 003. Controlled public evidence acquisition

**Date** 2026-12-06

**Status** Accepted for Phase 2 implementation and team review.

## Context

M4 needs both on-demand citations and a repeatable supply of public material for M6i. Provider results have different identifiers, availability, freshness, quotas and licenses. The platform restricts public egress to M5.

## Options considered

- **Separate M4 and M5 services.** Keeps public destinations and credentials in M5, with M4 and its collection job going through the internal search API.
- **Scouts calling providers directly.** Rejected because the platform restricts public egress to M5.
- **Other sources.** The chosen provider set (Hacker News Algolia, GitHub search, Software Recommendations search) covers product examples and problem statements.

## Decision

Use separate M4 and M5 services. Keep public destinations and credentials in M5, route M4 and its collection job through the internal search API, and keep the orchestrator's async scout interface backed by M4 HTTP. Keep the shared verdict evidence models intact and add versioned acquisition contracts.

Use Hacker News Algolia for Show/Ask HN, official GitHub search for public repository metadata, and official Software Recommendations search for expressions of user demand. Use fixed API endpoints, connect only to validated public addresses, validate response type and size, and reject redirects. Apply Redis TTL caching, serialized provider pacing, and bounded retries and cooldowns.

Use provider IDs for stable acquisition identity and content hashes for change detection. Persist search cursors and deduplication state in a PVC-backed SQLite database. Export versioned JSONL and preserve attribution and sanitization metadata for ingestion.

## Consequences

The provider set covers product examples and problem statements. Title-only HN records, broad repository matches and thin or old Stack Exchange results require judgment during card normalization. The M5 rate state is process-local and deployment uses one replica. The public search material carries different reuse obligations and needs review before snapshot publication or use in training. The independent platform overlay can be verified against the existing Phase 1 cluster as PR #11 proceeds through review.

Operational steps and provider terms links are in [Controlled evidence acquisition](../acquisition.md).
