from threading import RLock
from typing import Any

from fastapi import HTTPException, status
import httpx
from pydantic import ValidationError

from schemas import Dimension, Verdict

from ..api_models import DiscoverRequest, ValidateRequest
from ..downstream import DownstreamClient, FakeOrchestratorClient, RealOrchestratorClient, canned_verdict
from ..repositories.gateway import GatewayRepository
from ..repositories.sqlalchemy_repository import SQLAlchemyGatewayRepository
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
        self._finalize_lock = RLock()

    @staticmethod
    def _not_owned(resource: str) -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{resource} not found or not owned by this user",
        )

    @staticmethod
    def _downstream_error(exc: Exception) -> HTTPException:
        if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in {409, 422}:
            detail = exc.response.json().get("detail")
            if isinstance(detail, str):
                return HTTPException(exc.response.status_code, detail)
        return HTTPException(502, "Orchestrator request failed")

    def create_discover(
        self, user_id: str, payload: DiscoverRequest
    ) -> tuple[str, bool]:
        profile = self._repository.get_profile(user_id)
        real_mode = isinstance(self._downstream, RealOrchestratorClient)
        if real_mode and profile is None:
            raise HTTPException(404, "Profile not found")
        run = self._repository.create_run(user_id, "discover", "running")
        try:
            if isinstance(self._downstream, RealOrchestratorClient) and profile is not None:
                result = self._downstream.start_discover(
                    run.id, user_id, payload.query, profile=profile.profile,
                    profile_version=profile.profile_version,
                )
            else:
                result = self._downstream.start_discover(run.id, user_id, payload.query)
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            self._repository.set_run_result(run.id, "error", {"error": str(exc)})
            raise self._downstream_error(exc) from exc
        nested_result = result.get("result")
        result_payload = nested_result if isinstance(nested_result, dict) else result
        raw_ideas = result_payload.get("ideas")
        if isinstance(raw_ideas, list):
            result_payload["ideas"] = self._persist_discovery_ideas(
                user_id, run.id, raw_ideas
            )
        self._repository.set_run_result(
            run.id, str(result.get("status", "running")), result_payload
        )
        if isinstance(self._downstream, FakeOrchestratorClient):
            self._downstream.set_run_result(
                run.id, str(result.get("status", "running")), result_payload
            )
        return run.id, False

    def _persist_discovery_ideas(
        self, user_id: str, run_id: str, raw_ideas: list[object]
    ) -> list[dict[str, object]]:
        saved_ideas: list[dict[str, object]] = []
        for index, value in enumerate(raw_ideas, start=1):
            if not isinstance(value, dict):
                raise HTTPException(
                    status_code=502, detail="Orchestrator returned an invalid idea"
                )
            raw_idea = dict(value)
            title_value = raw_idea.get("title", raw_idea.get("name"))
            if not isinstance(title_value, str) or not title_value.strip():
                title_value = f"Discovered idea {index}"
            text_value = raw_idea.get("text", raw_idea.get("summary", title_value))
            if not isinstance(text_value, str) or not text_value.strip():
                text_value = title_value

            idea = self._repository.create_idea(user_id, title_value, "generated")
            idea_version = self._repository.create_idea_version(
                idea.id, 1, text_value
            )
            saved: dict[str, object] = {
                **raw_idea,
                "id": idea.id,
                "title": title_value,
                "text": text_value,
            }
            raw_verdict = raw_idea.get("verdict")
            if isinstance(raw_verdict, dict):
                try:
                    verdict = Verdict.model_validate(raw_verdict)
                except ValidationError as exc:
                    raise HTTPException(
                        status_code=502,
                        detail="Orchestrator returned an invalid verdict",
                    ) from exc
                verdict = verdict.model_copy(update={
                    "idea_id": idea.id, "version": 1, "run_id": run_id,
                    "versions": {**verdict.versions, "source_idea_id": verdict.idea_id},
                })
                verdict_payload = verdict.model_dump(mode="json")
                self._repository.save_verdict(
                    idea_version.id,
                    verdict.verdict,
                    verdict.score,
                    verdict.confidence,
                    verdict_payload,
                    verdict.scores,
                )
                if isinstance(self._downstream, FakeOrchestratorClient):
                    self._downstream.register_idea_verdict(idea.id, verdict)
                saved["verdict"] = verdict_payload
            saved_ideas.append(saved)
        return saved_ideas

    def create_validate(
        self, user_id: str, payload: ValidateRequest
    ) -> tuple[str, bool]:
        profile = self._repository.get_profile(user_id)
        if profile is None:
            raise HTTPException(status_code=404, detail="Profile not found")
        run = None
        if isinstance(self._downstream, RealOrchestratorClient):
            if payload.idea_id is not None and self._repository.get_owned_idea(payload.idea_id, user_id) is None:
                raise self._not_owned("Idea")
            run = self._repository.create_run(user_id, "validate", "running")
            try:
                title, idea_text = self._downstream.check_input(run.id, payload.title, payload.idea_text)
                payload = payload.model_copy(update={"title": title, "idea_text": idea_text})
            except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                self._repository.set_run_result(run.id, "error", {"error": "Input rejected or unavailable"})
                raise self._downstream_error(exc) from exc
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

        cached: dict[str, object] | None = None
        fake_mode = isinstance(self._downstream, FakeOrchestratorClient)
        real_mode = isinstance(self._downstream, RealOrchestratorClient)
        if self._cache is not None and not fake_mode and not real_mode:
            cache_result = self._cache.get_verdict(
                payload.idea_text, profile.profile_version, self._settings.rubric_version
            )
            record_cache_lookup(cache_result.cache_hit)
            cached = cache_result.payload

        if run is None:
            run = self._repository.create_run(user_id, "validate", "running")
        if cached is not None:
            result: dict[str, object] = cached
            cache_hit = True
            run_status = "completed"
        else:
            try:
                if isinstance(self._downstream, FakeOrchestratorClient):
                    downstream_result = self._downstream.start_validate(
                        run.id,
                        user_id,
                        idea_id,
                        payload.idea_text,
                        title=payload.title,
                    )
                elif isinstance(self._downstream, RealOrchestratorClient):
                    downstream_result = self._downstream.start_validate(
                        run.id, user_id, idea_id, payload.idea_text,
                        title=payload.title, version=version, profile=profile.profile,
                        profile_version=profile.profile_version,
                    )
                else:
                    downstream_result = self._downstream.start_validate(
                        run.id, user_id, idea_id, payload.idea_text
                    )
            except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                self._repository.set_run_result(
                    run.id, "error", {"error": str(exc)}
                )
                raise self._downstream_error(exc) from exc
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
            self._repository.save_verdict(
                idea_version.id,
                verdict.verdict,
                verdict.score,
                verdict.confidence,
                result,
                verdict.scores,
            )
            if isinstance(self._downstream, FakeOrchestratorClient):
                self._downstream.register_idea_verdict(idea_id, verdict)
            if self._cache is not None and not fake_mode:
                self._cache.set_verdict(
                    payload.idea_text,
                    profile.profile_version,
                    self._settings.rubric_version,
                    result,
                )
        self._repository.set_run_result(run.id, run_status, result)
        if isinstance(self._downstream, FakeOrchestratorClient):
            self._downstream.set_run_result(run.id, run_status, result)
        return run.id, cache_hit

    def get_run(self, run_id: str, user_id: str) -> dict[str, object]:
        run = self._repository.get_owned_run(run_id, user_id)
        if run is None:
            raise self._not_owned("Run")
        downstream_run: dict[str, object] | None = None
        if run.status in {
            "running",
            "queued",
            "pending",
            "awaiting_answer",
            "awaiting_approval",
        }:
            try:
                downstream_run = self._downstream.get_run(run_id)
            except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                raise self._downstream_error(exc) from exc
        if downstream_run is not None:
            nested_result = downstream_run.get("result")
            result = (
                nested_result
                if isinstance(nested_result, dict)
                else run.result
            )
            status_value = str(downstream_run.get("status", run.status))
            if status_value != run.status or result != run.result:
                with self._finalize_lock:
                    latest = self._repository.get_owned_run(run_id, user_id)
                    if latest is None:
                        raise self._not_owned("Run")
                    if latest.status not in {"completed", "declined", "error"}:
                        if (isinstance(self._downstream, RealOrchestratorClient)
                                and status_value == "completed" and result is not None):
                            if isinstance(self._repository, SQLAlchemyGatewayRepository):
                                try:
                                    run = self._repository.finalize_live_run(run_id, user_id, result)
                                except (ValueError, LookupError) as exc:
                                    raise HTTPException(502, "Orchestrator returned an invalid result") from exc
                            else:
                                result = self._persist_real_result(user_id, run_id, run.kind, result)
                                run = self._repository.set_run_result(run_id, status_value, result)
                        else:
                            run = self._repository.set_run_result(run_id, status_value, result)
                    else:
                        run = latest
        return {
            "run_id": run.id,
            "kind": run.kind,
            "status": run.status,
            "cost_usd": run.cost_usd,
            "result": run.result,
        }

    def _persist_real_result(
        self, user_id: str, run_id: str, kind: str, result: dict[str, object],
    ) -> dict[str, object]:
        if kind == "discover":
            ideas = result.get("ideas")
            if not isinstance(ideas, list):
                raise HTTPException(502, "Orchestrator returned an invalid discovery")
            return {**result, "ideas": self._persist_discovery_ideas(user_id, run_id, ideas)}
        verdict = Verdict.model_validate(result)
        if self._repository.get_owned_idea(verdict.idea_id, user_id) is None:
            raise self._not_owned("Idea")
        versions = self._repository.get_idea_versions(verdict.idea_id)
        version = next((item for item in versions if item.version == verdict.version), None)
        if version is None or verdict.run_id != run_id:
            raise HTTPException(502, "Orchestrator returned an invalid verdict version")
        self._repository.save_verdict(
            version.id, verdict.verdict, verdict.score, verdict.confidence, result, verdict.scores,
        )
        return result

    def authorize_run(self, run_id: str, user_id: str) -> None:
        if self._repository.get_owned_run(run_id, user_id) is None:
            raise self._not_owned("Run")

    def answer(
        self, run_id: str, user_id: str, question_id: str, answer: str
    ) -> dict[str, object]:
        self.authorize_run(run_id, user_id)
        try:
            result = self._downstream.answer(run_id, question_id, answer)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except (httpx.HTTPError, RuntimeError) as exc:
            raise self._downstream_error(exc) from exc
        if isinstance(self._downstream, FakeOrchestratorClient):
            run = self._repository.get_owned_run(run_id, user_id)
            if run is not None and run.status != "running":
                self._repository.set_run_result(run_id, "running", run.result)
        return result

    def approve(
        self, run_id: str, user_id: str, approve: bool
    ) -> dict[str, object]:
        self.authorize_run(run_id, user_id)
        decision = "approved" if approve else "declined"
        try:
            result = self._downstream.approve(run_id, approve)
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            raise self._downstream_error(exc) from exc
        self._repository.create_approval(run_id, "budget_overrun", decision)
        record_approval()
        if isinstance(self._downstream, FakeOrchestratorClient):
            status_value = str(
                result.get("status", "running" if approve else "declined")
            )
            run = self._repository.get_owned_run(run_id, user_id)
            if run is not None and run.status != status_value:
                self._repository.set_run_result(run_id, status_value, run.result)
        return result

    def challenge(
        self, idea_id: str, user_id: str, claim_id: str
    ) -> dict[str, object]:
        if self._repository.get_owned_idea(idea_id, user_id) is None:
            raise self._not_owned("Idea")
        if isinstance(self._downstream, FakeOrchestratorClient):
            latest = self._repository.get_latest_verdict(idea_id)
            if latest is not None and not self._downstream.has_idea_verdict(idea_id):
                try:
                    self._downstream.register_idea_verdict(
                        idea_id, Verdict.model_validate(latest.payload)
                    )
                except ValidationError as exc:
                    raise HTTPException(
                        status_code=502,
                        detail="Stored verdict is invalid",
                    ) from exc
        try:
            if isinstance(self._downstream, RealOrchestratorClient):
                latest = self._repository.get_latest_verdict(idea_id)
                versions = self._repository.get_idea_versions(idea_id)
                if latest is None or not versions:
                    raise HTTPException(404, "Verdict not found")
                baseline = Verdict.model_validate(latest.payload)
                result = self._downstream.challenge(
                    baseline.versions.get("source_idea_id", idea_id), claim_id,
                    version=versions[-1].version + 1, run_id=baseline.run_id,
                )
                result["idea_id"] = idea_id
            else:
                result = self._downstream.challenge(idea_id, claim_id)
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            raise self._downstream_error(exc) from exc
        if result.get("accepted") is True:
            raw_verdict = result.get("verdict")
            version_value = result.get("version")
            if not isinstance(raw_verdict, dict) or not isinstance(version_value, int):
                raise HTTPException(
                    status_code=502,
                    detail="Orchestrator challenge returned an invalid verdict",
                )
            try:
                verdict = Verdict.model_validate(raw_verdict)
            except ValidationError as exc:
                raise HTTPException(
                    status_code=502,
                    detail="Orchestrator challenge returned an invalid verdict",
                ) from exc
            versions = self._repository.get_idea_versions(idea_id)
            if not versions or version_value != versions[-1].version + 1:
                raise HTTPException(
                    status_code=502,
                    detail="Orchestrator challenge returned an invalid version",
                )
            if verdict.idea_id != idea_id:
                verdict = verdict.model_copy(update={
                    "idea_id": idea_id,
                    "versions": {**verdict.versions, "source_idea_id": verdict.idea_id},
                })
            version = self._repository.create_idea_version(
                idea_id, version_value, versions[-1].text
            )
            self._repository.save_verdict(
                version.id,
                verdict.verdict,
                verdict.score,
                verdict.confidence,
                verdict.model_dump(mode="json"),
                verdict.scores,
            )
            return {
                **result,
                "version": version_value,
                "verdict": verdict.model_dump(mode="json"),
            }
        return result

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
            if isinstance(self._downstream, FakeOrchestratorClient):
                latest = self._repository.get_latest_verdict(idea_id)
                baseline = (
                    Verdict.model_validate(latest.payload)
                    if latest is not None
                    else canned_verdict(idea_id, versions[-1].version)
                )
                verdict = self._downstream.whatif_from_verdict(
                    idea_id, next_version, dimension, new_score, baseline
                )
            elif isinstance(self._downstream, RealOrchestratorClient):
                latest = self._repository.get_latest_verdict(idea_id)
                if latest is None:
                    raise HTTPException(404, "Verdict not found")
                baseline = Verdict.model_validate(latest.payload)
                source_id = baseline.versions.get("source_idea_id", idea_id)
                verdict = self._downstream.whatif(
                    source_id, next_version, dimension, new_score, run_id=baseline.run_id,
                )
                if source_id != idea_id:
                    verdict = verdict.model_copy(update={
                        "idea_id": idea_id,
                        "versions": {**verdict.versions, "source_idea_id": source_id},
                    })
            else:
                verdict = self._downstream.whatif(
                    idea_id, next_version, dimension, new_score
                )
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            raise self._downstream_error(exc) from exc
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
        if isinstance(self._downstream, FakeOrchestratorClient):
            self._downstream.register_idea_verdict(idea_id, verdict)
        profile = self._repository.get_profile(user_id)
        if (profile is not None and self._cache is not None
                and not isinstance(self._downstream, RealOrchestratorClient)):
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
