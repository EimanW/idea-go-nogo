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
