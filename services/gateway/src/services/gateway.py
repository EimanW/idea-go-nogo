from typing import Any

from fastapi import HTTPException, status
import httpx
from pydantic import ValidationError

from schemas import Dimension, Verdict

from ..api_models import DiscoverRequest, ValidateRequest
from ..downstream import DownstreamClient
from ..repositories.gateway import GatewayRepository
from ..services.cache import VerdictCacheService
from ..services.metrics import record_approval, record_cache_lookup
from ..settings import Settings


class GatewayService:
    def __init__(
        self,
        repository: GatewayRepository,
        downstream: DownstreamClient,
        settings: Settings,
        cache: VerdictCacheService | None,
    ) -> None:
        self._repository = repository
        self._downstream = downstream
        self._settings = settings
        self._cache = cache

    @staticmethod
    def _not_owned(resource: str) -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{resource} not found or not owned by this user",
        )

    def create_discover(
        self, user_id: str, payload: DiscoverRequest
    ) -> tuple[str, bool]:
        run = self._repository.create_run(user_id, "discover", "running")
        try:
            result = self._downstream.start_discover(run.id, user_id, payload.query)
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            self._repository.set_run_result(run.id, "error", {"error": str(exc)})
            raise HTTPException(
                status_code=502, detail="Orchestrator request failed"
            ) from exc
        nested_result = result.get("result")
        result_payload = nested_result if isinstance(nested_result, dict) else result
        self._repository.set_run_result(
            run.id, str(result.get("status", "running")), result_payload
        )
        return run.id, False

    def create_validate(
        self, user_id: str, payload: ValidateRequest
    ) -> tuple[str, bool]:
        if self._repository.get_profile(user_id) is None:
            raise HTTPException(status_code=404, detail="Profile not found")
        if payload.idea_id is None:
            idea = self._repository.create_idea(user_id, payload.title, "own")
            idea_id = idea.id
            version = 1
        else:
            owned_idea = self._repository.get_owned_idea(payload.idea_id, user_id)
            if owned_idea is None:
                raise self._not_owned("Idea")
            versions = self._repository.get_idea_versions(owned_idea.id)
            version = versions[-1].version + 1 if versions else 1
            idea_id = owned_idea.id
        idea_version = self._repository.create_idea_version(
            idea_id, version, payload.idea_text
        )

        profile = self._repository.get_profile(user_id)
        assert profile is not None
        cached: dict[str, object] | None = None
        if self._cache is not None:
            cache_result = self._cache.get_verdict(
                payload.idea_text, profile.profile_version, self._settings.rubric_version
            )
            record_cache_lookup(cache_result.cache_hit)
            cached = cache_result.payload

        run = self._repository.create_run(user_id, "validate", "running")
        if cached is not None:
            result: dict[str, object] = cached
            cache_hit = True
            run_status = "completed"
        else:
            try:
                downstream_result = self._downstream.start_validate(
                    run.id, user_id, idea_id, payload.idea_text
                )
            except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                self._repository.set_run_result(
                    run.id, "error", {"error": str(exc)}
                )
                raise HTTPException(
                    status_code=502, detail="Orchestrator request failed"
                ) from exc
            response_result = downstream_result.get("result")
            result = response_result if isinstance(response_result, dict) else downstream_result
            cache_hit = False
            run_status = str(downstream_result.get("status", "running"))
            if self._cache is not None and run_status == "completed":
                self._cache.set_verdict(
                    payload.idea_text,
                    profile.profile_version,
                    self._settings.rubric_version,
                    result,
                )
        try:
            verdict = Verdict.model_validate(result)
        except ValidationError:
            verdict = None
        if verdict is not None:
            verdict = verdict.model_copy(
                update={"idea_id": idea_id, "version": version, "run_id": run.id}
            )
            result = verdict.model_dump(mode="json")
            if verdict.score is not None and verdict.confidence is not None:
                self._repository.save_verdict(
                    idea_version.id,
                    verdict.verdict,
                    verdict.score,
                    verdict.confidence,
                    result,
                    verdict.scores,
                )
            if self._cache is not None:
                self._cache.set_verdict(
                    payload.idea_text,
                    profile.profile_version,
                    self._settings.rubric_version,
                    result,
                )
        self._repository.set_run_result(run.id, run_status, result)
        return run.id, cache_hit

    def get_run(self, run_id: str, user_id: str) -> dict[str, object]:
        run = self._repository.get_owned_run(run_id, user_id)
        if run is None:
            raise self._not_owned("Run")
        downstream_run = None
        if run.status in {"running", "queued", "pending"}:
            try:
                downstream_run = self._downstream.get_run(run_id)
            except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                raise HTTPException(
                    status_code=502, detail="Orchestrator request failed"
                ) from exc
        if downstream_run is not None:
            nested_result = downstream_run.get("result")
            result = (
                nested_result
                if isinstance(nested_result, dict)
                else run.result
            )
            status_value = str(downstream_run.get("status", run.status))
            if status_value != run.status or result != run.result:
                run = self._repository.set_run_result(run_id, status_value, result)
        return {
            "run_id": run.id,
            "kind": run.kind,
            "status": run.status,
            "cost_usd": run.cost_usd,
            "result": run.result,
        }

    def authorize_run(self, run_id: str, user_id: str) -> None:
        if self._repository.get_owned_run(run_id, user_id) is None:
            raise self._not_owned("Run")

    def answer(
        self, run_id: str, user_id: str, question_id: str, answer: str
    ) -> dict[str, object]:
        self.authorize_run(run_id, user_id)
        try:
            return self._downstream.answer(run_id, question_id, answer)
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            raise HTTPException(
                status_code=502, detail="Orchestrator request failed"
            ) from exc

    def approve(
        self, run_id: str, user_id: str, approve: bool
    ) -> dict[str, object]:
        self.authorize_run(run_id, user_id)
        decision = "approved" if approve else "declined"
        self._repository.create_approval(run_id, "budget_overrun", decision)
        record_approval()
        try:
            return self._downstream.approve(run_id, approve)
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            raise HTTPException(
                status_code=502, detail="Orchestrator request failed"
            ) from exc

    def challenge(
        self, idea_id: str, user_id: str, claim_id: str
    ) -> dict[str, object]:
        if self._repository.get_owned_idea(idea_id, user_id) is None:
            raise self._not_owned("Idea")
        try:
            return self._downstream.challenge(idea_id, claim_id)
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            raise HTTPException(
                status_code=502, detail="Orchestrator request failed"
            ) from exc

    def whatif(
        self,
        idea_id: str,
        user_id: str,
        dimension: Dimension,
        new_score: float,
    ) -> tuple[int, Verdict]:
        idea = self._repository.get_owned_idea(idea_id, user_id)
        if idea is None:
            raise self._not_owned("Idea")
        versions = self._repository.get_idea_versions(idea_id)
        if not versions:
            raise HTTPException(status_code=404, detail="Idea version not found")
        next_version = versions[-1].version + 1
        updated_text = versions[-1].text
        try:
            verdict = self._downstream.whatif(
                idea_id, next_version, dimension, new_score
            )
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            raise HTTPException(
                status_code=502, detail="Orchestrator request failed"
            ) from exc
        if verdict.score is None or verdict.confidence is None:
            raise HTTPException(
                status_code=502, detail="What-if verdict did not include scores"
            )
        version = self._repository.create_idea_version(
            idea_id, next_version, updated_text
        )
        payload: dict[str, Any] = verdict.model_dump(mode="json")
        self._repository.save_verdict(
            version.id,
            verdict.verdict,
            verdict.score,
            verdict.confidence,
            payload,
            verdict.scores,
        )
        profile = self._repository.get_profile(user_id)
        if profile is not None and self._cache is not None:
            self._cache.set_verdict(
                updated_text,
                profile.profile_version,
                self._settings.rubric_version,
                payload,
            )
        return next_version, verdict

    def list_ideas(self, user_id: str) -> list[dict[str, object]]:
        return [
            {
                "id": idea.id,
                "title": idea.title,
                "source": idea.source,
                "created_at": idea.created_at,
            }
            for idea in self._repository.list_ideas(user_id)
        ]

    def get_idea_versions(
        self, idea_id: str, user_id: str
    ) -> list[dict[str, object]]:
        if self._repository.get_owned_idea(idea_id, user_id) is None:
            raise self._not_owned("Idea")
        return [
            {
                "version": version.version,
                "text": version.text,
                "created_at": version.created_at,
            }
            for version in self._repository.get_idea_versions(idea_id)
        ]

    def compare(self, user_id: str, idea_a: str, idea_b: str) -> dict[str, object]:
        for idea_id in (idea_a, idea_b):
            if self._repository.get_owned_idea(idea_id, user_id) is None:
                raise self._not_owned("Idea")
        verdict_a = self._repository.get_latest_verdict(idea_a)
        verdict_b = self._repository.get_latest_verdict(idea_b)
        payload_a = verdict_a.payload if verdict_a is not None else {}
        payload_b = verdict_b.payload if verdict_b is not None else {}
        scores_a = self._dimension_values(payload_a)
        scores_b = self._dimension_values(payload_b)
        dimensions = {
            dimension.value: {
                "a": scores_a.get(dimension.value),
                "b": scores_b.get(dimension.value),
            }
            for dimension in Dimension
        }
        return {
            "idea_a": {"id": idea_a, "verdict": payload_a.get("verdict")},
            "idea_b": {"id": idea_b, "verdict": payload_b.get("verdict")},
            "dimensions": dimensions,
        }

    @staticmethod
    def _dimension_values(payload: dict[str, object]) -> dict[str, float | None]:
        scores = payload.get("scores")
        if not isinstance(scores, list):
            return {}
        values: dict[str, float | None] = {}
        for item in scores:
            if isinstance(item, dict):
                name = item.get("dimension")
                score = item.get("score")
                if isinstance(name, str) and (
                    isinstance(score, (float, int)) or score is None
                ):
                    values[name] = float(score) if score is not None else None
        return values
