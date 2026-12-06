import json
from pathlib import Path
import sys

import pytest
import yaml

from schemas import Dimension
from jobs.evaluation.harness import label_status, make_report
from jobs.evaluation.verdict_tuning import (
    BASELINE,
    Candidate,
    choose,
    evaluate,
    grid,
    main as tuning_main,
    previous_summary,
)
from services.verdict.src.config import load_config


def test_grid_is_bounded_and_keeps_weight_totals() -> None:
    config = load_config(Path("services/verdict/config/verdict.yaml"))
    candidates = grid()
    assert 30 < len(candidates) < 50
    assert BASELINE in candidates
    for candidate in candidates:
        trial = candidate.apply(config)
        for weights in trial.weights.values():
            assert set(weights) == set(Dimension)
            assert sum(weights.values()) == 100


def test_selection_prefers_simplicity_and_never_retries_the_holdout() -> None:
    baseline = {
        "splits": {
            "tune": {"cases": 20, "accuracy": 0.4, "agreement": 0.4, "false_gos": 0},
            "holdout": {"cases": 10, "agreement": 0.4, "false_gos": 0},
        }
    }
    smaller = Candidate(-5, 0, 0, "none")
    larger = Candidate(-5, 0, 0.5, "none")
    tune = {"cases": 20, "agreement": 0.65, "false_gos": 0}
    trials = [
        (BASELINE, baseline),
        (smaller, {"splits": {"tune": tune, "holdout": {"cases": 10, "agreement": 0.7, "false_gos": 1}}}),
        (larger, {"splits": {"tune": tune, "holdout": {"cases": 10, "agreement": 0.7, "false_gos": 0}}}),
    ]
    assert choose(baseline, trials) == (smaller, BASELINE)


def test_empty_tune_or_holdout_partition_is_rejected() -> None:
    empty_holdout = {
        "splits": {
            "tune": {"cases": 4, "agreement": 0.5, "false_gos": 0},
            "holdout": {"cases": 0, "agreement": 0.0, "false_gos": 0},
        }
    }
    candidate = Candidate(0, 0, -0.5, "none")
    trials = [
        (BASELINE, empty_holdout),
        (candidate, {
            "splits": {
                "tune": {"cases": 4, "agreement": 0.75, "false_gos": 0},
                "holdout": {"cases": 0, "agreement": 0.0, "false_gos": 0},
            }
        }),
    ]
    with pytest.raises(ValueError, match="empty 'holdout'"):
        choose(empty_holdout, trials)


