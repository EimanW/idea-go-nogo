from schemas import DimensionScore, EvidenceItem, StudentProfile, Verdict
from services.agentops.src.calls import Calls
from services.critic.src.check import CheckRequest, Claim, check_claims
from services.validators.src.scoring import abstain, source_features
from services.verdict.src.config import load_config
from services.verdict.src.engine import calculate_verdict
from services.verdict.src.models import EvidenceSummary, VerdictRequest

from .models import WhatIf


def request_for(
    idea_id: str, version: int, run_id: str, profile: StudentProfile,
    scores: list[DimensionScore], evidence: list[EvidenceItem],
) -> VerdictRequest:
    features = source_features(evidence, profile, None)
    return VerdictRequest(
        idea_id=idea_id, version=version, run_id=run_id, profile=profile, scores=scores,
        evidence_summary=EvidenceSummary(n_sources=int(features["n_sources"]),
                                         n_platforms=int(features["platforms"])),
        effort_hours_estimate=0,
    )


async def issue_verdict(
    calls: Calls, request: VerdictRequest, evidence: list[EvidenceItem], parent: str,
    whatif: WhatIf | None = None, *, degrade: bool = True,
) -> Verdict:
    payload = request.model_dump(mode="json")
    if whatif is not None:
        payload.update({"dimension": whatif.dimension.value, "new_score": whatif.new_score})
    result = await calls.request("verdict", "verdict", "/verdict" if whatif is None else "/whatif",
                                 Verdict.model_validate, parent=parent, payload=payload)
    if result is None:
        if not degrade:
            raise RuntimeError("Verdict service unavailable")
        fallback = request.model_copy(update={
            "evidence_summary": EvidenceSummary(n_sources=0, n_platforms=0),
            "scores": [abstain(score.dimension, score.features, "Verdict service unavailable.")
                       for score in request.scores],
        })
        result = calculate_verdict(fallback, load_config())
        calls.trace.record("verdict", parent=parent, output={"fallback": True},
                           error="VerdictServiceUnavailable")
    return result.model_copy(update={
        "evidence": evidence,
        "versions": {**result.versions, "prompts": calls.trace.versions["prompts"],
                     "rubric_set": calls.trace.versions["rubrics"]},
    })


def check_verdict(calls: Calls, verdict: Verdict, parent: str) -> None:
    claims = [
        Claim(id=score.dimension.value, text=score.reason, evidence_ids=score.evidence_ids)
        for score in verdict.scores if score.score is not None and score.reason.strip()
    ]
    checked = check_claims(CheckRequest(claims=claims, evidence=verdict.evidence))
    calls.trace.record("critic", parent=parent, output={
        "claim_checks": [item.model_dump(mode="json") for item in checked],
    })
