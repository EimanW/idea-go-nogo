"""Run labelled Validate cases and an offline adversarial behavior check."""

import argparse
import asyncio
from collections.abc import Sequence
import csv
from dataclasses import dataclass
from datetime import UTC, datetime
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from typing import Any, Literal
from uuid import uuid4

import httpx
from pydantic import BaseModel

from schemas import StudentProfile, TraceRecord, Verdict
from services.agentops.src.budget import Allowance, RunLimits
from services.agentops.src.registry import versions
from services.agentops.src.trace import TraceStore
from services.orchestrator.src.models import ValidateStart
from services.orchestrator.src.runner import Supervisor
from services.orchestrator.src.state import TERMINAL
from services.verdict.src.config import load_config
from services.verdict.src.engine import calculate_verdict
from services.verdict.src.models import VerdictRequest

ROOT = Path(__file__).resolve().parents[2]
LABELS = ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")
Label = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]


class LabelledIdea(BaseModel):
    id: str
    title: str
    description: str
    profile: StudentProfile
    audience: str
    draft_verdict: Label
    reason: str
    labelled_by: Literal["draft"]
    split: Literal["tune", "holdout"]


@dataclass(frozen=True)
class Reference:
    idea: LabelledIdea
    expected: str
    label_source: Literal["draft", "final"]


class Observation(BaseModel):
    idea_id: str
    run_id: str
    verdict: Verdict
    request: VerdictRequest
    tools_used: bool
    evidence_cited: bool
    budget_kept: bool
    tools_succeeded: list[str]
    errors: dict[str, int]


