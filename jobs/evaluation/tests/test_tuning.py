from pathlib import Path

from schemas import Dimension
from jobs.evaluation.verdict_tuning import BASELINE, Candidate, choose, grid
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
    baseline = {"splits": {"tune": {"accuracy": 0.4, "agreement": 0.4, "false_gos": 0},
                           "holdout": {"agreement": 0.4, "false_gos": 0}}}
    smaller = Candidate(-5, 0, 0, "none")
    larger = Candidate(-5, 0, 0.5, "none")
    tune = {"agreement": 0.65, "false_gos": 0}
    trials = [(BASELINE, baseline), (smaller, {"splits": {"tune": tune,
              "holdout": {"agreement": 0.7, "false_gos": 1}}}),
              (larger, {"splits": {"tune": tune, "holdout": {"agreement": 0.7, "false_gos": 0}}})]
    assert choose(baseline, trials) == (smaller, BASELINE)


def _labels(tmp_path: Path, sheet_rows: list[tuple[str, ...]]) -> Path:
    import json

    base = Path("eval/labelled/ideas.jsonl").read_text().splitlines()[0]
    first = json.loads(base)
    ideas = []
    for index, _ in enumerate(sheet_rows):
        ideas.append(json.dumps({**first, "id": f"case-{index}", "draft_verdict": "GO"}))
    (tmp_path / "ideas.jsonl").write_text("\n".join(ideas) + "\n")
    lines = ["id,idea,profile,draft_verdict,eiman_verdict,sulaim_verdict,final_verdict,notes"]
    for index, (eiman, sulaim, final, _) in enumerate(sheet_rows):
        lines.append(f"case-{index},x,x,GO,{eiman},{sulaim},{final},")
    (tmp_path / "labelling_sheet.csv").write_text("\n".join(lines) + "\n")
    return tmp_path


def test_human_labels_override_drafts_and_flag_disagreements(tmp_path: Path) -> None:
    from jobs.evaluation.harness import label_status

    directory = _labels(tmp_path, [
        ("", "", "NO-GO", ""), ("PIVOT", "PIVOT", "", ""), ("GO", "PIVOT", "", ""), ("", "", "", ""),
    ])
    references, unresolved, mode = label_status(directory)
    assert mode == "human"
    assert {ref.idea.id: ref.expected for ref in references} == {"case-0": "NO-GO", "case-1": "PIVOT"}
    assert unresolved == ["case-2"]


def test_drafts_are_used_only_without_human_labels(tmp_path: Path) -> None:
    from jobs.evaluation.harness import label_status

    references, unresolved, mode = label_status(_labels(tmp_path, [("", "", "", ""), ("GO", "", "", "")]))
    assert mode == "draft" and unresolved == []
    assert [ref.label_source for ref in references] == ["draft", "draft"]