def _labels(
    tmp_path: Path,
    sheet_rows: list[tuple[str, str, str, str]],
    *,
    splits: list[str] | None = None,
    ids: list[str] | None = None,
) -> Path:
    base = Path("eval/labelled/ideas.jsonl").read_text(encoding="utf-8").splitlines()[0]
    first = json.loads(base)
    row_ids = ids or [f"case-{index}" for index in range(len(sheet_rows))]
    ideas = []
    for index, row_id in enumerate(row_ids):
        split = splits[index] if splits else ("tune" if index % 2 == 0 else "holdout")
        ideas.append(json.dumps({**first, "id": row_id, "draft_verdict": "GO", "split": split}))
    (tmp_path / "ideas.jsonl").write_text("\n".join(ideas) + "\n", encoding="utf-8")
    lines = ["id,idea,profile,draft_verdict,eiman_verdict,sulaim_verdict,final_verdict,notes"]
    for row_id, (eiman, sulaim, final, _) in zip(row_ids, sheet_rows, strict=True):
        lines.append(f"{row_id},x,x,GO,{eiman},{sulaim},{final},")
    (tmp_path / "labelling_sheet.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return tmp_path


def test_complete_human_labels_resolve_without_draft_fallback(tmp_path: Path) -> None:
    directory = _labels(tmp_path, [
        ("", "", "NO-GO", ""),
        ("PIVOT", "PIVOT", "", ""),
        ("GO", "PIVOT", "PIVOT", ""),
        ("INSUFFICIENT_EVIDENCE", "INSUFFICIENT_EVIDENCE", "", ""),
    ])
    references, unresolved, mode = label_status(directory)
    assert mode == "final" and unresolved == []
    assert [ref.label_source for ref in references] == ["final"] * 4
    assert {ref.idea.id: ref.expected for ref in references} == {
        "case-0": "NO-GO",
        "case-1": "PIVOT",
        "case-2": "PIVOT",
        "case-3": "INSUFFICIENT_EVIDENCE",
    }


def test_partial_human_sheet_is_rejected_by_default(tmp_path: Path) -> None:
    directory = _labels(tmp_path, [
        ("", "", "NO-GO", ""),
        ("PIVOT", "PIVOT", "", ""),
        ("GO", "PIVOT", "", ""),
        ("", "", "", ""),
    ])
    with pytest.raises(ValueError, match="Incomplete human-labelled cohort"):
        label_status(directory)
    references, unresolved, mode = label_status(directory, require_complete=False)
    assert mode == "partial"
    assert unresolved == ["case-2"]
    assert {ref.idea.id: ref.expected for ref in references} == {"case-0": "NO-GO", "case-1": "PIVOT"}


@pytest.mark.parametrize(
    "rows",
    [
        [("", "", "", ""), ("GO", "PIVOT", "", "")],
        [("", "", "", ""), ("GO", "", "", "")],
    ],
)
def test_disagreement_or_single_vote_never_falls_back_to_draft(
    tmp_path: Path, rows: list[tuple[str, str, str, str]],
) -> None:
    directory = _labels(tmp_path, rows)
    with pytest.raises(ValueError, match="Incomplete human-labelled cohort"):
        label_status(directory)


def test_all_blank_sheet_runs_in_provisional_draft_mode(tmp_path: Path) -> None:
    directory = _labels(tmp_path, [("", "", "", ""), ("", "", "", "")])
    references, unresolved, mode = label_status(directory)
    assert mode == "draft" and unresolved == []
    assert [ref.label_source for ref in references] == ["draft", "draft"]


def test_duplicate_unknown_and_missing_ids_are_rejected(tmp_path: Path) -> None:
    base_dir = _labels(tmp_path, [("", "", "", ""), ("", "", "", "")])
    csv_lines = (base_dir / "labelling_sheet.csv").read_text(encoding="utf-8").splitlines()
    # Duplicate row in CSV
    (base_dir / "labelling_sheet.csv").write_text("\n".join([*csv_lines, csv_lines[1]]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate id"):
        label_status(base_dir)
    # Missing row in CSV
    (base_dir / "labelling_sheet.csv").write_text("\n".join(csv_lines[:2]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing rows"):
        label_status(base_dir)
    # Unknown row in CSV
    (base_dir / "labelling_sheet.csv").write_text(
        "\n".join([*csv_lines, "unknown-99,x,x,GO,,,,"]) + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="Unknown or empty id"):
        label_status(base_dir)


def test_evaluate_rejects_empty_holdout_split(tmp_path: Path) -> None:
    from jobs.evaluation.harness import Observation

    directory = _labels(tmp_path, [("", "", "", ""), ("", "", "", "")], splits=["tune", "tune"])
    refs = {ref.idea.id: ref for ref in label_status(directory)[0]}
    raw_obs = json.loads(Path("eval/results/captures/observations.json").read_text(encoding="utf-8"))[:2]
    records = [
        Observation.model_validate({**row, "idea_id": idea_id})
        for row, idea_id in zip(raw_obs, ["case-0", "case-1"], strict=True)
    ]
    config = load_config(Path("eval/results/captures/baseline-config.yaml"))
    with pytest.raises(ValueError, match="partition 'holdout' cannot be empty"):
        evaluate(records, refs, config)


def test_draft_tuning_blocks_promotion_and_uses_utf8(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir()
    ideas_src = Path("eval/labelled/ideas.jsonl").read_text(encoding="utf-8")
    (labels_dir / "ideas.jsonl").write_text(ideas_src, encoding="utf-8")
    lines = ["id,idea,profile,draft_verdict,eiman_verdict,sulaim_verdict,final_verdict,notes"]
    for raw in ideas_src.splitlines():
        if not raw.strip():
            continue
        item = json.loads(raw)
        lines.append(f"{item['id']},x,x,{item['draft_verdict']},,,,")
    (labels_dir / "labelling_sheet.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    result_path = tmp_path / "tuning.json"
    report_path = tmp_path / "tuning_results.md"
    selected_path = tmp_path / "selected.yaml"
    captures = Path("eval/results/captures")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "verdict_tuning",
            str(captures / "observations.json"),
            "--labels",
            str(labels_dir),
            "--baseline-config",
            str(captures / "baseline-config.yaml"),
            "--previous-report",
            str(captures / "previous-report.json"),
            "--selected-config",
            str(selected_path),
            "--result",
            str(result_path),
            "--report",
            str(report_path),
        ],
    )
    assert tuning_main() == 0
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["label_mode"] == "provisional_draft"
    assert payload["provisional"] is True
    assert payload["promotion_allowed"] is False
    assert payload["selected"] == BASELINE.details()
    selected_cfg = yaml.safe_load(selected_path.read_text(encoding="utf-8"))
    baseline_cfg = yaml.safe_load((captures / "baseline-config.yaml").read_text(encoding="utf-8"))
    assert selected_cfg["thresholds"] == baseline_cfg["thresholds"]
    report_text = report_path.read_text(encoding="utf-8")
    assert "PROVISIONAL DRAFT EVALUATION" in report_text
    assert "not a blind generalization estimate" in report_text


def test_final_human_tuning_permits_promotion_and_recomputes_previous(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir()
    ideas_src = Path("eval/labelled/ideas.jsonl").read_text(encoding="utf-8")
    (labels_dir / "ideas.jsonl").write_text(ideas_src, encoding="utf-8")
    lines = ["id,idea,profile,draft_verdict,eiman_verdict,sulaim_verdict,final_verdict,notes"]
    for raw in ideas_src.splitlines():
        if not raw.strip():
            continue
        item = json.loads(raw)
        lines.append(f"{item['id']},x,x,{item['draft_verdict']},{item['draft_verdict']},{item['draft_verdict']},,")
    (labels_dir / "labelling_sheet.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    result_path = tmp_path / "tuning.json"
    report_path = tmp_path / "tuning_results.md"
    selected_path = tmp_path / "selected.yaml"
    captures = Path("eval/results/captures")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "verdict_tuning",
            str(captures / "observations.json"),
            "--labels",
            str(labels_dir),
            "--baseline-config",
            str(captures / "baseline-config.yaml"),
            "--previous-report",
            str(captures / "previous-report.json"),
            "--selected-config",
            str(selected_path),
            "--result",
            str(result_path),
            "--report",
            str(report_path),
        ],
    )
    assert tuning_main() == 0
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["label_mode"] == "final_human"
    assert payload["provisional"] is False
    assert payload["promotion_allowed"] is True
    assert payload["previous_pipeline"]["recomputed_from_draft_report"] is True
    assert payload["previous_pipeline"]["label_mode"] == "final_human"
    assert "FINAL HUMAN-LABELLED EVALUATION" in report_path.read_text(encoding="utf-8")


def test_previous_summary_rejects_mismatched_cohort(tmp_path: Path) -> None:
    directory = _labels(tmp_path, [("", "", "", ""), ("", "", "", "")])
    refs = {ref.idea.id: ref for ref in label_status(directory)[0]}
    with pytest.raises(ValueError, match="cohort does not match"):
        previous_summary(Path("eval/results/captures/previous-report.json"), refs, "draft")


def test_make_report_rejects_incomplete_live_cohort(tmp_path: Path) -> None:
    directory = _labels(tmp_path, [("", "", "", ""), ("", "", "", "")])
    refs = label_status(directory)[0]
    with pytest.raises(ValueError, match="complete labelled cohort"):
        make_report(refs, [], {"tools_used": True, "evidence_cited": True, "budget_kept": True}, live=True)
