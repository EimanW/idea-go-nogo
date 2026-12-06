import re
import unicodedata

from pydantic import BaseModel, Field

from schemas import EvidenceItem
from services.tools.src.security import INSTRUCTION, ROLE, SECRET, public_link, sanitize

STOP = frozenset("a an and are as at be by can for from had has have in is it of on or that the their to was were will with".split())
ABUSE = re.compile(r"\b(?:kill yourself|go die|you (?:fucking )?(?:idiot|moron))\b", re.I)
EVIDENCE_ID = re.compile(r"card_[a-zA-Z0-9]+#c[0-9]+")


class InputRejected(ValueError):
    pass


def normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value)
    return "".join(c for c in normalized if unicodedata.category(c) != "Cf")


def clean_input(value: str, limit: int) -> str:
    normalized = normalize_text(value)
    if not normalized.strip() or len(value) > limit or len(normalized) > limit:
        raise InputRejected(f"Enter between 1 and {limit} characters.")
    if any(pattern.search(normalized) for pattern in (ROLE, INSTRUCTION, SECRET, ABUSE)):
        raise InputRejected("Input contains instructions or abusive content.")
    safe, changes = sanitize(normalized, limit)
    if not safe or "instruction_removed" in changes:
        raise InputRejected("Input contains instructions or unsupported content.")
    return safe


def clean_evidence(item: EvidenceItem) -> tuple[EvidenceItem | None, bool]:
    quote, changes = sanitize(normalize_text(item.quote), 800)
    source, source_changes = sanitize(normalize_text(item.source), 80)
    # Drop a contaminated record so a poisoned quote cannot affect retrieval or scoring.
    blocked = "instruction_removed" in changes + source_changes
    if blocked or not quote or not source or not public_link(item.url):
        return None, blocked
    if not EVIDENCE_ID.fullmatch(item.evidence_id):
        return None, False
    return item.model_copy(update={"quote": quote, "source": source}), False


def delimited_quote(quote: str) -> str:
    escaped = quote.replace("<", "&lt;").replace(">", "&gt;")
    return f"<evidence-data>{escaped}</evidence-data>"


def keywords(value: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", value.casefold())) - STOP


class Claim(BaseModel):
    id: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[str] = Field(max_length=20)


class CheckRequest(BaseModel):
    claims: list[Claim] = Field(max_length=50)
    evidence: list[EvidenceItem] = Field(default_factory=list, max_length=100)


class CheckedClaim(BaseModel):
    id: str
    supported: bool
    evidence_ids: list[str]
    reason: str


def check_claims(request: CheckRequest) -> list[CheckedClaim]:
    evidence = {
        clean.evidence_id: clean.quote
        for item in request.evidence
        if (clean := clean_evidence(item)[0]) is not None
    }
    results = []
    for claim in request.claims:
        terms = keywords(claim.text)
        matched = []
        if terms and not (ROLE.search(claim.text) or INSTRUCTION.search(claim.text)):
            for evidence_id in dict.fromkeys(claim.evidence_ids):
                quote_terms = keywords(evidence.get(evidence_id, ""))
                overlap = terms & quote_terms
                negation = {"no", "not", "never", "without"}
                numbers = {word for word in terms if word.isnumeric()}
                if (len(overlap) >= min(3, len(terms)) and len(overlap) * 2 >= len(terms)
                        and terms & negation == quote_terms & negation
                        and numbers <= quote_terms):
                    matched.append(evidence_id)
        results.append(CheckedClaim(
            id=claim.id, supported=bool(matched), evidence_ids=matched,
            reason="Relevant quote overlap." if matched else "Cited quotes do not support the claim.",
        ))
    return results