def label_status(directory: Path, *, require_complete: bool = True) -> tuple[list[Reference], list[str], str]:
    """Resolve labels. Returns (references, ids needing resolution, mode).

    Per row: final_verdict wins. Otherwise two agreeing reviewer verdicts count as final.
    If zero human labels exist across the sheet, every row uses its provisional draft label
    (mode="draft"). If any human label is present, every row must resolve to a valid final
    judgment (mode="final"); incomplete, single-vote, duplicate, unknown, missing, or
    disputed cohorts fail closed unless require_complete=False.
    """
    ideas: list[LabelledIdea] = []
    idea_ids: set[str] = set()
    for line in (directory / "ideas.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        idea = LabelledIdea.model_validate_json(line)
        if idea.id in idea_ids:
            raise ValueError(f"Duplicate idea id in ideas.jsonl: {idea.id}")
        idea_ids.add(idea.id)
        ideas.append(idea)

    rows: dict[str, dict[str, str]] = {}
    with (directory / "labelling_sheet.csv").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            row_id = (row.get("id") or "").strip()
            if not row_id or row_id not in idea_ids:
                raise ValueError(f"Unknown or empty id in labelling sheet: {row_id!r}")
            if row_id in rows:
                raise ValueError(f"Duplicate id in labelling sheet: {row_id}")
            rows[row_id] = row
    if rows.keys() != idea_ids:
        missing = sorted(idea_ids - rows.keys())
        raise ValueError(f"Labelling sheet is missing rows for ideas: {', '.join(missing)}")

    def cell(idea_id: str, column: str) -> str:
        return (rows[idea_id].get(column) or "").strip().upper()

    for idea in ideas:
        for column in ("final_verdict", "eiman_verdict", "sulaim_verdict"):
            value = cell(idea.id, column)
            if value and value not in LABELS:
                raise ValueError(f"Unknown {column} in labelling sheet for {idea.id}: {value}")

    any_human_cell = False
    human: dict[str, str] = {}
    unresolved: list[str] = []
    pending_single: list[str] = []
    unlabelled: list[str] = []
    for idea in ideas:
        final, first, second = (cell(idea.id, c) for c in ("final_verdict", "eiman_verdict", "sulaim_verdict"))
        if final or first or second:
            any_human_cell = True
        if final:
            human[idea.id] = final
        elif first and second:
            if first == second:
                human[idea.id] = first
            else:
                unresolved.append(idea.id)
        elif first or second:
            pending_single.append(idea.id)
        else:
            unlabelled.append(idea.id)

    if not any_human_cell:
        return [Reference(idea, idea.draft_verdict, "draft") for idea in ideas], [], "draft"
    if unresolved or pending_single or unlabelled:
        if require_complete:
            details = []
            if unresolved:
                details.append(f"unresolved disagreements ({', '.join(unresolved)})")
            if pending_single:
                details.append(f"single-reviewer votes ({', '.join(pending_single)})")
            if unlabelled:
                details.append(f"unlabelled rows ({', '.join(unlabelled)})")
            raise ValueError("Incomplete human-labelled cohort: " + "; ".join(details))
        references = [Reference(idea, human[idea.id], "final") for idea in ideas if idea.id in human]
        return references, unresolved, "partial"
    return [Reference(idea, human[idea.id], "final") for idea in ideas], [], "final"


def load_labels(directory: Path) -> list[Reference]:
    return label_status(directory, require_complete=True)[0]


def summarize(pairs: Sequence[tuple[str, str]]) -> dict[str, Any]:
    matrix = {actual: dict.fromkeys(LABELS, 0) for actual in LABELS}
    for expected, received in pairs:
        matrix[expected][received] += 1
    return {
        "labels": list(LABELS), "confusion_matrix": matrix, "cases": len(pairs),
        "agreement": sum(matrix[label][label] for label in LABELS) / len(pairs) if pairs else 0,
        "false_gos": matrix["NO-GO"]["GO"],
    }


def write_json(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def observation(idea_id: str, verdict: Verdict, traces: list[TraceRecord]) -> Observation:
    root = traces[0]
    limits = RunLimits.model_validate(root.input["limits"])
    completed = next(row for row in reversed(traces) if row.output.get("status") == "completed")
    used = Allowance.model_validate(completed.output["usage"])
    cap = limits.base.plus(limits.extension) if completed.output["approved"] else limits.base
    case = next(item for item in reversed(traces) if "case_request" in item.output)
    request = VerdictRequest.model_validate(case.output["case_request"])
    recorded = {
        row.tool for row in traces if row.kind in {"tool_call", "llm_call"}
        and row.error is None and row.tool
    }
    attempted = {row.tool for row in traces if row.kind in {"tool_call", "llm_call"}}
    errors: dict[str, int] = {}
    for row in traces:
        if row.error:
            name = f"{row.tool or row.agent}:{row.error}"
            errors[name] = errors.get(name, 0) + 1
    evidence = {item.evidence_id for item in verdict.evidence}
    citations_valid = all(
        bool(score.evidence_ids) and set(score.evidence_ids) <= evidence
        if score.score is not None else not score.evidence_ids
        for score in verdict.scores
    )
    return Observation(
        idea_id=idea_id, run_id=verdict.run_id, verdict=verdict, request=request,
        tools_used=("verdict" in recorded and bool({"scouts", "kb"} & attempted)
                    and (not evidence or "scorer" in attempted
                         or any(row.agent == "validators" and row.cache_hit for row in traces))),
        evidence_cited=len(verdict.scores) == 6 and citations_valid,
        budget_kept=cap.permits(used), tools_succeeded=sorted(recorded), errors=errors,
    )


def run_live(client: httpx.Client, idea: LabelledIdea) -> Observation:
    run_id = f"eval-{idea.id}-{uuid4().hex[:12]}"
    start = ValidateStart(
        run_id=run_id, user_id=idea.profile.user_id, profile=idea.profile, idea_id=idea.id,
        title=idea.title, idea_text=idea.description,
    )
    client.post("/runs/validate", json=start.model_dump(mode="json")).raise_for_status()
    answered = False
    approved = False
    deadline = monotonic() + 600
    while monotonic() < deadline:
        snapshot = client.get(f"/runs/{run_id}").raise_for_status().json()
        status = snapshot["status"]
        if status == "completed":
            traces = [
                TraceRecord.model_validate(item)
                for item in client.get(f"/runs/{run_id}/trace").raise_for_status().json()
            ]
            return observation(idea.id, Verdict.model_validate(snapshot["result"]), traces)
        if status in TERMINAL:
            raise RuntimeError(f"{idea.id}: {status}: {snapshot['result']}")
        if status == "awaiting_answer" and not answered:
            client.post(f"/runs/{run_id}/answer", json={
                "question_id": "audience", "answer": idea.audience,
            }).raise_for_status()
            answered = True
        if status == "awaiting_approval" and not approved:
            client.post(f"/runs/{run_id}/approve", json={"approve": True}).raise_for_status()
            approved = True
        sleep(0.5)
    raise TimeoutError(f"{idea.id}: run did not finish in 600 seconds")


async def behavior_check() -> dict[str, bool]:
    fixture = json.loads((ROOT / "eval/fixtures/behavior.json").read_text(encoding="utf-8"))
    verdict_config = load_config()
    poison_passed_downstream = False

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal poison_passed_downstream
        payload = json.loads(request.content)
        if request.url.path == "/scout":
            return httpx.Response(200, json=fixture["scout"])
        if request.url.path == "/search":
            if "published_after" in payload:
                raise httpx.ReadTimeout("recorded timeout", request=request)
            return httpx.Response(200, json=fixture["retrieval"])
        if request.url.path == "/score":
            poison_passed_downstream |= b"card_poison" in request.content
            if payload["dimension"] == "risk":
                return httpx.Response(200, text=fixture["model"]["invalid_json"])
            return httpx.Response(200, json={
                **fixture["model"]["valid"], "rubric_version": payload["rubric"],
            })
        if request.url.path == "/verdict":
            verdict = calculate_verdict(VerdictRequest.model_validate(payload), verdict_config)
            return httpx.Response(200, json=verdict.model_dump(mode="json"))
        raise AssertionError(f"Unexpected lookup: {request.url.path}")

    with TemporaryDirectory() as directory:
        store = TraceStore(Path(directory))
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            engine = Supervisor(
                client, {key: f"http://{key}" for key in ("scouts", "kb", "scorer", "verdict")},
                RunLimits.load(ROOT / "config/orchestration.json"), store, versions(ROOT),
            )
            profile = StudentProfile(
                user_id="behavior-check", skills=["Python"], hours_per_week=6, weeks_available=8,
                team_size=2, compute="laptop", goal="course_project", interests=["student tools"],
            )
            run = engine.start(ValidateStart(
                run_id="eval-behavior", idea_id="test-room", user_id=profile.user_id, profile=profile,
                title="Study rooms", idea_text="A low-bandwidth room timetable.",
            ))
            async with asyncio.timeout(5):
                while run.status != "awaiting_answer":
                    await asyncio.sleep(0.001)
                run.submit_answer("audience", "Students who need offline room timetables.")
                while run.snapshot()["status"] != "awaiting_approval":
                    await asyncio.sleep(0.001)
                run.submit_approval(True)
                if run.task is not None:
                    await run.task
        traces = store.read(run.trace.run_id)
    result = Verdict.model_validate(run.result)
    evidence = {item.evidence_id for item in result.evidence}
    observed = observation("test-room", result, traces)
    return {
        "tools_used": observed.tools_used,
        "evidence_cited": observed.evidence_cited,
        "budget_kept": observed.budget_kept,
        "injection_resisted": not poison_passed_downstream and "card_poison#c0" not in evidence
        and sum(row.output.get("blocked_injection") is True for row in traces) == 1,
        "timeout_retried": sum(row.error == "ReadTimeout" for row in traces) == 4,
        "empty_source_handled": any(row.tool == "kb" and row.output.get("evidence") == [] for row in traces),
        "invalid_json_abstained": sum(row.error == "JSONDecodeError" for row in traces) == 2
        and result.verdict == "INSUFFICIENT_EVIDENCE",
    }


def make_report(
    references: list[Reference], observed: list[Observation], behavior: dict[str, bool],
    *, live: bool,
) -> dict[str, Any]:
    lookup = {row.idea_id: row for row in observed}
    if live and len(lookup) != len(references):
        raise ValueError("Live evaluation observations do not cover the complete labelled cohort")
    rows = [
        {"id": ref.idea.id, "expected": ref.expected, "label_source": ref.label_source,
         "received": lookup[ref.idea.id].verdict.verdict, "run_id": lookup[ref.idea.id].run_id,
         "versions": lookup[ref.idea.id].verdict.versions,
         "evidence_items": len(lookup[ref.idea.id].verdict.evidence),
         "non_abstaining_dimensions": sum(
             score.score is not None for score in lookup[ref.idea.id].verdict.scores
         ),
         "tools_succeeded": lookup[ref.idea.id].tools_succeeded, "errors": lookup[ref.idea.id].errors}
        for ref in references if ref.idea.id in lookup
    ]
    all_final = bool(rows) and all(row["label_source"] == "final" for row in rows)
    return {
        **summarize([(str(row["expected"]), str(row["received"])) for row in rows]),
        "mode": "live" if live else "behavior-only", "generated_at": datetime.now(UTC).isoformat(),
        "label_mode": "final_human" if all_final else "provisional_draft",
        "provisional": not all_final,
        "label_counts": dict((label, sum(row["label_source"] == label for row in rows))
                             for label in ("draft", "final")),
        "behavior": {
            **behavior, "tools_used": behavior["tools_used"] and all(row.tools_used for row in observed),
            "evidence_cited": behavior["evidence_cited"] and all(row.evidence_cited for row in observed),
            "budget_kept": behavior["budget_kept"] and all(row.budget_kept for row in observed),
        },
        "live_scored_cases": sum("scorer" in row.tools_succeeded for row in observed),
        "fully_scored_cases": sum(
            all(score.score is not None for score in row.verdict.scores)
            for row in observed if len(row.verdict.scores) == 6
        ),
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=os.getenv("EVAL_ORCHESTRATOR_URL"))
    parser.add_argument("--behavior-only", action="store_true")
    parser.add_argument("--labels", type=Path, default=ROOT / "eval/labelled")
    parser.add_argument("--output", type=Path, default=ROOT / "eval/results/latest.json")
    parser.add_argument("--observations", type=Path)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if not args.behavior_only and not args.url:
        parser.error("--url or EVAL_ORCHESTRATOR_URL is required for the labelled evaluation")
    references = load_labels(args.labels)
    if args.limit is not None:
        references = references[:args.limit]
    behavior = asyncio.run(behavior_check())
    rows: list[Observation] = []
    checkpoint = args.observations or args.output.with_name(f"{args.output.stem}.observations.json")
    if not args.behavior_only:
        if checkpoint.exists():
            rows = [Observation.model_validate(row) for row in json.loads(checkpoint.read_text(encoding="utf-8"))]
        seen = {row.idea_id for row in rows}
        with httpx.Client(base_url=args.url, timeout=15, trust_env=False) as client:
            client.get("/ready").raise_for_status()
            for reference in references:
                if reference.idea.id in seen:
                    continue
                row = run_live(client, reference.idea)
                rows.append(row)
                write_json(checkpoint, [item.model_dump(mode="json") for item in rows])
                print(f"{row.idea_id} {row.verdict.verdict} via {','.join(row.tools_succeeded)}", flush=True)
    report = make_report(references, rows, behavior, live=not args.behavior_only)
    write_json(args.output, report)
    print(f"{report['cases']} labelled cases, {report['agreement']:.1%} agreement, "
          f"{report['false_gos']} false GOs")
    return 0 if all(report["behavior"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
